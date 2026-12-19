"""Generated paper only. No camera, provider or saved student data."""

import base64
import json

import numpy as np
import pymupdf
import pytest

from engine.vision import analyze


def frame(gray, fmt="png"):
    h, w = gray.shape[:2]
    space = pymupdf.csGRAY if gray.ndim == 2 else pymupdf.csRGB
    pix = pymupdf.Pixmap(space, w, h, gray.tobytes(), 0)
    data = pix.tobytes(fmt)
    return f"data:image/{fmt};base64," + base64.b64encode(data).decode("ascii")


def paper():
    page = np.full((400, 640), 237, dtype=np.uint8)
    page[70:95, 70:73] = 38
    page[70:73, 60:83] = 38
    page[80:83, 60:83] = 38
    page[80:83, 93:117] = 37
    page[70:73, 93:117] = 36
    page[70:95, 145:148] = 39
    return page


def test_first_problem_and_blank_page():
    white = frame(np.full((400, 640), 246, dtype=np.uint8))
    first = analyze(None, white)
    assert first["clear"] and first["blank"] and not first["changed"]
    problem = frame(paper())
    assert analyze(white, problem)["changed"]
    assert not analyze(None, problem)["blank"]
    assert analyze(problem, white)["blank"]


def test_jitter_shadows_noise_and_one_minus_sign():
    page = paper()
    ref = frame(page, "jpeg")
    rng = np.random.default_rng(50)
    for i in range(10):
        noisy = np.roll(page, (i % 4, -i % 3), (0, 1)) + rng.normal(-15, 2, page.shape)
        result = analyze(ref, frame(noisy.astype(np.uint8), "jpeg"))
        assert result["clear"] and not result["changed"]
    shadow = page.copy()
    shadow[100:260, 180:353] -= 21
    assert not analyze(ref, frame(shadow))["changed"]
    hand = page.copy()
    hand[:137, 53:263] = 138
    result = analyze(ref, frame(hand))
    assert result["moving"] and not result["clear"] and not result["changed"]
    assert not analyze(ref, frame(hand), direct=True)["clear"]
    assert not analyze(ref, frame(hand), settling=frame(np.roll(hand, 25, 1)))["clear"]
    page[80:82, 128:136] = 57
    edited = frame(page, "jpeg")
    assert analyze(ref, edited)["changed"]
    assert not analyze(edited, edited)["changed"]


def test_full_color_small_correction_in_portrait():
    page = np.full((1536, 1080, 3), [245, 241, 233], dtype=np.uint8)
    page[260:293, 100:103] = [30, 60, 90]
    ref = frame(page, "jpeg")
    page[260:262, 113:119] = [31, 60, 90]
    changed = frame(page, "jpeg")
    result = analyze(ref, changed)
    assert result["clear"] and result["changed"]
    assert result["width"] == 1080 and result["height"] == 1536
    assert json.loads(json.dumps(result)) == result
    assert analyze(changed, ref)["changed"]


def test_page_motion_settles_but_direct_is_immediate():
    page = paper()
    old, moved = frame(page), frame(np.roll(page, 44, 0))
    assert analyze(old, moved)["moving"]
    assert not analyze(old, moved, settling=frame(np.roll(page, 20, 0)))["clear"]
    assert analyze(old, moved, settling=moved)["clear"]
    assert analyze(old, moved, direct=True)["clear"]


def test_blur_and_darkness_are_not_edits():
    page = paper()
    # Approximate a blurred lens using a 9 x 9 box filter.
    soft = np.lib.stride_tricks.sliding_window_view(np.pad(page, 4, mode="edge"), (9, 9))
    blur = frame(soft.mean(axis=(-2, -1)).astype(np.uint8))
    for bad in [blur, frame(np.zeros_like(page))]:
        result = analyze(frame(page), bad, direct=True)
        assert not result["clear"] and not result["changed"]


@pytest.mark.parametrize("bad", [
    "data:image/png;base64,AA==",
    "data:image/jpeg;base64,!!!!",
    "data:image/svg+xml;base64,PHN2Zy8+",
    "https://example.com/a.jpg",
    frame(np.zeros((1600, 10), dtype=np.uint8)),
])
def test_invalid_frames_raise_a_content_free_error(bad):
    with pytest.raises(ValueError, match="Cannot read this camera frame"):
        analyze(None, bad)


def test_settled_shadow_allows_visible_new_ink_but_does_not_approve_a_hidden_line():
    page = paper()
    ref = frame(page, "jpeg")
    page[120:300, 280:490] -= 60
    page[180:183, 310:345] = 34
    shadow = frame(page, "jpeg")
    assert analyze(ref, shadow)["quality"] == "possibly_obstructed"
    assert analyze(ref, shadow, settling=shadow)["changed"]
    page[:137, 53:263] = 138
    hidden = frame(page, "jpeg")
    assert not analyze(ref, hidden, settling=hidden)["clear"]
