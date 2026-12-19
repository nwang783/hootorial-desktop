"""Authenticated call to the material service. No model or database downloads."""
import json
import os
from functools import lru_cache
from typing import Literal, overload
from urllib.parse import quote, urlsplit

import httpx

from ..settings import LOCAL_DEV, CHECK
from .convert import InvalidMaterial, MAX_BYTES, MAX_PREVIEW


def endpoint():
    if LOCAL_DEV:
        return "http://127.0.0.1:" + ("8792" if CHECK else "8791")
    url = os.environ.get("HOOT_MATERIALS_URL","").rstrip("/")
    if not url and os.getenv("HOOT_DECISIONS_URL") == "http://127.0.0.1:8787":
        return "http://127.0.0.1:8790"
    target = urlsplit(url)
    if target.scheme != "https" or not target.hostname or target.username or target.query or target.fragment:
        raise InvalidMaterial("Configure a secure materials server.")
    return url


@lru_cache(maxsize=1)
def connection():
    # Reuse TLS connections, never an account credential.
    return httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(20,connect=4),
                        limits=httpx.Limits(max_connections=8,keepalive_expiry=60))


@overload
def call(account, path: str, method: str = "GET", *, data: dict | None = None, raw: bytes | None = None,
        binary: Literal[False] = False, preview: bool = False, name: str = "", course: str = "") -> dict: ...


@overload
def call(account, path: str, method: str = "GET", *, data: dict | None = None, raw: bytes | None = None,
        binary: Literal[True], preview: bool = False, name: str = "", course: str = "") -> bytes: ...


def call(account, path, method="GET", *, data=None, raw=None, binary=False, preview=False, name="", course=""):
    headers={"Authorization":"Bearer "+account.token()}
    limit = MAX_BYTES
    if preview:
        path += "?preview=true"
        limit = MAX_PREVIEW
    if raw is not None:
        headers.update({"X-Filename":quote(name,safe=""), "Content-Type":"application/octet-stream"})
        if course:
            headers["X-Course"]=course
    try:
        with connection().stream(method,endpoint()+"/v1/"+path,headers=headers,json=data,content=raw) as response:
            if response.status_code==401:
                raise InvalidMaterial("Sign in again to open your materials.")
            if response.status_code==404:
                raise InvalidMaterial("This class or file is no longer available.")
            if response.status_code==400:
                response.read()
                raise InvalidMaterial(str(response.json().get("detail","Check the file."))[:180])
            response.raise_for_status()
            result=bytearray()
            for part in response.iter_bytes():
                if len(result)+len(part)>limit:
                    raise InvalidMaterial("The material exceeds the size limit.")
                result.extend(part)
            if binary:
                return bytes(result)
            return json.loads(result)
    except httpx.HTTPError:
        raise InvalidMaterial("Cannot reach the materials service. Try again.") from None


class Search:
    def status(self, store, course):
        return call(store,f"classes/{course}/index")

    def retry(self, store, course, file):
        return call(store,f"classes/{course}/index/{file}","POST")

    def search(self, store, course, query, offset=0, *, vector=False, preview=False):
        response=call(store,f"classes/{course}/search","POST",
                      data=dict(query=query,offset=offset,vector=vector,preview=preview))
        image=response.pop("preview",None)
        return response,image
