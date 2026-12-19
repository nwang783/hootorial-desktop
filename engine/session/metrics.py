"""Content-free session totals. Only numeric usage fields can enter a summary."""

from collections import Counter, defaultdict
import json
import math
import os
import platform
from tempfile import NamedTemporaryFile
import time
import uuid

from engine.providers.usage import PRICE_VERSION, TUTORS
from .timing import Timing

USAGE = ("input_tokens", "cached_tokens", "cache_write_tokens", "output_tokens", "estimated_usd")


def valid(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


class Metrics:
    def __init__(self, timer: Timing, mode: str, model: str):
        self.timer = timer
        self.session = {
            "session_id": str(uuid.uuid4()), "schema": 1, "app": "desktop-v1",
            "platform": platform.system(), "mode": mode, "started": int(time.time()),
            "model": model if model in TUTORS else "other", "price_version": PRICE_VERSION,
        }
        self.count = Counter()
        self.diagnostic = Counter()
        self.seconds: defaultdict[str, float] = defaultdict(float)
        self.usage = Counter()
        self.latencies = defaultdict(list)
        self.last_flush = timer.started

    def save_diagnostics(self, path):
        """One local development report, separate from the uploaded schema."""
        if not self.diagnostic:
            return
        report = {"started": self.session["started"], "counts": self.diagnostic}
        try:
            with NamedTemporaryFile(mode="w", dir=path.parent, delete_on_close=False) as file:
                json.dump(report, file)
                file.close()
                os.replace(file.name, path)
        except OSError:
            pass  # A full disk or read-only profile must never break tutoring.

    def request(self, source: str, images: int, pixels: int):
        self.usage[f"{source}_requests"] += 1
        self.usage[f"{source}_images"] += images
        if pixels:
            self.usage[f"{source}_pixels"] += pixels
        return self.timer.now()

    def finish(self, source: str, kind: str, start: float, usage: dict):
        self.latencies[kind].append((self.timer.now() - start) * 1000)
        if source == "tutor" and valid(usage.get("first_token_ms")):
            self.latencies[f"{kind}_first_token"].append(usage["first_token_ms"])
        for key in USAGE:
            if valid(usage.get(key)):
                self.usage[f"{source}_{key}"] += usage[key]

    def summary(self, context: float, reason="running"):
        clock = self.timer
        self.last_flush = clock.now()
        timing = dict(self.seconds)
        for label, samples in self.latencies.items():
            values = sorted(samples)
            timing[f"{label}_count"] = len(values)
            for q, name in ((0.5, "median"), (0.95, "p95")):
                timing[f"{label}_{name}"] = round(values[math.ceil(q * len(values)) - 1], 2)
        duration = clock.age(clock.started)
        active = min(duration, round(clock.active, 2))
        return {
            **self.session, "duration": duration, "active": active,
            "idle": round(duration - active, 2), "reason": reason,
            "complete": reason != "running", "counters": dict(self.count),
            "timing": timing, "usage": {**self.usage, "context_ratio": context},
        }
