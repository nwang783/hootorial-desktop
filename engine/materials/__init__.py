"""Session-independent originals and links to files in locally saved chats."""

import asyncio
import sqlite3
import time
from threading import Lock
from uuid import uuid4

from . import firebase, metrics
from .convert import InvalidMaterial, content, decode, inspect, office_kind, prepare
from .guest import Guest
from .chats import Chats


class Library:
    def __init__(self, root=None):
        self.guest = Guest(root)
        self.chats = Chats(self.guest.path.with_name("chats.sqlite3"))
        self._saved = self.guest.path.with_name("account.json")
        self._store = firebase.restore(self._saved) or self.guest
        self._commands = Lock()
        self._reader = None
        self._study = None
        self._reports = asyncio.Lock()

    @property
    def study(self):
        if self._study is None:
            from ..study import Study
            self._study = Study(self.guest.path.with_name("study.sqlite3"))
        return self._study

    def lesson_study(self, course):
        with self._commands:
            return self.study.lesson(self._store,course)

    def close(self):
        self._study = self._reader = None

    @property
    def owner(self) -> str:
        return self._store.owner

    @property
    def signed_in(self) -> bool:
        return not isinstance(self._store, Guest)

    @property
    def personal(self):
        return self.signed_in and self._store.email.lower() != firebase.GOOGLE_TEST_EMAIL

    def token(self) -> str:
        """A current ID token of the class account. It can refresh over the network."""
        if isinstance(self._store, Guest):
            raise firebase.EmulatorError("Sign in to use this service.")
        return self._store.token()

    def handle(self, event: dict) -> dict:
        reply = {"type": "library", "requestId": event.get("requestId")}
        try:
            with self._commands:
                reply["result"] = self._dispatch(event)
        except (InvalidMaterial, firebase.EmulatorError) as error:
            reply["error"] = str(error)
        except (OSError, sqlite3.Error, ValueError, KeyError, IndexError, TypeError):
            reply["error"] = "Cannot open your materials. Check your storage and try again."
        return reply

    def activate(self, account):
        self.close()
        if not isinstance(self._store, Guest):
            self._store.detach()
        account.attach(self._saved)
        self._store = account
        return {"email": self._store.email}

    def _dispatch(self, event):
        op = event["op"]
        if op in ("login", "register", "google"):
            account = firebase.sign_in(op, event.get("email"), event.get("password"))
            return self.activate(account)
        if op == "logout":
            self.close()
            if not isinstance(self._store, Guest):
                self._store.detach()
            self._saved.unlink(missing_ok=True)
            self._store = self.guest
            return {"email": ""}
        store = self._store
        if op == "account":
            return {"email": store.email}
        if event.get("account", "") != store.email:
            raise InvalidMaterial("The account changed. Open your materials again.")
        from ..study import ACTIONS
        if op in ACTIONS:
            if not self.signed_in:
                raise InvalidMaterial("Sign in to open your class.")
            return self.study.handle(store,event)
        if op in ("list_chats", "save_chat", "get_chat", "rename_chat", "delete_chat"):
            if not self.signed_in:
                raise InvalidMaterial("Sign in to open your chats.")
            return self.chats.handle(self.owner, event)
        if op == "close_reader":
            if self._reader and self._reader[0][1] == event["reader"]:
                self._reader = None
            return {}
        if op == "read_page":
            # One bounded in-memory document for the lifetime of the open reader.
            key = (self.owner, event["reader"], event["id"])
            if not self._reader or self._reader[0] != key:
                self._reader = None
                item = next((i for i in store.items() if i["id"] == event["id"] and
                             i["type"] == "file" and i["pages"] > 0), None)
                if not item:
                    raise InvalidMaterial("This document is no longer available.")
                self._reader = (key, item["name"], content(store, item["id"], item["name"]))
            _, name, raw = self._reader
            page = event["page"]
            result = prepare(dict(id=event["id"], name=name, first=page, last=page), raw)
            return {"image": result["images"][0]}
        if op == "share_page":
            # Render one page in memory. The user did not select a library upload.
            page = event["page"]
            result = prepare(dict(id="preview", name="preview.pdf", data=event["data"], first=page, last=page))
            return {"image": result["images"][0], "total": result["total"]}
        rows = store.items()
        if op == "list":
            return {"items": sorted(rows, key=lambda row: row["created"], reverse=True)}
        if op in ("class", "upload"):
            return self._save(event, rows)
        item = next((row for row in rows if row["id"] == event.get("id")), None)
        if not item:
            raise InvalidMaterial("This item is no longer available. Open your materials again.")
        if item["type"] == "class" and op in ("rename_class", "delete_class", "delete"):
            files = [row for row in rows if row["course"] == item["id"]]
            if op == "delete" and files:
                raise InvalidMaterial("Remove the files from this class first.")
            name = self._name(event, rows, item["id"]) if op == "rename_class" else ""
            with self.chats.reassign(self.owner, item["name"], name):
                store.edit_class(item, name, files)
            if not name and self.signed_in:
                self.study.memory.clear_class(self.owner,item["id"])
            return {"id": item["id"], "name": name}
        if op == "delete":
            if self._reader and self._reader[0][2] == item["id"]:
                self._reader = None
            store.delete(item)
            return {}
        if op == "prepare" and item["type"] == "file":
            return prepare({**event, "name": item["name"]}, content(store, item["id"], item["name"]))
        raise InvalidMaterial("Choose a saved file.")

    @staticmethod
    def _name(event, rows, current=None):
        name = event["name"].strip()
        if not name or len(name) > 255 or not name.isprintable():
            raise InvalidMaterial("Choose a shorter name without control characters.")
        if event["op"] != "upload" and any(
            row["type"] == "class" and row["id"] != current and row["name"].casefold() == name.casefold()
            for row in rows
        ):
            raise InvalidMaterial("This class already exists.")
        return name

    def _save(self, event, rows):
        name = self._name(event, rows)
        raw, course, pages = None, "", 0
        if event["op"] == "upload":
            course = event.get("course", "")
            if course and not any(row["type"] == "class" and row["id"] == course for row in rows):
                raise InvalidMaterial("Choose an existing class or no class.")
            raw = decode(event["data"])
            if office_kind(name):
                if not self.signed_in:
                    raise InvalidMaterial("Sign in to upload a PowerPoint or Word file.")
                # The server validates the package and returns the rendered page count.
            else:
                pages = inspect(name, raw)
        entry = dict(id=str(uuid4()), name=name, course=course, pages=pages,
                     type="file" if raw else "class", size=len(raw or b""),
                     created=time.time_ns() // 1_000_000)
        return self._store.add(entry,raw) or entry

    def report(self, summary):
        # Capture the owner synchronously. A delayed task must never use the next account.
        return self._report(self._store, summary)

    async def _report(self, store, summary):
        if not metrics.valid(summary):
            return False
        async with self._reports:
            for attempt in range(2):
                try:
                    await asyncio.to_thread(store.report, summary)
                    return True
                except (firebase.EmulatorError, OSError, sqlite3.Error):
                    if attempt == 0:
                        await asyncio.sleep(0.25)
        return False
