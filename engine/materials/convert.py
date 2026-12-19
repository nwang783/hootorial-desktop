"""Read user-selected originals in memory. No temporary files or OCR service."""

from base64 import b64decode, b64encode
from binascii import Error
from math import sqrt
from pathlib import Path
from struct import error as StructError

from ..validation import InvalidMaterial as InvalidMaterial
from ..material_cost import MAX_IMAGES, material_tokens
from ..vision.frames import decode_lock, dimensions

MAX_BYTES = 8 * 1024 * 1024
MAX_PREVIEW = 24 * 1024 * 1024
# Retain detailed images for short excerpts. For long files share a rendering
# budget across the selected pages and still include the text of every page.
PDF_PIXELS = 64_000_000
MAX_PDF_TEXT = 384 * 1024
MAX_TEXT = 96 * 1024
MAX_ENCODED = 14 * 1024 * 1024


def decode(data: str) -> bytes:
    if not isinstance(data, str) or len(data) > 4 * ((MAX_BYTES + 2) // 3):
        raise InvalidMaterial("Choose a smaller file. The limit is 8 MB.")
    try:
        raw = b64decode(data, validate=True)
    except (Error, ValueError):
        raise InvalidMaterial("The file did not load. Try again.") from None
    if not raw or len(raw) > MAX_BYTES:
        raise InvalidMaterial("Choose a nonempty file of up to 8 MB.")
    return raw


def plain_text(raw: bytes) -> str:
    if len(raw) > MAX_TEXT:
        raise InvalidMaterial("Save a shorter excerpt. Use up to 96 KB of text.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        raise InvalidMaterial("Save the text as UTF-8 and try again.") from None
    if not text.strip() or "\x00" in text:
        raise InvalidMaterial("Choose a file with readable text.")
    return text


def open_document(raw: bytes, kind: str):
    import pymupdf

    # MuPDF can print details of damaged files. Keep them out of the IPC stream.
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        doc = pymupdf.open(stream=raw, filetype=kind)
    except Exception:
        raise InvalidMaterial("Cannot open this file. Check the format and try a new copy.") from None
    if doc.needs_pass or not doc.page_count or doc.is_pdf != (kind == "pdf"):
        doc.close()
        raise InvalidMaterial("Choose an unlocked file with at least one page.")
    return doc


def _webp_size(raw: bytes) -> tuple[int, int]:
    """Read canvas bounds before the webview allocates a bitmap."""
    if len(raw) < 30 or int.from_bytes(raw[4:8], "little") + 8 != len(raw):
        raise InvalidMaterial("This WebP file is incomplete. Choose a new copy.")
    chunk = raw[12:16]
    if chunk == b"VP8X":
        if raw[20] & 2:
            raise InvalidMaterial("Choose a still WebP image.")
        return 1 + int.from_bytes(raw[24:27], "little"), 1 + int.from_bytes(raw[27:30], "little")
    if chunk == b"VP8L" and raw[20] == 0x2F:
        bits = int.from_bytes(raw[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8 " and raw[23:26] == b"\x9d\x01\x2a":
        return int.from_bytes(raw[26:28], "little") & 0x3FFF, int.from_bytes(raw[28:30], "little") & 0x3FFF
    raise InvalidMaterial("Cannot read this WebP image. Choose a new copy.")


def office_kind(name: str) -> str | None:
    suffix = Path(name).suffix.lower()
    return suffix[1:] if suffix in (".pptx", ".docx") else None


def content(store, key: str, name: str) -> bytes:
    # Office originals stay in storage. Only their static PDF enters the reader and index.
    if office_kind(name):
        return store.read(key, preview=True)
    return store.read(key)


def material_kind(name: str, raw: bytes) -> str:
    kind = Path(name).suffix.lower().lstrip(".")
    if office_kind(name) and raw.startswith(b"%PDF-"):
        return "pdf"
    if kind == "markdown":
        return "md"
    if kind in ("md", "txt", "pdf"):
        return kind
    if kind in ("jpeg", "jpg", "png"):
        kind = "jpeg" if kind == "jpg" else kind
        try:
            width, height = dimensions(raw, f"data:image/{kind};base64")
        except (ValueError, StructError):
            raise InvalidMaterial("Cannot read this image. Check its format and try a new copy.") from None
    elif kind == "webp" and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        width, height = _webp_size(raw)
    else:
        raise InvalidMaterial("Use a PDF, PPTX, DOCX, TXT, Markdown, JPEG, PNG or WebP file.")
    if min(width, height) <= 0 or width * height > 32_000_000:
        raise InvalidMaterial("Use an image of up to 32 megapixels.")
    return kind


def inspect(name: str, raw: bytes) -> int:
    """Check before saving. Larger PDFs remain available for explicit page selection."""
    kind = material_kind(name, raw)
    if kind in ("md", "txt"):
        plain_text(raw)
    elif kind != "webp":
        with decode_lock, open_document(raw, kind) as doc:
            if kind == "pdf":
                return doc.page_count
            try:
                doc[0].rect
            except Exception:
                raise InvalidMaterial("Cannot read the image. Try a new copy.") from None
    return 0


def page_text(page) -> str:
    """MuPDF exposes several formats. The default reader requires plain text."""
    text = page.get_text()
    if not isinstance(text, str):
        raise InvalidMaterial("Cannot extract text from this page.")
    return text.strip()


def _render(raw: bytes, kind: str, first: int, last: int | None):
    import pymupdf

    lines, images, scans = [], [], []
    with decode_lock, open_document(raw, kind) as doc:
        total = doc.page_count
        last = total if last is None else last
        if type(first) is not int or type(last) is not int or not 1 <= first <= last <= total:
            raise InvalidMaterial(f"Choose pages from 1 to {total} in order.")
        count = last - first + 1
        if count > MAX_IMAGES:
            raise InvalidMaterial(f"Choose at most {MAX_IMAGES} pages for one request.")
        encoded = text_size = 0
        if kind == "pdf":
            label = f"Pages {first}–{last} of {total}"
            lines.append(label if first == 1 and last == total else "Excerpt. " + label)
        for number in range(first, last + 1):
            try:
                page = doc[number - 1]
                if kind == "pdf":
                    text = page_text(page)
                    if not text:
                        scans.append(str(number))
                    line = f"Page {number}\n{text or '[Image only]'}"
                    lines.append(line)
                    text_size += len(line.encode()) + 1
                width, height = page.rect.width, page.rect.height
                edge = 1536
                if kind == "pdf":
                    aspect = min(width, height) / max(width, height)
                    target = sqrt(PDF_PIXELS / (count * aspect))
                    edge = min(edge, max(704, int(target / 32) * 32))
                scale = edge / max(width, height, 1)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB)
                data = pix.tobytes("jpeg", jpg_quality=85 if edge < 1536 else 88)
            except Exception:
                raise InvalidMaterial(f"Cannot read page {number}. Choose other pages or a new copy.") from None
            images.append("data:image/jpeg;base64," + b64encode(data).decode("ascii"))
            encoded += len(images[-1])
            if encoded + text_size > MAX_ENCODED or text_size > MAX_PDF_TEXT:
                raise InvalidMaterial("These pages are too large together. Choose a shorter page range.")
    info = {"first": first, "last": last, "total": total} if kind == "pdf" else {}
    if scans:
        info["notice"] = "Image only. Check the scan on pages " + ", ".join(scans) + "."
    return "\n".join(lines), images, info


def prepare(event: dict, raw: bytes | None = None) -> dict:
    if raw is None:
        raw = decode(event["data"])
    name = event["name"]
    kind = material_kind(name, raw)
    if kind in ("md", "txt"):
        text, images, info = plain_text(raw), [], {}
    elif kind == "webp":
        # MuPDF does not decode WebP. The trusted webview validates and converts
        # this image on canvas before it can be selected or passed to the tutor.
        text, images, info = "", ["data:image/webp;base64," + b64encode(raw).decode("ascii")], {}
    else:
        text, images, info = _render(raw, kind, event.get("first", 1), event.get("last"))
    tokens = material_tokens(name, text, images)
    return dict(id=event["id"], name=name, text=text, images=images, tokens=tokens, **info)
