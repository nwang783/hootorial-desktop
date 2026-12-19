"""Sign in with ChatGPT via an ephemeral IPv4 loopback callback."""

import asyncio
import base64
import hashlib
import os
import secrets
import webbrowser
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt

from .transport import API, AUTH, ProviderError, check

_DYNAMIC = "dynamic_agent_client"
_PATH = "/auth/callback"
SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"


def authorization(redirect: str, host_id: str, registered: str | None, verifier: str,
                  state: str, nonce: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    params = {
        "client_id": registered or _DYNAMIC, "ext_agent_host_id": host_id,
        "response_type": "code", "redirect_uri": redirect, "scope": SCOPES,
        "resource": API, "state": state, "nonce": nonce, "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
    }
    if not registered:
        params["agent_name_hint"] = "Hootorial"
    return f"{AUTH}/api/accounts/authorize?{urlencode(params)}"


def callback(request: bytes, host: str, state: str, path_name: str = _PATH) -> dict | None:
    """Ignore unrelated local requests. Do not consume the valid callback slot."""
    lines = request.decode("ascii").split("\r\n")
    method, path, _ = lines[0].split()
    hosts = [s.partition(":")[2].strip() for s in lines if s.lower().startswith("host:")]
    target = urlsplit(path)
    if method != "GET" or hosts != [host] or target.path != path_name or target.netloc:
        return None
    params = parse_qs(target.query, max_num_fields=16)
    if any(len(values) != 1 for values in params.values()):
        return None
    if not secrets.compare_digest(params.get("state", [""])[0], state):
        return None
    return {key: values[0] for key, values in params.items()}


async def browser(host_id: str, registered: str | None, verifier: str, nonce: str):
    return await browser_flow(lambda redirect, state: authorization(
        redirect, host_id, registered, verifier, state, nonce))


async def browser_flow(build_url, path=_PATH):
    state = secrets.token_urlsafe(32)
    result = asyncio.get_running_loop().create_future()

    async def receive(reader, writer):
        try:
            raw = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
            params = callback(raw, host, state, path)
            if not params or result.done():
                return
            result.set_result(params)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\n"
                         b"Cache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n"
                         b"Connection: close\r\n\r\nReturn to Hootorial to check sign-in.")
            await writer.drain()
        except (OSError, ValueError, TypeError, asyncio.IncompleteReadError,
                asyncio.LimitOverrunError):
            pass
        finally:
            writer.close()

    try:
        async with await asyncio.start_server(receive, "127.0.0.1", 0, limit=16384) as listener:
            host = f"127.0.0.1:{listener.sockets[0].getsockname()[1]}"
            redirect = f"http://{host}{path}"
            url = build_url(redirect, state)
            if not await asyncio.to_thread(webbrowser.open, url):
                raise ProviderError("auth", "Could not open the browser for sign-in.")
            params = await asyncio.wait_for(result, 180)
            return redirect, params
    except TimeoutError:
        raise ProviderError("timeout", "Sign-in timed out. Start sign-in again.") from None
    except (OSError, webbrowser.Error):
        raise ProviderError("auth", "Could not start local sign-in.") from None


def exchange_form(redirect: str, params: dict, registered: str | None, verifier: str) -> dict:
    issued = params.get("client_id", registered)
    if ("error" in params or not params.get("code") or not issued or issued == _DYNAMIC
            or (registered and issued != registered)):
        raise ProviderError("auth", "ChatGPT sign-in was declined or incomplete.")
    return {
        "grant_type": "authorization_code", "client_id": issued, "code": params["code"],
        "code_verifier": verifier, "redirect_uri": redirect, "resource": API,
    }


async def exchange(http, **form) -> dict:
    res = await http.post(f"{AUTH}/api/accounts/oauth/token", data=form)
    await check(res)
    return res.json()


async def identity(http, token: str, issued: str, nonce: str, *, google=False) -> dict:
    keys = "https://www.googleapis.com/oauth2/v3/certs" if google else f"{AUTH}/.well-known/jwks.json"
    issuer = ("https://accounts.google.com", "accounts.google.com") if google else AUTH
    response = await http.get(keys)
    await check(response)
    try:
        header = jwt.get_unverified_header(token)
        kid = header["kid"]
        if not kid or header["alg"] != "RS256":
            raise ProviderError("auth")
        key, = [k for k in response.json()["keys"]
                if k.get("kid") == kid and k.get("use", "sig") == "sig"
                and k.get("alg", "RS256") == "RS256" and k.get("kty") == "RSA"]
        claims = jwt.decode(token, jwt.PyJWK.from_dict(key).key, algorithms=["RS256"],
                            audience=issued, issuer=issuer,
                            options={"require": ["exp", "iat", "nonce", "sub", "aud", "iss"]})
        if not claims["sub"] or not secrets.compare_digest(claims["nonce"], nonce):
            raise ProviderError("auth")
        return claims
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise ProviderError("auth") from None


def google_enabled():
    return bool(os.getenv("HOOT_GOOGLE_CLIENT_ID", "").endswith(".apps.googleusercontent.com")
                and os.getenv("HOOT_GOOGLE_CLIENT_SECRET"))


async def google_identity():
    """Use the desktop OAuth client for identity only. Keep no Google credentials."""
    from .transport import client

    if not google_enabled():
        raise ProviderError("policy", "Google sign-in is unavailable.")
    issued = os.environ["HOOT_GOOGLE_CLIENT_ID"]
    verifier, nonce = secrets.token_urlsafe(64), secrets.token_urlsafe(32)

    def url(redirect, state):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": issued, "response_type": "code", "redirect_uri": redirect,
            "scope": "openid email", "state": state, "nonce": nonce,
            "code_challenge_method": "S256", "code_challenge": challenge, "prompt": "select_account",
        })

    redirect, params = await browser_flow(url, "/")
    if "error" in params or not params.get("code"):
        raise ProviderError("auth", "Google sign-in was cancelled.")
    try:
        async with client() as http:
            result = await http.post("https://oauth2.googleapis.com/token", data={
                "client_id": issued, "client_secret": os.environ["HOOT_GOOGLE_CLIENT_SECRET"],
                "code": params["code"], "code_verifier": verifier, "redirect_uri": redirect,
                "grant_type": "authorization_code",
            })
            await check(result)
            claims = await identity(http, result.json()["id_token"], issued, nonce, google=True)
            return hashlib.sha256(claims["sub"].encode()).hexdigest()
    except ProviderError:
        raise ProviderError("auth", "Could not verify Google sign-in.") from None
