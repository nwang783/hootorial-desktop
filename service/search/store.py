"""Backend-only Firebase access. Document and object paths always start at the verified UID."""
from contextlib import suppress
from hashlib import sha256
from io import BytesIO
import time
from uuid import uuid4

from google.api_core.exceptions import NotFound
from PIL import Image
from engine.materials.convert import MAX_BYTES, MAX_PREVIEW, InvalidMaterial, inspect, material_kind, office_kind
from . import office
from . import MAX_PAGES


def validate(name: str, raw: bytes, *, preview: bool = False) -> int:
    if not 0 < len(raw) <= (MAX_PREVIEW if preview else MAX_BYTES):
        raise InvalidMaterial("Choose a nonempty file of up to 8 MB.")
    kind = material_kind(name,raw)
    if kind == "pdf" and not raw.startswith(b"%PDF-"):
        raise InvalidMaterial("Invalid PDF.")
    if kind in ("png","jpeg","webp"):
        try:
            with Image.open(BytesIO(raw),formats=[kind.upper()]) as image:
                if getattr(image,"is_animated",False) or image.width * image.height > 32_000_000:
                    raise ValueError
                image.verify()
        except (OSError,ValueError,Image.DecompressionBombError):
            raise InvalidMaterial("Use a valid still image.") from None
    pages = inspect(name,raw)
    if pages > MAX_PAGES:
        raise InvalidMaterial(f"Use a PDF of up to {MAX_PAGES} pages.")
    return pages


def title(value: str) -> str:
    value = value.strip()
    if not value or len(value)>255 or not value.isprintable() or "/" in value or "\\" in value or value in (".",".."):
        raise InvalidMaterial("Choose a short name without path separators.")
    return value


class Store:
    def __init__(self, owner: str, db, bucket) -> None:
        self.owner, self.db, self.bucket = owner, db, bucket
        self.collection = db.collection("students").document(owner).collection("items")

    def items(self) -> list[dict]:
        return [doc.to_dict() for doc in self.collection.stream(timeout=8)]

    def get(self, key: str, kind: str) -> dict:
        doc = self.collection.document(key).get(timeout=5)
        row = doc.to_dict()
        if not row or row.get("id") != key or row.get("type") != kind:
            raise LookupError
        return row

    def blob(self, key: str, *, preview: bool = False):
        folder = "previews" if preview else "items"
        return self.bucket.blob(f"students/{self.owner}/{folder}/{key}")

    def read(self, key: str, *, preview: bool = False) -> bytes:
        entry = self.get(key,"file")
        if preview:
            if not entry.get("previewSha256"):
                raise LookupError
            raw = self.blob(key,preview=True).download_as_bytes(start=0,end=MAX_PREVIEW,timeout=10,retry=None)
            if len(raw) != entry["previewSize"] or sha256(raw).hexdigest() != entry["previewSha256"]:
                raise InvalidMaterial("The stored preview does not match its metadata.")
            return raw
        blob = self.blob(key)
        raw = blob.download_as_bytes(start=0,end=MAX_BYTES,timeout=10,retry=None)
        if len(raw) != entry["size"] or len(raw) > MAX_BYTES or (
                entry.get("sha256") and sha256(raw).hexdigest()!=entry["sha256"]):
            raise InvalidMaterial("The stored file does not match its metadata.")
        if not entry.get("sha256"):
            # Backfill immutable originals from earlier development builds.
            if validate(entry["name"],raw) != entry["pages"]:
                raise InvalidMaterial("The original does not match its page count.")
            self.collection.document(key).update({"sha256":sha256(raw).hexdigest()})
        return raw

    def check_class(self, name: str, current: str | None = None) -> None:
        if any(r["type"]=="class" and r["id"]!=current and r["name"].casefold()==name.casefold()
               for r in self.items()):
            raise InvalidMaterial("This class already exists.")

    def add(self, name: str, course: str = "", raw: bytes | None = None) -> dict:
        name = title(name)
        key = str(uuid4())
        entry = dict(id=key, name=name, course=course, type="class", size=0, pages=0,
                     created=time.time_ns()//1_000_000)
        if raw is None:
            self.check_class(name)
            self.collection.document(key).create(entry)
            return entry
        if course:
            self.get(course,"class")
        digest = sha256(raw).hexdigest()
        items = self.items()
        for old in items:
            if old.get("sha256")==digest and old["course"]==course:
                return old
        remaining = 512*1024*1024 - sum(i["size"] + i.get("previewSize",0) for i in items)
        if len(items)>=1000 or len(raw)>remaining:
            raise InvalidMaterial("Material storage is full.")
        kind = office_kind(name)
        preview = None
        if kind:
            if not 0 < len(raw) <= MAX_BYTES:
                raise InvalidMaterial("Choose a nonempty file of up to 8 MB.")
            preview = office.render(raw,kind)
            if len(raw)+len(preview)>remaining:
                raise InvalidMaterial("Material storage is full.")
            pages = validate("preview.pdf",preview,preview=True)
            entry.update(previewSize=len(preview),previewSha256=sha256(preview).hexdigest())
        else:
            pages = validate(name,raw)
        entry.update(type="file",size=len(raw),pages=pages,sha256=digest)
        blob = self.blob(key)
        blob.upload_from_string(raw,content_type="application/octet-stream",if_generation_match=0,
                                timeout=12,retry=None)
        try:
            if preview:
                self.blob(key,preview=True).upload_from_string(preview,content_type="application/pdf",
                                                             if_generation_match=0,timeout=12,retry=None)
            self.collection.document(key).create(entry)
        except Exception:
            if preview:
                with suppress(Exception):
                    self.blob(key,preview=True).delete(timeout=5,retry=None)
            with suppress(Exception):
                blob.delete(timeout=5,retry=None)
            raise
        return entry

    def edit_class(self, key: str, name: str | None) -> None:
        self.get(key,"class")
        ref = self.collection.document(key)
        if name:
            name = title(name)
            self.check_class(name,key)
            ref.update({"name":name})
            return
        batch = self.db.batch()
        for item in self.items():
            if item["course"]==key:
                batch.update(self.collection.document(item["id"]),{"course":""})
        batch.delete(ref)
        batch.commit()

    def delete(self, key: str) -> dict:
        item = self.get(key,"file")
        if item.get("previewSha256"):
            with suppress(NotFound):
                self.blob(key,preview=True).delete(timeout=8,retry=None)
        with suppress(NotFound):
            self.blob(key).delete(timeout=8,retry=None)
        self.collection.document(key).delete()
        return item
