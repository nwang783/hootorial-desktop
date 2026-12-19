"""Fixture upstream for the isolated development service. No provider credentials."""

import json
import os

import httpx

from engine.materials.firebase import AUTH
from engine.settings import LOCAL_DEV
from . import app as service

if not LOCAL_DEV or os.getenv("FIREBASE_AUTH_EMULATOR_HOST") != f"127.0.0.1:{AUTH}":
    raise RuntimeError("Use scripts/dev.sh.")


def fixture(request):
    parts = json.loads(request.content)["input"][0]["content"]
    images = [part["image_url"] for part in parts if part["type"] == "input_image"]
    changed = len(images) == 1 or images[0] != images[1]
    labels = dict(visibility="clear", activity="paused", problem="same",
                  progress="completed_step" if changed else "no_meaningful_change")
    answers: list[dict[str, str | float]] = [{"name": name, "type": "choice", "choice": value} for name, value in labels.items()]
    answers.extend({"name": name, "type": "predicate", "probability": float(changed)}
                   for name in ("meaningful", "checkpoint"))
    return httpx.Response(200, json={"answers": answers})


service.transport = httpx.MockTransport(fixture)
app = service.app


@app.get("/health")
def health():
    return {"mode": "demo"}
