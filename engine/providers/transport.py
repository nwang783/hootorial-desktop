"""The only HTTP destinations used by the live tutor."""

from contextlib import asynccontextmanager

import httpx

API = "https://api.openai.com/v1"
AUTH = "https://auth.openai.com"

_MESSAGES = {
    "auth": "OpenAI did not accept the credential. Check the selected account.",
    "policy": "OpenAI does not permit this request for the selected account.",
    "limit": "OpenAI reported a usage limit. Requests have stopped. Check your usage settings.",
    "context": "The model has no room for another turn. Start a new session.",
    "unavailable": "OpenAI could not finish the request.",
    "invalid": "OpenAI could not process this request. Check the model and settings.",
    "timeout": "The OpenAI request timed out.",
    "interrupted": "The OpenAI response stopped before it was complete.",
}


class ProviderError(RuntimeError):
    """Only public messages may cross the desktop bridge."""

    def __init__(self, code: str, message: str = ""):
        self.code = code
        super().__init__(message or _MESSAGES[code])


def failure(error: object, status: int = 0) -> ProviderError:
    code = error.get("code") if isinstance(error, dict) else error
    if code in ("context_length_exceeded", "max_input_tokens_exceeded"):
        return ProviderError("context")
    if code in ("subscription_sharing_usage_limit_exceeded", "insufficient_quota",
                "rate_limit_exceeded") or status == 429:
        return ProviderError("limit")
    if code in ("subscription_sharing_invalid_user", "invalid_api_key", "invalid_token",
                "invalid_grant", "invalid_refresh_token", "token_expired",
                "refresh_token_expired", "refresh_token_invalidated", "refresh_token_reused",
                "chatpass_v2_scope_not_authorized",
                "chatpass_v2_invalid_authorization_context") or status == 401:
        return ProviderError("auth")
    if status == 403 or code in ("subscription_sharing_user_not_eligible",
                                 "subscription_sharing_route_not_supported"):
        return ProviderError("policy")
    if status == 400 and "service_tier" in str(error).lower():
        return ProviderError("invalid", "This speed is unavailable. Start a session with Standard.")
    if 400 <= status < 500 or code == "subscription_sharing_unsupported_capability":
        return ProviderError("invalid")
    if status >= 500:
        return ProviderError("unavailable", f"OpenAI returned a server error ({status}).")
    if code in ("server_error", "internal_error", "internal_server_error"):
        return ProviderError("unavailable", "OpenAI reported a server error during the reply.")
    return ProviderError("unavailable")


async def check(response: httpx.Response) -> None:
    if response.is_success:
        return
    await response.aread()
    try:
        data = response.json()
    except ValueError:
        data = None
    error = data.get("error") or data.get("detail") if isinstance(data, dict) else None
    raise failure(error, response.status_code)


async def enforce_size(request: httpx.Request):
    # Check the encoded JSON, including base64 images and string escaping, before transport.
    if int(request.headers.get("content-length", "0")) > 512_000_000:
        raise ProviderError("context", "The request exceeds 512 MB. Start a new session.")


@asynccontextmanager
async def client(timeout: float = 10):
    # Use fixed HTTPS origins. Do not forward bearer credentials to proxies or redirects.
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=timeout,
                                     event_hooks={"request": [enforce_size]}) as connection:
            yield connection
    except (httpx.TimeoutException, TimeoutError):
        raise ProviderError("timeout") from None
    except httpx.ConnectError:
        raise ProviderError("unavailable", "Could not connect to the service.") from None
    except (httpx.ReadError, httpx.RemoteProtocolError):
        raise ProviderError("interrupted", "The connection closed before the reply finished.") from None
    except httpx.HTTPError:
        raise ProviderError("unavailable", "The request did not reach the service or its reply was lost.") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ProviderError("invalid") from None


def bearer(token: str) -> dict:
    if not token:
        raise ProviderError("auth")
    return {"Authorization": f"Bearer {token}"}
