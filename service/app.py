"""Hootorial-funded image checks for signed-in students.

The desktop app sends two images and a Firebase ID token. This service owns the OpenAI
key and the questions, so the key cannot answer anything else. It keeps no image and
writes no content to a log. It never receives a ChatGPT token.

    OPENAI_API_KEY=... FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9112 \
      python -m uvicorn service.app:app --host 127.0.0.1 --port 8787 --no-access-log
"""

import asyncio
from datetime import datetime, timezone
import os
import sqlite3
from threading import Lock

from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import httpx
from pydantic import BaseModel, Field

from engine.providers.decisions import parse, request
from engine.providers.transport import API, ProviderError
from engine.providers.usage import DECISIONS, usage

PROJECT = os.getenv("HOOT_FIREBASE_PROJECT", "demo-hootorial-desktop")
USER_CAP = float(os.getenv("HOOT_DECISIONS_USER_USD", "0.50"))  # per student, per UTC day
TOTAL_CAP = float(os.getenv("HOOT_DECISIONS_TOTAL_USD", "10"))  # all students, per UTC day
IMAGE = 3_000_000  # characters of one data URL: about 2.2 MB of JPEG
UNPRICED = 0.001  # charged against the caps if OpenAI omits a usage counter


class Check(BaseModel):
    previous: str | None = Field(default=None, max_length=IMAGE)
    current: str = Field(max_length=IMAGE)


class Meter:
    """Single-host development ledger. Reserve before awaiting upstream I/O."""

    def __init__(self, path=":memory:"):
        self.lock = Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS spend(day TEXT, uid TEXT, usd REAL, PRIMARY KEY(day, uid))")

    def reserve(self, uid: str) -> str:
        day = datetime.now(timezone.utc).date().isoformat()
        with self.lock, self.db:
            self.db.execute("DELETE FROM spend WHERE day < ?", (day,))
            user, total = self.db.execute(
                "SELECT COALESCE(SUM(usd) FILTER (WHERE uid=?), 0), COALESCE(SUM(usd), 0)"
                " FROM spend WHERE day=?", (uid, day)).fetchone()
            if user + UNPRICED > USER_CAP or total + UNPRICED > TOTAL_CAP:
                raise HTTPException(429, {"error": {"code": "rate_limit_exceeded"}})
            self.db.execute("INSERT INTO spend VALUES (?, ?, ?) ON CONFLICT(day, uid)"
                            " DO UPDATE SET usd=usd+excluded.usd", (day, uid, UNPRICED))
        return day

    def settle(self, uid: str, day: str, amount: float) -> None:
        with self.lock, self.db:
            self.db.execute("UPDATE spend SET usd=usd+? WHERE uid=? AND day=?",
                            (amount - UNPRICED, uid, day))


def firebase_verifier():
    import firebase_admin
    from firebase_admin import auth

    admin = firebase_admin.initialize_app(options={"projectId": PROJECT}, name="hoot-decisions")

    def verify(token: str) -> str:
        return auth.verify_id_token(token, app=admin)["uid"]

    return verify


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
meter = Meter(os.getenv("HOOT_SPEND_DB", ":memory:"))
verify = None
transport = None  # tests replace the route to OpenAI


@app.exception_handler(RequestValidationError)
async def invalid_image(_request, _exc):
    # FastAPI validation details can otherwise echo entire images.
    return JSONResponse({"error": {"code": "invalid_image"}}, status_code=400)


@app.post("/v1/decisions")
async def decisions(check: Check, authorization: str = Header(default="")):
    scheme, _, token = authorization.partition(" ")
    try:
        if scheme.lower() != "bearer" or not token:
            raise ValueError
        global verify
        verify = verify or firebase_verifier()
        uid = await asyncio.to_thread(verify, token)
    except Exception:
        raise HTTPException(401, {"error": {"code": "invalid_token"}}) from None
    try:
        body = request(check.previous, check.current)
    except ProviderError:
        raise HTTPException(400, {"error": {"code": "invalid_image"}}) from None
    key = os.getenv("OPENAI_API_KEY", "")
    if transport is None and (not key or os.getenv("HOOT_LOCAL_DEV") == "1"):
        raise HTTPException(503, {"error": {"code": "unavailable"}})
    day = await asyncio.to_thread(meter.reserve, uid)
    # A timeout or cancellation can still incur cost. Leave the reservation in place.
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=6, transport=transport) as http:
            upstream = await http.post(f"{API}/decisions", json=body,
                                       headers={"Authorization": f"Bearer {key}"})
        data = upstream.json() if upstream.is_success else None
        if not isinstance(data, dict) or not data:
            raise ValueError
        counts = usage(data.get("usage"), DECISIONS)
        await asyncio.to_thread(meter.settle, uid, day, counts.get("estimated_usd", UNPRICED))
        parse(data)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, ProviderError):
        data = None
    if data is None:
        # Never pass an OpenAI error through: it can describe this account.
        raise HTTPException(503, {"error": {"code": "unavailable"}})
    return {"answers": data["answers"], "usage": data.get("usage")}
