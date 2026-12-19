"""Local page-level index. Only excerpts and one requested page leave the index."""
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
from threading import Lock
from typing import Protocol

import numpy as np

from engine.database import Database
from engine.materials.convert import content, material_kind
from engine.validation import InvalidMaterial, clean, page_offset

from . import MAX_PAGES, encoder
from .pages import extract, picture

HITS = 3
MAX_CHUNKS = 6000


class Source(Protocol):
    """The index reads originals and previews. It cannot edit catalog records."""
    @property
    def owner(self) -> str: ...

    def read(self, key: str, *, preview: bool = False) -> bytes: ...


class Index:
    def __init__(self, memory: Database, embed=encoder.encode) -> None:
        self.db, self.embed = memory.db, embed
        self.extractor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="class-pages")
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="class-vectors")
        self.lock = Lock()
        self.pending: set[tuple[str, str, str]] = set()
        self.closed = False
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS documents(
                  owner TEXT, course TEXT, file TEXT, model TEXT, status TEXT,
                  PRIMARY KEY(owner,course,file));
                CREATE TABLE IF NOT EXISTS chunks(
                  id INTEGER PRIMARY KEY, owner TEXT, course TEXT, file TEXT,
                  name TEXT, page INTEGER, visual INTEGER, body TEXT, vector BLOB);
                CREATE INDEX IF NOT EXISTS by_class ON chunks(owner,course,file);
                CREATE VIRTUAL TABLE IF NOT EXISTS keywords USING fts5(name,body,content='chunks',content_rowid='id');
                CREATE TRIGGER IF NOT EXISTS put_chunk AFTER INSERT ON chunks BEGIN
                  INSERT INTO keywords(rowid,name,body) VALUES(new.id,new.name,new.body);
                END;
                CREATE TRIGGER IF NOT EXISTS drop_chunk AFTER DELETE ON chunks BEGIN
                  INSERT INTO keywords(keywords,rowid,name,body) VALUES('delete',old.id,old.name,old.body);
                END;
            """)

    def close(self) -> None:
        with self.lock:
            self.closed = True
            self.pending.clear()
        self.extractor.shutdown(wait=False,cancel_futures=True)
        self.worker.shutdown(wait=False,cancel_futures=True)

    def remove(self, owner: str, course: str, file: str | None = None) -> None:
        scope = (owner,course) if not file else (owner,course,file)
        with self.lock, self.db() as db:
            self.pending = {k for k in self.pending if k[:len(scope)] != scope}
            for table in ("chunks","documents"):
                db.execute(f"DELETE FROM {table} WHERE owner=? AND course=?" + (" AND file=?" if file else ""), scope)

    def sync(self, store: Source, items: list[dict]) -> None:
        files = {(r["course"],r["id"]):r for r in items if r["course"] and r["type"]=="file"}
        with self.db() as db:
            existing = db.execute("SELECT * FROM documents WHERE owner=?", (store.owner,)).fetchall()
        for row in existing:
            key = (row["course"],row["file"])
            if key not in files:
                self.remove(store.owner,*key)
            elif row["model"] == encoder.MODEL and row["status"] not in ("indexing","embedding"):
                del files[key]
        for entry in files.values():
            self.schedule(store,entry)

    def schedule(self, store: Source, entry: dict, retry: bool = False) -> None:
        if not entry["course"] or entry["type"] != "file":
            return
        key = (store.owner,entry["course"],entry["id"])
        with self.lock, self.db() as db:
            if self.closed or key in self.pending:
                return
            row = db.execute("SELECT * FROM documents WHERE owner=? AND course=? AND file=?",key).fetchone()
            if row and not retry:
                if row["model"] == encoder.MODEL and row["status"] not in ("indexing","embedding"):
                    return
                if row["model"] != encoder.MODEL:
                    db.execute("UPDATE chunks SET vector=NULL WHERE owner=? AND course=? AND file=?",key)
            status = "too_large" if entry["pages"] > MAX_PAGES else "indexing"
            db.execute("INSERT OR REPLACE INTO documents VALUES(?,?,?,?,?)",(*key,encoder.MODEL,status))
            if status == "indexing":
                self.pending.add(key)
                self.extractor.submit(self._index,store,entry,key)

    def _finish(self, key: tuple[str, str, str], status: str) -> None:
        with self.lock, self.db() as db:
            if key in self.pending:
                db.execute("UPDATE documents SET status=? WHERE owner=? AND course=? AND file=?", (status,*key))
                self.pending.discard(key)

    def _index(self, store: Source, entry: dict, key: tuple[str, str, str]) -> None:
        # Publish full text first. A large slide deck must not hold up keyword
        # indexing of the other files in the same upload.
        if key not in self.pending:
            return
        try:
            with self.db() as db:
                exists = db.execute("""SELECT 1 FROM chunks
                    WHERE owner=? AND course=? AND file=? LIMIT 1""",key).fetchone()
            if not exists:
                raw = content(store, entry["id"], entry["name"])
                rows = []
                for page, visual, body in extract(raw,entry,lambda:key not in self.pending):
                    if len(rows) >= MAX_CHUNKS:
                        self._finish(key,"too_large")
                        return
                    rows.append((*key,entry["name"],page,int(visual),body))
                with self.lock, self.db() as db:
                    if key not in self.pending:
                        return
                    db.executemany("""INSERT INTO chunks(owner,course,file,name,page,visual,body)
                                      VALUES(?,?,?,?,?,?,?)""",rows)
            if not self.embed:
                self._finish(key,"keyword_only")
                return
            with self.lock, self.db() as db:
                if key in self.pending:
                    db.execute("UPDATE documents SET status='embedding' WHERE owner=? AND course=? AND file=?",key)
                    self.worker.submit(self._vectors,store,entry,key)
        except Exception:
            self._finish(key,"failed")

    def _vectors(self, store: Source, entry: dict, key: tuple[str, str, str]) -> None:
        if key not in self.pending:
            return
        try:
            with self.db() as db:
                todo = db.execute("""SELECT id,page,visual,body FROM chunks WHERE owner=? AND course=? AND file=?
                                   AND vector IS NULL ORDER BY id""",key).fetchall()
            raw = content(store, entry["id"], entry["name"]) if any(c["visual"] for c in todo) else None
            kind = material_kind(entry["name"], raw) if raw else None
            for chunk in todo:
                if key not in self.pending:
                    return
                image = None
                if chunk["visual"]:
                    if raw is None or kind is None:
                        raise InvalidMaterial("Missing page for visual search.")
                    image = picture(raw, kind, chunk["page"])
                vector = self.embed(entry["name"]+"\n"+chunk["body"], image)
                with self.db() as db:
                    db.execute("UPDATE chunks SET vector=? WHERE id=? AND owner=? AND course=? AND file=?",
                               (vector.tobytes(),chunk["id"],*key))
        except Exception:
            # The text remains usable. A retry continues with the missing vectors.
            self._finish(key,"keyword_only")
        else:
            self._finish(key,"ready")

    def status(self, owner: str, course: str) -> dict[str, str]:
        with self.db() as db:
            return {r["file"]: r["status"] for r in db.execute(
                "SELECT file,status FROM documents WHERE owner=? AND course=?", (owner,course))}

    def search(self, store: Source, course: str, query: str, offset: int = 0, *,
               vector: bool = False, preview: bool = False) -> tuple[dict, str | None]:
        query = clean(query,240)
        scope = (store.owner,course)
        offset = page_offset(offset)
        states = self.status(*scope)
        partial = "indexing" in states.values() or (vector and "embedding" in states.values())
        picture_url = None
        first_word = ""
        with self.db() as db:
            if vector:
                if not self.embed:
                    raise InvalidMaterial("EmbeddingGemma 2 is not installed.")
                if db.execute("SELECT 1 FROM chunks WHERE owner=? AND course=? AND vector IS NOT NULL",scope).fetchone():
                    try:
                        q = self.embed(query, query=True)
                    except Exception:
                        raise InvalidMaterial("Semantic search is unavailable. Try keywords.") from None
                    db.create_function("similarity",1,lambda blob:float(np.frombuffer(blob,np.float32) @ q))
                    rows = db.execute("""SELECT * FROM chunks WHERE owner=? AND course=? AND vector IS NOT NULL
                         ORDER BY similarity(vector) DESC,id LIMIT ? OFFSET ?""",(*scope,HITS+1,offset)).fetchall()
                elif "keyword_only" in states.values() and not partial:
                    raise InvalidMaterial("Semantic search is unavailable. Try keywords.")
                else:
                    rows = []
            else:
                words = re.findall(r"\w+",query)[:12]
                if not words:
                    raise InvalidMaterial("Enter a word or number.")
                first_word = words[0].casefold()
                terms = " AND ".join('"'+word+'"*' for word in words)
                rows = db.execute("""SELECT c.* FROM keywords JOIN chunks c ON c.id=keywords.rowid
                    WHERE keywords MATCH ? AND owner=? AND course=? ORDER BY rank,c.id LIMIT ? OFFSET ?""",
                    (terms,*scope,HITS+1,offset)).fetchall()
        hits = []
        for row in rows[:HITS]:
            text = row["body"]
            start = 0 if vector else max(0,text.casefold().find(first_word)-80)
            hits.append(dict(file=row["file"],name=row["name"],page=row["page"],excerpt=text[start:start+420]))
        if hits and preview and Path(hits[0]["name"]).suffix.lower() not in (".md",".markdown",".txt"):
            raw = content(store, hits[0]["file"], hits[0]["name"])
            image = picture(raw,material_kind(hits[0]["name"],raw),hits[0]["page"])
            picture_url = "data:image/jpeg;base64," + b64encode(image).decode()
        unavailable = {"failed","too_large"} | ({"keyword_only"} if vector else set())
        return {"hits":hits, "indexing":partial, "unavailable_files":sum(s in unavailable for s in states.values()),
                "next_offset":offset+HITS if len(rows)>HITS else None}, picture_url
