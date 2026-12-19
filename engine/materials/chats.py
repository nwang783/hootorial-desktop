"""Explicitly saved conversations. No device captures or file contents in this store."""
from contextlib import closing, contextmanager
import json
import sqlite3
import time
from uuid import UUID

from ..validation import InvalidMaterial


def _snapshot(data):
    # Copy only fields needed by the desk. Never serialize the session or provider.
    entries = []
    for entry in data["entries"]:
        who = entry["who"]
        if who == "File":
            # Store display metadata only. The reader checks ownership on every open.
            file = entry["file"]
            name, size, pages = file["name"], file["size"], file["pages"]
            if (not isinstance(name, str) or not 1 <= len(name) <= 255 or not name.isprintable()
                    or type(size) is not int or size < 1 or type(pages) is not int or pages < 0):
                raise ValueError
            entries.append(dict(who=who, file=dict(id=str(UUID(file["id"])), name=name, size=size, pages=pages)))
        elif who in ("You", "Hoot") and isinstance(entry["text"], str):
            entries.append(dict(who=who, text=entry["text"]))
        else:
            raise ValueError
    pages = []
    for page in data["pages"]:
        revisions = [[{k: block[k] for k in ("id", "format", "source")} for block in revision]
                     for revision in page["revisions"]]
        for revision in revisions:
            if any(b["format"] not in ("svg", "latex", "html", "note")
                   or not isinstance(b["source"], str) or len(b["source"]) > 65536 for b in revision):
                raise ValueError
        pages.append(dict(id=page["id"], title=page["title"], revisions=revisions))
    files = [{k: ref[k] for k in ("id", "first", "last") if k in ref} for ref in data["files"]]
    if data["mode"] not in ("demo", "local", "developer", "plan"):
        raise ValueError
    payload: dict[str, object] = dict(entries=entries, pages=pages, active=data["active"], files=files,
                   mode=data["mode"], model=data.get("model"), effort=data.get("effort"))
    if data.get("artifactId"):
        payload["artifactId"] = str(UUID(data["artifactId"]))
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(body.encode()) > 12 * 1024 * 1024:
        raise InvalidMaterial("This chat is too large to save locally.")
    return body


class Chats:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def reassign(self, owner, old, new):
        # A failed class operation must roll back local chat changes too.
        if not self.path.exists():
            yield
            return
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE chats SET course=? WHERE owner=? AND course=?", (new, owner, old))
            yield

    def handle(self, owner, event):
        op = event["op"]
        if op == "list_chats" and not self.path.exists():
            return {"chats": []}
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS chats(
                owner TEXT, id TEXT, course TEXT, title TEXT, updated INTEGER, body TEXT,
                PRIMARY KEY(owner,id))""")
            if op == "list_chats":
                rows = db.execute("SELECT id, course, title, updated FROM chats "
                                  "WHERE owner=? ORDER BY updated DESC", (owner,))
                return {"chats": [dict(id=i, course=c, title=t, updated=stamp//1_000_000)
                                  for i, c, t, stamp in rows]}
            key = str(UUID(event["id"]))
            if op == "save_chat":
                title, course = event["title"].strip(), event["course"]
                if not title or len(title) > 100 or len(course) > 255:
                    raise ValueError
                body = _snapshot(event["chat"])
                db.execute("INSERT OR REPLACE INTO chats VALUES(?,?,?,?,?,?)",
                           (owner, key, course, title, time.time_ns(), body))
                return {"id": key, "course": course, "title": title}
            if op == "rename_chat":
                title = event["name"].strip()
                if not title or not title.isprintable() or len(title) > 100:
                    raise InvalidMaterial("Choose a chat name of up to 100 characters.")
                updated = db.execute("UPDATE chats SET title=? WHERE owner=? AND id=?", (title, owner, key))
                if not updated.rowcount:
                    raise InvalidMaterial("This chat is no longer available.")
                return {"id": key, "title": title}
            if op == "delete_chat":
                db.execute("DELETE FROM chats WHERE owner=? AND id=?", (owner, key))
                return {}
            row = db.execute("SELECT body FROM chats WHERE owner=? AND id=?", (owner, key)).fetchone()
            if row is None:
                raise InvalidMaterial("This chat is no longer available.")
            return json.loads(row[0])
