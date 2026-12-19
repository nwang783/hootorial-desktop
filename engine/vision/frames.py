"""Compare full-size edges so a short stroke can survive the local filter."""

import base64
from struct import unpack_from
from threading import Lock

import numpy as np
import pymupdf

decode_lock = Lock()


def dimensions(data: bytes, mime: str) -> tuple[int, int]:
    """Check bounds before decoding. Accept only still PNG or canvas JPEG."""
    if mime == "data:image/png;base64" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return unpack_from(">II", data, 16)
    if mime == "data:image/jpeg;base64" and data.startswith(b"\xff\xd8"):
        pos = 2
        while pos + 9 < len(data) and data[pos] == 255:
            marker = data[pos + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = unpack_from(">HH", data, pos + 5)
                return width, height
            if marker in (0xDA, 0xD9):
                break
            pos += 2 + unpack_from(">H", data, pos + 2)[0]
    raise ValueError("Use a JPEG or PNG frame.")


def _gray(url: str) -> np.ndarray:
    if not isinstance(url, str) or len(url) > 10_000_000:
        raise ValueError("Invalid image.")
    try:
        mime, encoded = url.split(",", 1)
        data = base64.b64decode(encoded, validate=True)
        width, height = dimensions(data, mime)
        if min(width, height) < 8 or max(width, height) > 1536:
            raise ValueError()
        with decode_lock:
            pix = pymupdf.Pixmap(data)
            if (pix.width, pix.height) != (width, height) or pix.alpha:
                raise ValueError()
            if pix.n != 1:
                pix = pymupdf.Pixmap(pymupdf.csGRAY, pix)
            return np.frombuffer(pix.samples, dtype=np.uint8).reshape(height, width)
    except Exception:
        raise ValueError("Cannot read this camera frame.") from None


def _edges(image: np.ndarray, step: int = 1) -> np.ndarray:
    """Use local contrast, independent of a whole-page exposure change."""
    x = np.abs(np.subtract(image[:, step:], image[:, :-step], dtype=np.int16))
    y = np.abs(np.subtract(image[step:], image[:-step], dtype=np.int16))
    return np.maximum(x[:-step], y[:, :-step])


def _offset(old: np.ndarray, new: np.ndarray, axis: int, gain=1.05) -> int:
    # Cross-correlate row and column projections. Ignore small camera jitter.
    a = old.sum(axis=axis)
    b = new.sum(axis=axis)
    scores = np.correlate(np.pad(b, 4), a, mode="valid")
    return int(scores.argmax()) - 4 if scores.max() > gain * scores[4] else 0


def _novel(ink: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Allow a one-pixel margin and fainter lines in the reference."""
    near = reference > 18
    around = near.copy()
    around[1:] |= near[:-1]
    around[:-1] |= near[1:]
    return ink & ~around & ~np.roll(around, 1, 1) & ~np.roll(around, -1, 1)


def _stroke(mask: np.ndarray) -> bool:
    # A correction can remove one stroke and add two shorter ones.
    pairs = np.count_nonzero(mask[1:] & mask[:-1]) + np.count_nonzero(mask[:, 1:] & mask[:, :-1])
    return bool(pairs >= 3 and np.count_nonzero(mask) >= 5)


def _blocks(gray: np.ndarray) -> np.ndarray:
    h, w = (n // 8 for n in gray.shape)
    return gray[:h*8, :w*8].reshape(h, 8, w, 8).mean(axis=(1, 3), dtype=np.float32)


def _settled(previous: np.ndarray, now: np.ndarray) -> bool:
    """Compare adjacent samples separately from the older clear reference.

    A stationary shadow or desk edge can differ permanently from that reference.
    Average sensor noise and ignore a global change in exposure, but keep changes
    localized to a new line of writing.
    """
    if previous.shape != now.shape:
        return False
    def matches(reference):
        delta = _blocks(now) - _blocks(reference)
        changed = np.abs(delta - np.median(delta)) > 16
        adjacent = (np.count_nonzero(changed[:, 1:] & changed[:, :-1]) +
                    np.count_nonzero(changed[1:] & changed[:-1]))
        return bool(adjacent <= max(1, changed.size // 6000))

    if matches(previous):
        return True
    # Desk View can shift a still sheet a few pixels. Soft edges survive
    # lens blur better than the single-pixel edges used for sharp ink.
    old = _edges(previous, 4) >= 30
    new = _edges(now, 4) >= 30
    shift = (_offset(old, new, 1, 1.005), _offset(old, new, 0, 1.005))
    return any(shift) and matches(np.roll(previous, shift, axis=(0, 1)))


def _covered(before: np.ndarray, now: np.ndarray) -> bool:
    # Look for a broad solid object such as a hand. Sparse new writing changes
    # few adjacent blocks. Subtract a common change from the desk light.
    delta = _blocks(now) - _blocks(before)
    solid = np.abs(delta - np.median(delta)) > 42
    dense = solid[1:, 1:] & solid[1:, :-1] & solid[:-1, 1:] & solid[:-1, :-1]
    return bool(np.count_nonzero(dense) > max(3, 0.006 * solid.size))


def _compare(before: np.ndarray, now: np.ndarray, edges: np.ndarray) -> tuple[bool, bool, bool, bool]:
    if before.shape != now.shape:
        return True, True, False, False
    old = _edges(before)
    a, b = old >= 40, edges >= 40
    shift = (_offset(a, b, 1), _offset(a, b, 0))
    if any(shift):
        before = np.roll(before, shift, axis=(0, 1))
        old = np.roll(old, shift, axis=(0, 1))
        a = old >= 40
    added = _novel(b, old)
    removed = _novel(a, edges)
    changed = _stroke(added | removed)
    displaced = (
        np.count_nonzero(removed) > max(35, 0.45 * np.count_nonzero(a))
        and np.count_nonzero(added) > max(35, 0.45 * np.count_nonzero(b))
    )
    return changed, bool(displaced), _covered(before, now), _stroke(removed)


def analyze(previous: str | None, current: str, *, settling: str | None = None,
            direct: bool = False, checked: bool = False) -> dict:
    """Compare with the last stable reference. Never consume the color originals."""
    gray = _gray(current)
    height, width = gray.shape
    edges = _edges(gray)
    sharp = np.count_nonzero(edges >= 40)
    soft = np.count_nonzero(_edges(gray, 4) >= 45)
    blank = sharp < 5 and soft < 20
    blurred = soft > 24 and sharp < 0.055 * soft
    dark = gray.max() <= 55
    clear = not blurred and not dark
    # Pencil can have broad edges without a single sharp 40-level jump.
    faint = blank and not dark and np.count_nonzero(_edges(gray, 4) >= 24) >= 32
    if faint:
        blank = clear = False
    changed, moving = not blank, False
    other = None
    new_stroke = False
    if clear and previous:
        changed, displaced, covered, lost_ink = _compare(_gray(previous), gray, edges)
        moving = covered or (displaced and not direct)
        if moving and settling:
            other = _gray(settling)
            # A shadow can persist across many samples. Accept a settled change
            # if the original strokes remain visible. Keep blocking a covered line.
            if checked and not direct:
                # A stationary obstruction already sent to Decisions must not be
                # promoted on the next tick. Detect small edits beneath the shadow
                # that the coarse block comparison can miss.
                new_stroke = _compare(other, gray, edges)[0]
            elif (not covered or not lost_ink) and not any(_compare(other, gray, edges)):
                moving = False
        clear = not moving
    uncertain = not (clear or blank or dark)
    settled = False
    if uncertain and settling and not direct and not new_stroke:
        settled = _settled(other if other is not None else _gray(settling), gray)
    return {
        "settled": settled,
        "quality": ("dark" if dark else "faint" if faint else "blurred" if blurred else
                    "possibly_obstructed" if moving else "clear"),
        "clear": bool(clear), "changed": bool(clear and changed),
        "moving": bool(moving), "blank": bool(blank),
        "width": width, "height": height,
    }
