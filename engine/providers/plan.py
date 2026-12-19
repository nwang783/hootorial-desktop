"""One explicitly selected account per process. Only the refresh token is saved,
in a file that only the local user can read."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
from urllib.parse import urlsplit
import uuid

from . import oauth
from .transport import API, AUTH, ProviderError, check, client

_active: dict = {}
_generation = 0
_refresh = asyncio.Lock()
_sign_in = asyncio.Lock()


def enabled() -> bool:
    return os.getenv("HOOT_ENABLE_PLAN") == "1"


def label() -> str:
    return _active.get("label", "")


def generation() -> int:
    return _generation


def forget() -> None:
    global _generation
    _generation += 1
    _active.clear()


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _file() -> Path:
    base = Path.home() / ("Library/Application Support" if sys.platform == "darwin" else ".config")
    return base / "Hootorial" / "registration.json"


def _save(path: Path, data: dict):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp)
    os.replace(tmp.name, path)


def _load(path: Path) -> dict:
    if not path.exists():
        data = {"host": f"urn:uuid:{uuid.uuid4()}", "accounts": {}}
        _save(path, data)
        return data
    data = json.loads(path.read_text())
    if not data["host"].startswith("urn:uuid:") or uuid.UUID(data["host"]).version != 4:
        raise ValueError()
    return data


def _vault() -> Path:
    return _file().with_name("credentials.json")


def _saved() -> dict:
    try:
        return json.loads(_vault().read_text())
    except (OSError, ValueError):
        return {}


def _remember() -> None:
    """Keep the rotated refresh token for the next launch. Access tokens stay in memory."""
    data = _saved()
    data[_active["owner"]] = {"client_id": _active["client_id"], "refresh": _active["refresh"],
                              "label": _active["label"], "scopes": sorted(_active["scopes"])}
    _save(_vault(), data)


def _forget_saved(key):
    data = _saved()
    if data.pop(key, None):
        _save(_vault(), data)


def drop() -> None:
    """End this sign-in here and on disk. The registration stays."""
    _forget_saved(_active.get("owner"))
    forget()


def restore(owner: str) -> None:
    """Offer the saved sign-in of this profile. The first request refreshes it."""
    item = _saved().get(_digest(owner)) if enabled() and not _active else None
    try:
        if item:
            _active.update(access="", expires=0, owner=_digest(owner), client_id=item["client_id"],
                           refresh=item["refresh"], label=item["label"], scopes=set(item["scopes"]))
    except (KeyError, TypeError):
        _active.clear()


def _credentials(data: dict, prior: dict) -> dict:
    scopes = set(data["scope"].split()) if "scope" in data else prior.get("scopes", set())
    if not {"chatgpt.tokens.use.direct", "resource.invoke"} <= scopes:
        raise ProviderError("auth", "ChatGPT plan permission is off. Check ChatGPT Settings.")
    refresh = data.get("refresh_token", prior.get("refresh"))
    if (not data.get("access_token") or not refresh or data.get("token_type", "").lower() != "bearer"
            or type(data.get("expires_in")) is not int or data["expires_in"] <= 0):
        raise ProviderError("auth")
    return {"access": data["access_token"], "refresh": refresh, "scopes": scopes,
            "expires": time.monotonic() + data["expires_in"]}


async def sign_in(owner: str | None, *, new_account=False):
    """Connect an existing class account or open an emulator profile after identity validation."""
    if not enabled() or owner == "" or _sign_in.locked():
        raise ProviderError("policy", "ChatGPT plan sign-in is unavailable.")
    async with _sign_in:
        original = generation()
        try:
            path = _file()
            saved = _load(path)
            primary = owner is None
            key = saved.get("primary") if primary else _digest(owner)
            account = {} if new_account else saved["accounts"].get(key, {})
            registered = account.get("client_id")
            verifier, nonce = secrets.token_urlsafe(64), secrets.token_urlsafe(32)
            uri, params = await oauth.browser(saved["host"], registered, verifier, nonce)
            if original != generation():
                raise ProviderError("interrupted")
            form = oauth.exchange_form(uri, params, registered, verifier)
            issued = form["client_id"]
            async with client() as http:
                data = await oauth.exchange(http, **form)
                identity = await oauth.identity(http, data["id_token"], issued, nonce)
            subject = _digest(identity["sub"])
            if registered and account["subject"] != subject:
                raise ProviderError("auth", "Use the ChatGPT account linked to this profile.")
            if original != generation():
                raise ProviderError("interrupted")
            profile = None
            if primary:
                from ..materials.firebase import external_account
                profile = await asyncio.to_thread(external_account, _digest(subject + ":" + issued), "chatgpt")
                if original != generation():
                    raise ProviderError("interrupted")
                key = _digest(profile.owner)
                saved["primary"] = key
            saved["accounts"][key] = {"client_id": issued, "subject": subject}
            _save(path, saved)
            if primary and not {"chatgpt.tokens.use.direct", "resource.invoke"} <= set(data.get("scope", "").split()):
                # A verified identity can open the desk without granting inference.
                _forget_saved(key)
                return profile
            credentials = _credentials(data, {})
            forget()
            _active.update(credentials, client_id=issued, owner=key,
                           label=identity.get("email") or f"ChatGPT {subject[:6]}")
            _remember()
            return profile
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            raise ProviderError("auth", "Could not read or save the local registration.") from None


def verify(bound: int) -> None:
    if not enabled() or bound != generation() or not _active:
        raise ProviderError("auth", "Connect your ChatGPT account again.")


async def access(bound: int) -> str:
    async with _refresh:
        verify(bound)
        if _active["expires"] < time.monotonic() + 60:
            try:
                async with client() as http:
                    data = await oauth.exchange(
                        http, grant_type="refresh_token", client_id=_active["client_id"],
                        refresh_token=_active["refresh"], resource=API)
                    verify(bound)
                    _active.update(_credentials(data, _active))
                    _remember()
            except ProviderError as exc:
                if exc.code == "auth" and bound == generation():
                    drop()
                raise
            except OSError:
                raise ProviderError("auth", "Could not save the local sign-in.") from None
        return _active["access"]


async def revoke() -> None:
    async with _refresh:
        session = _active.copy()
        drop()
    if not session:
        return
    # Only send the refresh token to the documented OpenAI issuer.
    for attempt in range(2):
        try:
            async with client(timeout=5) as http:
                config = await http.get(f"{AUTH}/.well-known/openid-configuration")
                await check(config)
                endpoint = config.json()["revocation_endpoint"]
                uri = urlsplit(endpoint)
                if uri.scheme != "https" or uri.netloc != "auth.openai.com":
                    raise ProviderError("invalid")
                result = await http.post(endpoint, data={
                    "token": session["refresh"], "token_type_hint": "refresh_token",
                    "client_id": session["client_id"]})
                await check(result)
                if result.status_code == 200:
                    return
        except ProviderError as error:
            if error.code not in ("timeout", "unavailable"):
                break
            if not attempt:
                await asyncio.sleep(0.5)
    raise ProviderError("auth", "Disconnected locally. Confirm disconnection in ChatGPT Settings.")
