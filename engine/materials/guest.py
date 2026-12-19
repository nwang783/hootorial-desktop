"""Guest originals and counters never use Firebase."""

import json
import os
import sqlite3
import sys
import time
from contextlib import contextmanager, closing
from pathlib import Path


def default_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Hootorial"
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "Hootorial"
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share")) / "Hootorial"


class Guest:
    owner, email = "guest", ""

    def __init__(self, root):
        self.path = (root or default_path()) / "guest.sqlite3"

    @contextmanager
    def _db(self):
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, meta TEXT, original BLOB)")
            db.execute("CREATE TABLE IF NOT EXISTS metrics(id TEXT PRIMARY KEY, started INTEGER, data TEXT)")
            yield db

    def items(self):
        if not self.path.exists():
            return []
        with self._db() as db:
            return [json.loads(row[0]) for row in db.execute("SELECT meta FROM items")]

    def add(self, entry, raw):
        with self._db() as db:
            db.execute("INSERT INTO items VALUES(?, ?, ?)", (entry["id"], json.dumps(entry), raw))

    def read(self, key: str, *, preview: bool = False) -> bytes:
        if preview:
            raise LookupError("Guest storage has no server-generated previews.")
        with self._db() as db:
            return db.execute("SELECT original FROM items WHERE id=?", (key,)).fetchone()[0]

    def edit_class(self, entry, name, files):
        with self._db() as db:
            if name:
                db.execute("UPDATE items SET meta=? WHERE id=?", (json.dumps(dict(entry, name=name)), entry["id"]))
            else:
                db.executemany("UPDATE items SET meta=? WHERE id=?",
                               [(json.dumps(dict(row, course="")), row["id"]) for row in files])
                db.execute("DELETE FROM items WHERE id=?", (entry["id"],))

    def delete(self, entry):
        with self._db() as db:
            db.execute("DELETE FROM items WHERE id=?", (entry["id"],))

    def report(self, summary):
        with self._db() as db:
            db.execute("DELETE FROM metrics WHERE started < ?", (time.time() - 30 * 86400,))
            prior = db.execute("SELECT data FROM metrics WHERE id=?", (summary["session_id"],)).fetchone()
            if prior:
                previous = json.loads(prior[0])
                if previous["complete"] or previous["duration"] > summary["duration"]:
                    return
            db.execute("INSERT OR REPLACE INTO metrics VALUES(?, ?, ?)",
                       (summary["session_id"], summary["started"], json.dumps(summary)))
