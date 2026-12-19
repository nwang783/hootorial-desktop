"""Run against an isolated local suite with HOOT_TEST_EMULATORS=1."""

import os
from time import time
from uuid import uuid4

import pytest

from engine.materials import firebase as fb
from engine.session.metrics import Metrics
from engine.session.timing import Timing


@pytest.mark.skipif(os.getenv("HOOT_TEST_EMULATORS") != "1", reason="Requires local Firebase suite")
def test_local_rules_and_accounts():
    email = f"test-{uuid4()}@example.test"
    password = uuid4().hex
    student = fb.sign_in("register", email, password)
    other = fb.sign_in("google")
    assert student.owner != other.owner
    raw = b"Only the owner can read this."
    entry = dict(id=str(uuid4()), type="file", name="exercise.txt", pages=0,
                 created=int(time() * 1000), size=len(raw), course="")
    entry = student.add(entry, raw)
    student = fb.sign_in("login", email, password)
    student._expires = 0  # Exercise the local token refresh too.
    assert student.items() == [entry]
    assert student.read(entry["id"]) == raw
    # Even the owner must use the authenticated upload endpoint.
    with pytest.raises(fb.EmulatorError):
        student._call(fb.STORE, f"{fb.DOCUMENTS}/students/{student.owner}/items")
    with pytest.raises(fb.EmulatorError):
        student._call(fb.FILES, fb.BUCKET+"?name=students%2F"+student.owner+"%2Fitems%2F"+str(uuid4()), "POST", raw)
    with pytest.raises(fb.EmulatorError):
        other._call(fb.STORE, f"{fb.DOCUMENTS}/students/{student.owner}/items")
    with pytest.raises(fb.EmulatorError):
        other._call(fb.FILES, f"{fb.BUCKET}/students%2F{student.owner}%2Fitems%2F{entry['id']}?alt=media", binary=True)

    session = Metrics(Timing(lambda: 1.0), "local", "other")
    session.count["direct"] += 1
    initial = session.summary(.2)
    final = session.summary(.2, "end")
    student.report(initial)
    student.report(final)
    student.report(final)
    path = f"{fb.DOCUMENTS}/telemetry/{student.owner}/sessions/{initial['session_id']}"
    with pytest.raises(fb.EmulatorError):
        other._call(fb.STORE, path, "PATCH", fb._encode(final)["mapValue"])
    with pytest.raises(fb.EmulatorError):
        student._call(fb.STORE, path)
    with pytest.raises(fb.EmulatorError):
        student.report(initial)
    for invalid in ({"student_text": "private"}, {"counters": {"direct": "private"}}, {"usage": {"secret": 0}}):
        with pytest.raises(fb.EmulatorError):
            student.report({**initial, "session_id": str(uuid4()), **invalid})
    student.delete(entry)
    assert not student.items()


@pytest.mark.skipif(os.getenv("HOOT_TEST_EMULATORS") != "1", reason="Requires local Firebase suite")
def test_chatgpt_profile_is_scoped_to_verified_registration():
    profile = uuid4().hex
    student = fb.external_account(profile, "chatgpt")
    assert student.owner != fb.external_account(profile, "google").owner
    assert student.owner == fb.external_account(profile, "chatgpt").owner
    assert student.owner != fb.external_account(uuid4().hex, "chatgpt").owner
    assert student.items() == []
    with pytest.raises(fb.EmulatorError):
        fb.sign_in("register", student.email, "example-password")


@pytest.mark.skipif(os.getenv("HOOT_TEST_EMULATORS") != "1", reason="Requires local Firebase suite")
def test_class_changes_keep_chats_and_files(tmp_path):
    import base64
    from engine.materials import Library
    library = Library(tmp_path)
    student = fb.sign_in("register", f"{uuid4()}@example.test", uuid4().hex)
    library.activate(student)

    def execute(op, **fields):
        result = library.handle(dict(op=op, account=student.email, **fields))
        assert "result" in result, result.get("error")
        return result["result"]

    course = execute("class", name="Algebra")
    execute("class", name="Geometry")
    file = execute("upload", course=course["id"], name="notes.md", data=base64.b64encode(b"Algebra notes").decode())
    chat = execute("save_chat", title="Solving for x", id=str(uuid4()), course=course["name"],
                   chat=dict(mode="demo", entries=[], files=[{"id":file["id"]}], pages=[],active=""))
    assert "error" in library.handle(dict(op="rename_class", account=student.email, id=course["id"], name=" geometry "))
    execute("rename_class", id=course["id"], name="Algebra I")
    assert execute("list_chats")["chats"][0]["course"] == "Algebra I"
    rows = {i["id"]: i for i in execute("list")["items"]}
    assert rows[course["id"]]["name"] == "Algebra I"
    assert rows[file["id"]] == file
    with pytest.raises(fb.EmulatorError):
        student._call(fb.STORE, f"{fb.DOCUMENTS}/{student._items}/{file['id']}", "PATCH",
                      fb._encode(dict(file, name="renamed.md"))["mapValue"])
    execute("delete_class", id=course["id"])
    rows = {i["id"]: i for i in execute("list")["items"]}
    assert course["id"] not in rows and rows[file["id"]]["course"] == ""
    assert execute("list_chats")["chats"][0]["course"] == ""
    assert execute("get_chat", id=chat["id"])["files"][0]["id"] == file["id"]
    assert student.read(file["id"]) == b"Algebra notes"
