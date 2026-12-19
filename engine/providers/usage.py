"""Standard API rates per million tokens. Plan usage has no API cost estimate."""

PRICE_VERSION = "openai-standard-2026-12-12"
DECISIONS = "gpt-6-luna"
TUTORS = ("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-sol")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
WINDOW = 1_050_000


def usage(data: dict | None, model: str, *, plan: bool = False, fast: bool = False) -> dict:
    if not isinstance(data, dict):
        return {}
    details = data.get("input_tokens_details") or {}
    counts = {
        "input_tokens": data.get("input_tokens"),
        "cached_tokens": details.get("cached_tokens"),
        "cache_write_tokens": details.get("cache_write_tokens"),
        "output_tokens": data.get("output_tokens"),
    }
    result: dict[str, int | float] = {k: n for k, n in counts.items() if type(n) is int and n >= 0}
    if plan or model not in (DECISIONS, *TUTORS):
        return result
    # No estimate if OpenAI omitted a counter that affects billing.
    try:
        total = result["input_tokens"]
        reads = result["cached_tokens"]
        writes = result["cache_write_tokens"]
        output = 0 if model == DECISIONS else result["output_tokens"]
    except KeyError:
        return result
    plain = total - reads - writes
    if plain < 0:
        return result
    long = total > 272_000
    if model == DECISIONS:
        input_rate, cached_rate, output_rate = 0.10, 0.01, 0
    elif model == "gpt-6.3-astra":
        input_rate, cached_rate, output_rate = 8.00, 0.40, 40.00
    else:
        input_rate, cached_rate, output_rate = 2.00, 0.10, 10.00
    # Both routes use default 30 minute writes.
    inputs = (plain + 1.25 * writes) * input_rate + reads * cached_rate
    total_cost = inputs * (2 if long else 1) + output * output_rate * (1.5 if long else 1)
    result["estimated_usd"] = total_cost * (2 if fast and model in TUTORS else 1) / 1e6
    return result
