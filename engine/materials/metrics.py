"""Reject extra fields and non-numeric measurements before either storage path."""

import math
import re

from engine.providers.usage import TUTORS

COUNTERS = set("""
    candidates excluded decisions_calls uncertain checkpoints detected reviewed duplicates
    page_changes revisits direct automatic silent feedback suppressed corrections offers
    annotations pages revisions file_changes interruptions synthesized_chars failures cancellations
""".split())
TIMING = {"student_speaking", "tutor_speaking"} | {
    f"{source}_{stat}"
    for source in ("decisions", "direct", "automatic", "direct_first_token", "automatic_first_token", "response_audio")
    for stat in ("count", "median", "p95")
}
USAGE = {"context_ratio"} | {
    f"{source}_{metric}"
    for source in ("decisions", "tutor")
    for metric in ("input_tokens", "cached_tokens", "cache_write_tokens", "output_tokens",
                   "requests", "images", "pixels", "estimated_usd")
}
GROUPS = {"counters": COUNTERS, "timing": TIMING, "usage": USAGE}
FIELDS = set("""session_id schema app platform mode started model price_version duration active idle
    reason complete""".split())
ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
VERSION = re.compile(r"[a-z0-9-]{1,64}")


def number(n):
    return type(n) in (int, float) and 0 <= n <= 2**53 and math.isfinite(n)


def valid(summary: dict) -> bool:
    if summary.keys() != FIELDS | GROUPS.keys():
        return False
    for key, allowed in GROUPS.items():
        group = summary[key]
        if not isinstance(group, dict) or not group.keys() <= allowed or not all(map(number, group.values())):
            return False
    return bool(
        isinstance(summary["session_id"], str) and ID.fullmatch(summary["session_id"])
        and summary["schema"] == 1 and summary["app"] == "desktop-v1"
        and summary["mode"] in ("developer", "local", "plan", "demo")
        and summary["model"] in (*TUTORS, "other")
        and isinstance(summary["price_version"], str) and VERSION.fullmatch(summary["price_version"])
        and summary["platform"] in ("Darwin", "Windows", "Linux")
        and summary["reason"] in ("running", "end", "timeout")
        and summary["complete"] is (summary["reason"] != "running")
        and type(summary["started"]) is int
        and all(number(summary[key]) for key in ("started", "duration", "idle", "active"))
    )
