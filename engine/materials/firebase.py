"""Private Firebase emulator client. No production URLs, credentials or redirects."""

import json
import os
import tempfile
import time
from contextlib import suppress
from http.client import HTTPConnection, HTTPException
from threading import Lock
from typing import Literal, overload
from urllib.parse import quote, urlencode

from ..settings import PORT_OFFSET
from .convert import MAX_BYTES
from .api import call as materials

PROJECT = "demo-hootorial-desktop"
AUTH, STORE, FILES = 9112 + PORT_OFFSET, 8182 + PORT_OFFSET, 9212 + PORT_OFFSET
DOCUMENTS = f"/v1/projects/{PROJECT}/databases/(default)/documents"
BUCKET = f"/v0/b/{PROJECT}.appspot.com/o"
GOOGLE_TEST_EMAIL = "google-demo@example.test"


class EmulatorError(Exception):
    pass


@overload
def _request(port: int, path: str, method: str = "GET", data: dict | bytes | None = None, token: str = "", *,
        binary: Literal[False] = False) -> dict: ...


@overload
def _request(port: int, path: str, method: str = "GET", data: dict | bytes | None = None, token: str = "", *,
        binary: Literal[True]) -> bytes: ...


def _request(port, path, method="GET", data=None, token="", *, binary=False):
    """Do not use the system proxy, follow redirects or expose error bodies."""
    connection = HTTPConnection("127.0.0.1", port, timeout=4)
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    if isinstance(data, dict):
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    elif isinstance(data, bytes):
        headers["Content-Type"] = "application/octet-stream"
    try:
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        if method == "DELETE" and response.status == 404:
            return {}  # A prior attempt may already have removed the original.
        if response.status >= 300:
            if port == AUTH:
                raise EmulatorError("Cannot sign in. Check the test account and password.")
            raise EmulatorError("Cannot access this account's files. Try signing in again.")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise EmulatorError("The result is too large. Choose a smaller file.")
        return raw if binary else json.loads(raw or b"{}")
    except (OSError, HTTPException, ValueError):
        raise EmulatorError("Cannot reach the local Firebase emulators. Start the local backend and try again.") from None
    finally:
        connection.close()


def external_account(subject, provider):
    """Only for the loopback emulator. Never forward an OpenAI token or email."""
    if provider not in ("google", "chatgpt"):
        raise ValueError
    alias = f"{subject[:40]}@{provider}.invalid"
    claims = {"sub": subject, "email": alias, "email_verified": True}
    body = {"requestUri": "http://127.0.0.1", "returnSecureToken": True,
            "postBody": urlencode({"providerId": "oidc." + provider, "id_token": json.dumps(claims)})}
    result = _request(AUTH, "/identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key=demo-desktop",
                      "POST", body)
    if result.get("email") != alias or not result.get("localId"):
        raise EmulatorError("Could not open this profile.")
    return Account(result)


def sign_in(op, email="", password="", saved=None):
    if op == "google":
        # Auth emulator's simulated Google provider. No real OAuth exchange.
        claims = {"sub": "desktop-test", "email": GOOGLE_TEST_EMAIL, "email_verified": True}
        body = {"requestUri": "http://127.0.0.1",
                "postBody": urlencode({"providerId": "google.com", "id_token": json.dumps(claims)})}
        endpoint = "signInWithIdp"
    else:
        if (not email or email.strip().lower() == GOOGLE_TEST_EMAIL or not password
                or email.strip().lower().endswith(("@chatgpt.invalid", "@google.invalid"))):
            raise EmulatorError("Use a separate test email and password for this account.")
        endpoint = {"register": "signUp", "login": "signInWithPassword"}[op]
        body = {"email": email, "password": password}
    response = _request(AUTH, f"/identitytoolkit.googleapis.com/v1/accounts:{endpoint}?key=demo-desktop",
                        "POST", {**body, "returnSecureToken": True})
    return Account(response, saved)


def restore(saved):
    """The account of the last launch. Its first request gets a new ID token."""
    try:
        data = json.loads(saved.read_text())
        return Account({"localId": data["owner"], "email": data["email"], "idToken": "",
                        "refreshToken": data["refresh"]}, saved, expires=0)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _encode(value):
    if type(value) is int:
        return {"integerValue": str(value)}
    if type(value) is float:
        return {"doubleValue": value}
    if type(value) is bool:
        return {"booleanValue": value}
    if isinstance(value, dict):
        return {"mapValue": {"fields": {k: _encode(v) for k, v in value.items()}}}
    return {"stringValue": value}


def _item(doc):
    return {key: int(field["integerValue"]) if "integerValue" in field else field["stringValue"]
            for key, field in doc["fields"].items()}


class Account:
    def __init__(self, auth, saved=None, expires=None):
        self.owner = auth["localId"]
        self.email = auth["email"]
        self._token = auth["idToken"]
        self._refresh = auth["refreshToken"]
        self._expires = time.monotonic() + 3000 if expires is None else expires
        self._lock = Lock()
        self._items = f"students/{quote(self.owner, safe='')}/items"
        self._saved = saved
        self._save()

    def _save(self):
        """Keep only the refresh token, in a file that only this user can read."""
        if not self._saved:
            return
        with suppress(OSError):
            self._saved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with tempfile.NamedTemporaryFile("w", dir=self._saved.parent, delete=False) as file:
                json.dump({"owner": self.owner, "email": self.email, "refresh": self._refresh}, file)
            os.replace(file.name, self._saved)

    def attach(self, path):
        self._saved = path
        self._save()

    def detach(self):
        # An earlier account may still have a telemetry retry in flight.
        with self._lock:
            self._saved = None

    def token(self):
        with self._lock:
            return self._fresh()

    def _fresh(self):
        if time.monotonic() >= self._expires:
            new = _request(AUTH, "/securetoken.googleapis.com/v1/token?key=demo-desktop",
                           "POST", {"grantType": "refresh_token", "refreshToken": self._refresh})
            rotated = new["refresh_token"] != self._refresh
            self._token, self._refresh = new["id_token"], new["refresh_token"]
            self._expires = time.monotonic() + 3000
            if rotated:
                self._save()
        return self._token

    def _call(self, port, path, method="GET", data=None, **opts):
        with self._lock:
            token = self._fresh()
        return _request(port, path, method, data, token, **opts)

    def items(self):
        return materials(self,"materials")["items"]

    def add(self, entry, raw):
        if raw is None:
            return materials(self,"classes","POST",data={"name":entry["name"]})
        return materials(self,"materials/upload","POST",raw=raw,name=entry["name"],course=entry["course"])

    def read(self, key, *, preview=False):
        return materials(self,"materials/"+key,binary=True,preview=preview)

    def edit_class(self, entry, name, files):
        path = "classes/" + entry["id"]
        if name:
            materials(self,path,"PATCH",data={"name":name})
        else:
            materials(self,path,"DELETE")

    def delete(self, entry):
        materials(self,"materials/"+entry["id"],"DELETE")

    def report(self, summary):
        path = f"{DOCUMENTS}/telemetry/{self.owner}/sessions/{summary['session_id']}"
        self._call(STORE, path, "PATCH", _encode(summary)["mapValue"])
