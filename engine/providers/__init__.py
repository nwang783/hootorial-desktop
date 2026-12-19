"""Live provider boundary. Importing or checking status does not contact OpenAI."""

import asyncio
import os
import time
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from ..study import LessonStudy

from ..material_cost import MAX_IMAGES
from . import plan
from .decisions import classify, hosted
from .plan import drop, forget, restore
from .stream import consume
from .tools import (FINAL_INSTRUCTION, INSTRUCTIONS, REVIEW_INSTRUCTIONS, MEMORY_GUIDE,
                    TOPIC_GUIDE, SEARCH_GUIDE, ARTIFACT_GUIDE, lesson_tools)
from .transport import API, ProviderError, bearer, check, client
from .usage import EFFORTS, PRICE_VERSION, TUTORS, WINDOW

__all__ = ["Provider", "ProviderError", "status", "connect", "disconnect", "forget", "restore", "use_account", "PRICE_VERSION"]


def _model() -> str:
    configured = os.getenv("HOOT_TUTOR_MODEL", TUTORS[0])
    return configured if configured in TUTORS else "unsupported"


def _effort():
    return os.getenv("HOOT_REASONING_EFFORT", EFFORTS[0])


def _decisions_key() -> str:
    return os.getenv("HOOT_DECISIONS_KEY", os.getenv("OPENAI_API_KEY", ""))


class ImageCheckAccount(Protocol):
    @property
    def signed_in(self) -> bool: ...

    def token(self) -> str: ...


_account: ImageCheckAccount | None = None


def use_account(library: ImageCheckAccount | None) -> None:
    global _account
    _account = library


def _service() -> str:
    """The Hootorial image check service. Plain HTTP only for a local test service."""
    url = os.getenv("HOOT_DECISIONS_URL", "").rstrip("/")
    return url if url.startswith(("https://", "http://127.0.0.1:")) else ""


def _hosted() -> bool:
    return bool(not _decisions_key() and _service() and _account and _account.signed_in)


def status() -> dict:
    return {
        "developer": bool(os.getenv("OPENAI_API_KEY")),
        "decisions": bool(_decisions_key()) or _hosted(), "hosted": bool(_service()),
        "plan": plan.enabled(),
        "connected": bool(plan.label()), "account": plan.label(),
        "model": _model(), "models": TUTORS, "effort": _effort(), "efforts": EFFORTS, "window": WINDOW,
    }


async def connect(owner: str = "guest") -> dict:
    await plan.sign_in(owner)
    return status()


async def disconnect() -> dict:
    await plan.revoke()
    return status()


def _validate_history(history: list[dict]) -> None:
    images = 0
    for item in history:
        kind = item.get("type", "message")
        if kind in ("function_call", "reasoning"):
            continue
        if kind == "function_call_output" and isinstance(item["output"], str):
            continue
        if kind != "message" or item.get("role") not in ("assistant", "user"):
            raise ProviderError("invalid")
        if isinstance(item["content"], str):
            continue
        for part in item["content"]:
            if part["type"] == "input_text":
                continue
            if part["type"] != "input_image" or not part["image_url"].startswith(
                ("data:image/jpeg;base64,", "data:image/webp;base64,", "data:image/png;base64,")
            ):
                raise ProviderError("invalid")
            images += 1
            if images > MAX_IMAGES:
                raise ProviderError("context", "This request exceeds the image limit.")


class Provider:
    """One session, one authorization mode. Never retry inference or change payers."""

    def __init__(self, mode: str, *, model=None, effort=None, speed="standard"):
        if mode not in ("developer", "plan"):
            raise ProviderError("invalid")
        if speed not in ("standard", "fast"):
            raise ProviderError("invalid", "Select Standard or Fast.")
        self.speed = speed
        self._fast_tier = "priority" if mode == "plan" else "fast"
        self.mode = mode
        self.study: "LessonStudy | None" = None
        self.model = _model() if model is None else model
        self.effort = _effort() if effort is None else effort
        self.window = WINDOW
        self._bound = plan.generation()
        self._ready = False
        self._blocked = None
        self._vision_blocked = None

    def _guard(self):
        if self._blocked:
            raise ProviderError(self._blocked)
        if self.mode == "plan":
            plan.verify(self._bound)

    async def _headers(self):
        self._guard()
        if self.mode == "plan":
            return bearer(await plan.access(self._bound))
        return bearer(os.getenv("OPENAI_API_KEY", ""))

    def _stop(self, error: ProviderError):
        if error.code in ("auth", "limit", "policy", "invalid", "context"):
            self._blocked = error.code
        if error.code == "auth" and self.mode == "plan" and self._bound == plan.generation():
            drop()

    async def setup(self) -> None:
        """Check the actual account catalog against the supported model specifications."""
        if self.model not in TUTORS or self.effort not in EFFORTS:
            raise ProviderError("invalid", "Choose a supported tutor model and reasoning level.")
        try:
            async with client() as http:
                response = await http.get(f"{API}/models", headers=await self._headers())
                await check(response)
                catalog = response.json()
                self._guard()
                if self.mode == "plan":
                    candidates = [m for m in catalog["models"] if m["slug"] == self.model
                                  and m.get("visibility") == "list"]
                else:
                    candidates = [m for m in catalog["data"] if m["id"] == self.model]
                if not candidates:
                    raise ProviderError("policy", f"This account does not list {self.model}. Select another model.")
                # Public API catalogs normally omit context. Respect any lower account cap.
                model = candidates[0]
                if self.mode == "plan" and self.speed == "fast" and "service_tiers" in model:
                    tiers = {t["id"] for t in model["service_tiers"] if isinstance(t, dict) and "id" in t}
                    if "priority" in tiers:
                        self._fast_tier = "priority"
                    elif "fast" in tiers:
                        self._fast_tier = "fast"
                    else:
                        raise ProviderError("policy", "Fast is unavailable for this model. Choose Standard.")
                window = model.get("context_window") or WINDOW
                if type(window) is not int or window <= 128_000:
                    raise ProviderError("policy", "This model has insufficient context for the tutor.")
                self.window = min(window, WINDOW)
                self._ready = True
        except ProviderError as error:
            self._stop(error)
            raise

    async def decide(self, previous: str | None, current: str) -> dict:
        self._guard()
        if not self._ready:
            raise ProviderError("auth")
        if self._vision_blocked:
            raise ProviderError(self._vision_blocked)
        try:
            if _hosted() and _account is not None:
                token = await asyncio.to_thread(_account.token)
                result = await hosted(_service(), token, previous, current)
            else:
                result = await classify(_decisions_key(), previous, current)
            self._guard()
            return result
        except ProviderError as error:
            if error.code in ("auth", "limit", "policy", "invalid"):
                self._vision_blocked = error.code
            raise

    async def review(self, history: list[dict], suffix: str, *, on_phrase=None, on_tool=None, mode="automatic") -> dict:
        self._guard()
        if not self._ready:
            raise ProviderError("auth")
        using_plan = self.mode == "plan"
        tools = lesson_tools(mode, self.study)
        instructions = {"automatic": REVIEW_INSTRUCTIONS, "direct": INSTRUCTIONS, "spoken": INSTRUCTIONS,
                        "answer": INSTRUCTIONS + FINAL_INSTRUCTION}[mode]
        if self.study:
            if mode != "automatic":
                instructions += MEMORY_GUIDE
            if self.study.course:
                instructions += TOPIC_GUIDE
                if mode != "automatic":
                    instructions += SEARCH_GUIDE + ARTIFACT_GUIDE
            instructions += self.study.preferences
        body = {
            "model": self.model, "reasoning": {"effort": self.effort}, "store": False, "stream": True, "tools": tools,
            "include": ["reasoning.encrypted_content"],
            "input": [{"role": "developer", "content": instructions},
                      *history, {"role": "user", "content": suffix}],
        }
        if self.speed == "fast":
            body["service_tier"] = self._fast_tier
        elif not using_plan:
            body["service_tier"] = "default"
        if not using_plan:
            body["max_output_tokens"] = 8192
        started = time.monotonic()
        try:
            async with client(timeout=45) as http, asyncio.timeout(90):
                _validate_history(history)
                async with http.stream("POST", f"{API}/responses", headers=await self._headers(),
                                       json=body) as response:
                    await check(response)
                    result = await consume(response, self.model, using_plan, on_phrase, started,
                                           requested_speed=self.speed, on_tool=on_tool)
                    self._guard()
                    return result
        except ProviderError as error:
            self._stop(error)
            raise
