"""Check the isolated runtime with a disposable guest profile and no provider keys."""

from importlib.util import find_spec
import json
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile

import certifi
import jwt.algorithms
import numpy
import pymupdf


assert Path(sys.prefix).resolve() == Path.cwd().resolve()
assert jwt.algorithms.has_crypto
ssl.create_default_context(cafile=certifi.where())
with pymupdf.open() as pdf:
    page = pdf.new_page()
    page.insert_text((40, 40), "x")
    assert page.get_pixmap().width > 0
assert numpy.array([1, 2]).sum() == 3

assert not Path("service").exists()
for name in ("encoder.py", "index.py"):
    assert not (Path("engine/study") / name).exists()
for module in ("sentence_transformers", "transformers"):
    assert find_spec(module) is None, f"Server dependency in desktop runtime: {module}"

speech = "--pipecat" in sys.argv
if speech:
    import fireredvad
    from moonshine_voice import Transcriber, string_to_model_arch
    from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.services.kokoro.tts import KokoroTTSService

with tempfile.TemporaryDirectory() as home:
    result = subprocess.run(
        [sys.executable, "-EsBu", "-m", "engine.main"],
        input=b'{"type":"hello"}\n{"type":"voice.status","id":0}\n',
        env={"PATH": "/usr/bin:/bin", "HOME": home, "PYMUPDF_SUGGEST_LAYOUT_ANALYZER": "0"},
        cwd=Path.cwd(), stdout=subprocess.PIPE, timeout=30, check=True,
    )
    hello, status = map(json.loads, result.stdout.splitlines())
    assert hello["type"] == "providers" and not hello["developer"]
    assert status["type"] == "voice.status" and status["installed"] == speech
