"""Exercise the actual command boundary, local originals and conversion."""

import base64
import json
import sqlite3
from unittest.mock import Mock

import pymupdf
import pytest

from engine.materials import Library, firebase
from engine.materials.convert import InvalidMaterial, MAX_BYTES, MAX_TEXT, prepare
from engine.providers.usage import PRICE_VERSION
from engine.session.metrics import Metrics
from engine.session.timing import Timing


def command(library, op, **fields):
    reply = library.handle({"type": "library", "requestId": "abc", "op": op, **fields})
    assert reply["type"] == "library" and reply["requestId"] == "abc"
    assert "error" not in reply, reply.get("error")
    return reply["result"]


def encode(data):
    return base64.b64encode(data).decode("ascii")


def test_guest_reopen_and_remove_from_session_preserve_original(tmp_path):
    guest = Library(tmp_path)
    assert command(guest, "list") == {"items": []}
    course = command(guest, "class", name="Calculus")
    assert "error" in guest.handle({"op": "class", "name": " calculus "})
    data = "ƒ(x) = 2πx\n" * 2000
    file = command(guest, "upload", course=course["id"], name="notes.md", data=encode(data.encode()))
    assert "error" in guest.handle({"op": "delete", "id": course["id"]})
    # Conversion is read only. No saved selection and no silent text truncation.
    for library in (guest, Library(tmp_path)):
        items = command(library, "list")["items"]
        assert len(items) == 2 and file in items and data not in json.dumps(items, ensure_ascii=False)
        material = command(library, "prepare", id=file["id"])
        assert material["text"] == data and not material["images"] and material["tokens"] > 0
    command(guest, "delete", id=file["id"])
    assert "error" in guest.handle({"op": "prepare", "id": file["id"]})
    command(guest, "delete", id=course["id"])
    assert command(guest, "list")["items"] == []


def test_pdf_excerpt_preserves_all_images_and_identifies_scans(tmp_path):
    with pymupdf.open() as pdf:
        for i in range(1, 12):
            page = pdf.new_page(width=230, height=230)
            if i == 3:
                page.draw_circle((50, 50), 40, color=(0, 0, 1))
            else:
                page.insert_text((30, 30), f"Problem {i}")
        data = encode(pdf.tobytes())
    guest = Library(tmp_path)
    file = command(guest, "upload", name="problems.pdf", data=data)
    assert file["pages"] == 11
    event = {"op": "prepare", "id": file["id"]}
    full = guest.handle(event)["result"]
    assert len(full["images"]) == 11
    assert full["first"] == 1 and full["last"] == 11 and "Problem 11" in full["text"]
    assert "error" in guest.handle({**event, "first": 5, "last": 4})
    material = command(guest, "prepare", id=file["id"], first=2, last=4)
    assert "Excerpt. Pages 2–4 of 11" in material["text"]
    assert "Problem 2" in material["text"] and "Problem 4" in material["text"]
    assert "Problem 1" not in material["text"] and "Problem 5" not in material["text"]
    assert "3" in material["notice"]
    assert len(material["images"]) == 3 and material["tokens"] > 9000
    for url in material["images"]:
        assert url.startswith("data:image/jpeg;base64,")
        pix = pymupdf.Pixmap(base64.b64decode(url.split(",")[1]))
        assert pix.width == pix.height == 1536 and pix.n == 3


@pytest.mark.parametrize("kind", ["jpeg", "png"])
def test_saved_images_are_prepared_once_in_color(kind):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=60, height=30)
        page.draw_rect(page.rect, color=None, fill=(1, 0, 0))
        image = page.get_pixmap().tobytes(kind)
    item = prepare({"name": f"figure.{kind}", "data": encode(image), "id": "figure"})
    pix = pymupdf.Pixmap(base64.b64decode(item["images"][0].split(",")[1]))
    assert pix.width == 1536 and pix.height == 768 and pix.pixel(100, 100)[0] >= 250


def test_still_webp_is_forwarded_to_the_local_decoder(tmp_path):
    # A lossless 20 by 20 red square.
    data = "UklGRhwAAABXRUJQVlA4TA8AAAAvE8AEAAcQ/Y/+ByKi/wEA"
    guest = Library(tmp_path)
    entry = command(guest, "upload", name="figure.webp", data=data)
    item = command(guest, "prepare", id=entry["id"])
    assert item["images"] == ["data:image/webp;base64," + data]
    assert "error" in guest.handle({"op": "upload", "name": "broken.webp", "data": data[:-4]})


def test_image_dimensions_are_bounded_before_decode(tmp_path):
    data = b"\x89PNG\r\n\x1a\n" + bytes(8) + (8000).to_bytes(4, "big") * 2
    reply = Library(tmp_path).handle({"op": "upload", "name": "huge.png", "data": encode(data)})
    assert "megapixels" in reply["error"]


@pytest.mark.parametrize(("name", "data"), [
    ("empty.txt", b""), ("data.txt", b"\xff"), ("large.txt", b"x" * (MAX_TEXT + 1)),
    ("broken.pdf", b"not a pdf"), ("image.png", b"\x89PNG\r\n\x1a\n"),
    ("file.zip", b"zip"), ("large.pdf", b"x" * (MAX_BYTES + 1)),
])
def test_invalid_uploads_never_saved(tmp_path, name, data):
    guest = Library(tmp_path)
    reply = guest.handle({"op": "upload", "name": name, "data": encode(data)})
    assert reply.get("error") and "result" not in reply
    assert command(guest, "list") == {"items": []}


def test_password_protected_pdf():
    with pymupdf.open() as doc:
        doc.new_page()
        raw = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="test")
    with pytest.raises(InvalidMaterial, match="unlocked"):
        prepare({"id": "x", "name": "locked.pdf", "data": encode(raw)})


def test_account_changes_never_rebind_pending_guest_requests(monkeypatch, tmp_path):
    library = Library(tmp_path)
    private = command(library, "upload", name="private.txt", data=encode(b"for guest"))
    account = Mock(owner="one", email="one@example.test")
    account.items.return_value = []
    monkeypatch.setattr(firebase, "sign_in", lambda *_: account)
    response = command(library, "login", email=account.email, password="testpass")
    assert response == {"email": account.email} and library.owner == "one"
    assert "error" in library.handle({"op": "upload", "name": "stale.txt", "data": encode(b"guest")})
    assert "error" in library.handle({"op": "prepare", "account": account.email, "id": private["id"]})
    account.read.assert_not_called()
    account.add.assert_not_called()
    command(library, "logout")
    assert library.owner == "guest"
    assert command(library, "list")["items"] == [private]


@pytest.mark.asyncio
async def test_summary_retries_are_owner_scoped_and_idempotent(monkeypatch, tmp_path):
    library = Library(tmp_path)
    stats = Metrics(Timing(lambda: 50.0), "local", "other")
    stats.count["silent"] += 1
    running = stats.summary(.1)
    final = stats.summary(.1, "end")
    assert final["price_version"] == PRICE_VERSION
    assert await library.report(running)
    assert await library.report(final)
    assert await library.report(final)
    assert await library.report(running)
    for bad in ({"name": "private.txt"}, {"usage": {"tutor_images": "photo"}},
                {"counters": {"prompt": 1}}, {"model": "secret"}, {"duration": float("nan")},
                {"price_version": "Private note"}):
        assert not await library.report({**final, **bad})
    with sqlite3.connect(library.guest.path) as db:
        assert [json.loads(row[0]) for row in db.execute("SELECT data FROM metrics")] == [final]
    account = Mock(owner="one", email="one@example.test")
    account.report.side_effect = [firebase.EmulatorError("offline"), None]
    monkeypatch.setattr(firebase, "sign_in", lambda *_: account)
    command(library, "google")
    task = library.report(final)
    command(library, "logout")
    assert await task
    assert account.report.call_count == 2


def test_class_account_returns_after_a_restart_until_sign_out(monkeypatch, tmp_path):
    calls = []

    def request(port, path, method="GET", data=None, token="", **_):
        calls.append(path.split("/")[1])
        if "securetoken" in path:
            return {"id_token": "fresh-id", "refresh_token": "rotated"}
        return {"localId": "one", "email": "one@example.test", "idToken": "first-id", "refreshToken": "refresh"}

    monkeypatch.setattr(firebase, "_request", request)
    assert command(Library(tmp_path), "login", email="one@example.test", password="testpass")
    saved = tmp_path / "account.json"
    assert saved.stat().st_mode & 0o777 == 0o600 and "first-id" not in saved.read_text()
    library = Library(tmp_path)
    assert library.owner == "one" and library.signed_in and len(calls) == 1
    assert library.token() == "fresh-id" and "rotated" in saved.read_text()
    command(library, "logout")
    assert not saved.exists() and not Library(tmp_path).signed_in


def test_late_refresh_cannot_restore_logged_out_account(tmp_path, monkeypatch):
    def auth(port, path, *args):
        if "securetoken" in path:
            return {"id_token": "new", "refresh_token": "rotated"}
        return dict(localId="one", email="one@example.test", idToken="first", refreshToken="old")

    monkeypatch.setattr(firebase, "_request", auth)
    library = Library(tmp_path)
    command(library, "login", email="one@example.test", password="testpass")
    previous = library._store
    command(library, "logout")
    previous._expires = 0
    assert previous.token() == "new"
    assert not Library(tmp_path).signed_in


def test_full_slide_deck_and_last_page_fit_the_plan_budget():
    from engine.session.history import History
    with pymupdf.open() as pdf:
        for i in range(144):
            page = pdf.new_page(width=960, height=540)
            page.insert_text((20, 55), f"Slide number {i+1}. " + "Sample text. " * 20)
        raw = pdf.tobytes()
    options = dict(id="slides",name="slides.pdf")
    full = prepare(options,raw)
    assert (full["first"], full["last"], full["total"]) == (1,144,144)
    assert len(full["images"]) == 144
    assert all(f"Slide number {i}." in full["text"] for i in range(1,145))
    assert len(json.dumps([full]).encode()) < 14*1024*1024
    history = History(272_000,"plan")
    assert history.include([full]) and history.images==144
    assert history.tokens == 2200 + full["tokens"]
    last = prepare(dict(options,first=144,last=144),raw)
    assert "Slide number 144." in last["text"] and "Slide number 143." not in last["text"]
    assert len(last["images"]) == 1
    assert pymupdf.Pixmap(base64.b64decode(last["images"][0].split(",")[1])).width == 1536
    for first,end in ((0,2),(3,2),(1,145)):
        with pytest.raises(InvalidMaterial):
            prepare(dict(options,first=first,last=end),raw)


def test_pdf_reader_reuses_only_the_open_original(tmp_path):
    library = Library(tmp_path)
    with pymupdf.open() as doc:
        for width, height in [(480,270),(260,420)]:
            doc.new_page(width=width,height=height).insert_text((20,40),"Page")
        raw = doc.tobytes()
    file = command(library,"upload",name="slides.pdf",data=encode(raw))
    library.guest.read = Mock(wraps=library.guest.read)
    library.guest.items = Mock(wraps=library.guest.items)
    def page(n,reader="open"):
        return command(library,"read_page",id=file["id"],page=n,reader=reader)["image"]
    first = page(1)
    assert first.startswith("data:image/jpeg;base64,") and first != page(2)
    assert page(1) == first
    library.guest.read.assert_called_once()
    library.guest.items.assert_called_once()
    assert "error" in library.handle(dict(op="read_page",id=file["id"],page=3,reader="open"))
    command(library,"close_reader",reader="open")
    assert library._reader is None
    assert page(1,"new") == first
    command(library,"close_reader",reader="open")
    assert page(2,"new") != first
    assert library.guest.read.call_count == 2
    command(library,"delete",id=file["id"])
    assert library._reader is None
