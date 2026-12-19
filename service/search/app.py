"""Authenticated, single-host material API. Run one process per persistent index."""
from contextlib import asynccontextmanager
from functools import lru_cache
import os
from pathlib import Path
import re
from threading import Lock
from urllib.parse import unquote
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from engine.database import Database
from engine.materials.convert import InvalidMaterial, MAX_BYTES
from .index import Index
from .store import Store


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    query: str = Field(min_length=1,max_length=240)
    offset: int = Field(default=0,ge=0,le=100000)
    vector: bool = False
    preview: bool = False


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1,max_length=255)


@lru_cache(maxsize=1)
def firebase():
    import firebase_admin
    from firebase_admin import auth
    from google.cloud import firestore, storage
    from google.auth.credentials import AnonymousCredentials

    project = os.environ["HOOT_FIREBASE_PROJECT"]
    bucket = os.environ["HOOT_MATERIAL_BUCKET"]
    local = os.getenv("HOOT_MATERIALS_DEV") == "1"
    hosts = ("FIREBASE_AUTH_EMULATOR_HOST","FIRESTORE_EMULATOR_HOST","STORAGE_EMULATOR_HOST")
    if local:
        if (not project.startswith("demo-") or
            not all(re.fullmatch(r'127\.0\.0\.1:\d+',os.environ[k]) for k in hosts[:2]) or
            not re.fullmatch(r'http://127\.0\.0\.1:\d+', os.environ[hosts[2]])):
            raise RuntimeError("Expected isolated loopback emulators.")
    elif any(os.getenv(k) for k in (*hosts,"FIREBASE_STORAGE_EMULATOR_HOST")):
        raise RuntimeError("Emulators are disabled in production.")
    app = firebase_admin.initialize_app(options={"projectId":project}, name="hoot-materials")
    creds = AnonymousCredentials() if local else None
    db = firestore.Client(project=project,credentials=creds)
    blobs = storage.Client(project=project,credentials=creds).bucket(bucket)
    def authenticate(token: str) -> Store:
        uid = auth.verify_id_token(token,app=app,check_revoked=not local)["uid"]
        if not uid or "/" in uid or uid in (".",".."):
            raise ValueError
        return Store(uid,db,blobs)
    return authenticate


def account(authorization: str = Header(default="")) -> Store:
    scheme,_,token = authorization.partition(" ")
    if scheme.lower()=="bearer" and token:
        try:
            return firebase()(token)
        except Exception:
            pass
    raise HTTPException(401,"Sign in again.")


@asynccontextmanager
async def lifespan(app):
    firebase()
    path = Path(os.environ["HOOT_INDEX_DB"])
    db = Database(path)
    if os.getenv("HOOT_MATERIALS_DEV")=="1" and os.getenv("HOOT_CHECK")=="1":
        app.state.index=Index(db,None)
    else:
        app.state.index=Index(db)
        if os.getenv("HOOT_WARM_INDEX") == "1":
            from .encoder import encode
            await run_in_threadpool(encode, "Ready", query=True)
    try:
        yield
    finally:
        app.state.index.close()


app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
# Serialize changes per owner, including reconciliation with Storage and Firestore.
guards = [Lock() for _ in range(64)]


def guard(store: Store):
    return guards[hash(store.owner)%len(guards)]


@app.exception_handler(RequestValidationError)
@app.exception_handler(InvalidMaterial)
async def bad_request(request, exc):
    message = str(exc) if isinstance(exc,InvalidMaterial) else "Invalid material request."
    return JSONResponse({"detail":message},status_code=400)


@app.exception_handler(LookupError)
async def missing(request, exc):
    return JSONResponse({"detail":"Material not found."},status_code=404)


@app.middleware("http")
async def protect(request, call_next):
    length = request.headers.get("content-length","0")
    limit = MAX_BYTES if request.url.path=="/v1/materials/upload" else 4096
    if not length.isascii() or not length.isdecimal() or len(length)>10 or int(length)>limit or "transfer-encoding" in request.headers:
        return JSONResponse({"detail":"Request too large."},status_code=413)
    try:
        result = await call_next(request)
    except Exception:
        return JSONResponse({"detail":"Materials are unavailable."},status_code=503)
    result.headers["Cache-Control"]="no-store"
    return result


@app.get("/health")
def health():
    return {"service":"materials"}


@app.get("/v1/materials")
def listing(store: Store = Depends(account)):
    with guard(store):
        items=store.items()
        app.state.index.sync(store,items)
        return {"items":items}


@app.post("/v1/classes")
def create(body:Name,store: Store = Depends(account)):
    with guard(store):
        return store.add(body.name)


@app.patch("/v1/classes/{course}")
def rename(course:UUID,body:Name,store: Store = Depends(account)):
    with guard(store):
        store.edit_class(str(course),body.name)
        return {}


@app.delete("/v1/classes/{course}")
def drop_class(course:UUID,store: Store = Depends(account)):
    with guard(store):
        store.edit_class(str(course),None)
        app.state.index.remove(store.owner,str(course))
        return {}


@app.post("/v1/materials/upload")
async def upload(request:Request, x_filename:str=Header(max_length=1024),
                 x_course:UUID|None=Header(default=None),store: Store = Depends(account)):
    if request.headers.get("content-type")!="application/octet-stream":
        raise HTTPException(415,"Expected a binary file.")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>MAX_BYTES:
            raise HTTPException(413,"File exceeds 8 MB.")
        raw.extend(chunk)

    def persist() -> dict:
        with guard(store):
            entry=store.add(unquote(x_filename),str(x_course) if x_course else "",bytes(raw))
            app.state.index.schedule(store,entry)
            return entry
    return await run_in_threadpool(persist)


@app.get("/v1/materials/{key}")
def original(key:UUID,preview:bool=False,store: Store = Depends(account)):
    with guard(store):
        return Response(store.read(str(key), preview=preview),media_type="application/octet-stream",
                        headers={"Content-Disposition":"attachment","X-Content-Type-Options":"nosniff"})


@app.delete("/v1/materials/{key}")
def delete(key:UUID,store: Store = Depends(account)):
    with guard(store):
        entry=store.delete(str(key))
        app.state.index.remove(store.owner,entry["course"],str(key))
        return {}


@app.get("/v1/classes/{course}/index")
def status(course:UUID,store: Store = Depends(account)):
    with guard(store):
        store.get(str(course),"class")
        return app.state.index.status(store.owner,str(course))


@app.post("/v1/classes/{course}/index/{key}")
def retry(course:UUID,key:UUID,store: Store = Depends(account)):
    with guard(store):
        store.get(str(course),"class")
        file=store.get(str(key),"file")
        if file["course"]!=str(course):
            raise LookupError
        app.state.index.schedule(store,file,retry=True)
        return {}


@app.post("/v1/classes/{course}/search")
def search(course:UUID,body:Query,store: Store = Depends(account)):
    with guard(store):
        store.get(str(course),"class")
        result,image=app.state.index.search(store,str(course),body.query,body.offset,
                                            vector=body.vector,preview=body.preview)
        return {**result,"preview":image}
