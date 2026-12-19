"""Read Responses SSE. No tool can run until a terminal success event."""

import json
import re
import time

from .tools import NAMES
from .transport import ProviderError, failure
from .usage import usage


async def events(response):
    parts = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            parts.append(line[5:].lstrip(" "))
        elif not line and parts:
            payload = "\n".join(parts)
            parts.clear()
            if payload == "[DONE]":
                break
            yield json.loads(payload)
    raise ProviderError("interrupted")


class Phrases:
    """Emit whole speech phrases only. Tool arguments and reasoning are separate events."""

    def __init__(self, send):
        self.send = send
        self.pending = ""
        self.held = None
        self.formatted = False

    def add(self, text: str, *, final: bool = False):
        if not self.send:
            return
        self.pending += text
        # A formatting marker can straddle deltas. Keep the untouched remainder
        # for the desktop Markdown parser instead of abandoning the voice stream.
        if self.formatted or re.search(r"[`$<>\\{}*_#~\[\]]|https?://|(?m:^[ \t]*(?:[-+] |[0-9]+[.)]))", self.pending):
            self.formatted = True
            if final:
                self.held = [*(self.held or []), self.pending]
                self.pending = ""
            return
        parts = re.split(r"(?<=[.!?])\s+", self.pending)
        self.pending = "" if final else parts.pop()
        for part in parts:
            if part.strip():
                (self.held.append if self.held is not None else self.send)(part.strip())


def decode_items(items: list) -> tuple:
    calls, reasoning, text = {}, [], []
    for item in items:
        if item["type"] == "function_call":
            if (item.get("namespace") not in ("hoot", None) or item["name"] not in NAMES
                    or item.get("status", "completed") != "completed"):
                raise ProviderError("invalid")
            args = json.loads(item["arguments"])
            call_id = item["call_id"]
            if not isinstance(args, dict) or not isinstance(call_id, str) or not call_id:
                raise ProviderError("invalid")
            call = {"id": call_id, "name": item["name"], "args": args}
            if calls.setdefault(call_id, call) != call:
                raise ProviderError("invalid")
        elif item["type"] == "reasoning" and item.get("encrypted_content"):
            reasoning.append({"type": "reasoning", "id": item["id"], "summary": [],
                              "encrypted_content": item["encrypted_content"]})
        elif item["type"] == "message":
            for part in item["content"]:
                if part["type"] == "output_text":
                    text.append(part["text"])
                elif part["type"] == "refusal":
                    text.append(part["refusal"])
    return list(calls.values()), reasoning, " ".join(text)


async def consume(response, model: str, plan: bool, on_phrase, started: float, *, requested_speed="standard", on_tool=None) -> dict:
    phrases = Phrases(on_phrase)
    done, deltas = [], []
    first_ms = None
    announced = set()
    async for event in events(response):
        kind = event["type"]
        if kind in ("response.failed", "error"):
            raise failure(event.get("response", event).get("error", event))
        if kind == "response.incomplete":
            raise ProviderError("interrupted")
        if kind == "response.output_text.delta":
            if first_ms is None:
                first_ms = round((time.monotonic() - started) * 1000, 1)
            deltas.append(event["delta"])
            phrases.add(event["delta"])
        if kind in ("response.output_item.added", "response.output_item.done"):
            if event["item"]["type"] == "function_call":
                # A visual may have to appear before the student hears about it.
                phrases.held = phrases.held or []
                item = event["item"]
                # Show a known action as soon as its name arrives. Never forward arguments.
                if (on_tool and item.get("namespace") in (None, "hoot") and item.get("name") in NAMES
                        and item.get("call_id") not in announced):
                    announced.add(item.get("call_id"))
                    on_tool(item["name"])
            if kind.endswith(".done"):
                done.append(event["item"])
        if kind == "response.completed":
            completed = event["response"]
            if completed.get("status", "completed") != "completed":
                raise ProviderError("interrupted")
            calls, reasoning, text = decode_items(completed.get("output") or done)
            # The service may process a Fast request at the standard tier.
            tier = completed.get("service_tier")
            speed = ("fast" if tier in ("fast", "priority") else
                     "standard" if tier in ("standard", "default") else None)
            stats = usage(completed.get("usage"), model, plan=plan, fast=(speed or requested_speed) == "fast")
            if first_ms is not None:
                stats["first_token_ms"] = first_ms
            phrases.add("" if deltas or calls else text, final=True)
            return {"calls": calls, "text": (text or "".join(deltas)).strip(),
                    "reasoning": reasoning, "usage": stats, "speed": speed,
                    "unspoken": " ".join(phrases.held or []) if phrases.send else ""}
    raise ProviderError("interrupted")
