"""Private, line-delimited transport over pipes inherited from the desktop shell."""

import asyncio
import json
import os
import sys
import threading


MAX_LINE = 32 * 1024 * 1024


async def run(output):
    from .application import Application

    lock = threading.Lock()

    def emit(event):
        # Serialize each event atomically, even when a speech callback uses a worker.
        data = json.dumps(event, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        with lock:
            output.write(data.encode("utf-8") + b"\n")
            output.flush()

    service = Application(emit)
    try:
        while True:
            line = await asyncio.to_thread(sys.stdin.buffer.readline, MAX_LINE + 1)
            if not line or len(line) > MAX_LINE:
                break
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                    raise ValueError
                await service.receive(event)
            except (ValueError, TypeError, KeyError, RecursionError):
                emit({"type": "error", "message": "That action was incomplete. Please try again."})
            except Exception:
                emit({"type": "error", "message": "That action failed. You can still restart the session."})
    finally:
        await service.shutdown()


if __name__ == "__main__":
    # ML libraries sometimes print to stdout. Give only the transport its own descriptor.
    with os.fdopen(os.dup(1), "wb") as transport:
        os.dup2(2, 1)
        asyncio.run(run(transport))
