#!/usr/bin/env python3
"""Opt-in check of the local speech path through the real engine process.

Kokoro speaks each sentence. The same audio returns as microphone input at
real-time pace. FireRed or Silero, Smart Turn and Moonshine must give it back
as text. The first run downloads the models. It uses no microphone, speaker
or provider key.

    .venv/bin/python scripts/voice-loopback.py [runtime] [--detector silero] [--size small] [--noise]
"""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import queue
import subprocess
import sys
import tempfile
import threading
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SENTENCES = [
    "What is the slope of the line through the two points?",
    "I think the answer is negative three.",
    "No.",
]


DIGITS = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))


def words(text):
    return [DIGITS.get(word, word) for word in re.findall(r"[a-z0-9]+", text.lower())]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path, nargs="?")
    parser.add_argument("--detector", default="firered", choices=("firered", "silero"))
    parser.add_argument("--size", default="medium", choices=("small", "medium"))
    parser.add_argument("--noise", action="store_true", help="Mix room hum, hiss and short taps into the input")
    args = parser.parse_args()

    if args.runtime:
        args.runtime = args.runtime.resolve()
        command = [args.runtime / "bin/python3.12", "-EsBu", "-m", "engine.main"]
        cwd = args.runtime
    else:
        command, cwd = [sys.executable, "-sBu", "-m", "engine.main"], ROOT
    # Keep the real model cache. Use an empty profile for everything else.
    profile = tempfile.TemporaryDirectory()
    cache = Path(profile.name) / ".cache"
    cache.mkdir()
    (Path.home() / ".cache/hootorial").mkdir(parents=True, exist_ok=True)
    (cache / "hootorial").symlink_to(Path.home() / ".cache/hootorial")
    env = {"PATH": "/usr/bin:/bin", "HOME": profile.name, "PYMUPDF_SUGGEST_LAYOUT_ANALYZER": "0"}
    engine = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, bufsize=1)

    def send(**event):
        engine.stdin.write(json.dumps(event) + "\n")

    # Stamp each event on arrival. The main thread is busy with the microphone clock.
    events = queue.Queue()

    def read():
        for line in engine.stdout:
            events.put((time.monotonic(), json.loads(line)))
        events.put((0, None))

    threading.Thread(target=read, daemon=True).start()

    def wait(*kinds, limit=60.0):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            try:
                at, event = events.get(timeout=max(0, end - time.monotonic()))
            except queue.Empty:
                break
            if event is None:
                raise SystemExit("The engine stopped.")
            event["at"] = at
            kind = event.get("type", "")
            if kind == "voice.progress":
                print(f"\rdownload {event['progress']:.0%}", end="", file=sys.stderr)
            elif kind in ("voice.failed", "voice.inputError", "voice.outputError"):
                raise SystemExit(f"{kind}: {event.get('text')}")
            elif kind in kinds:
                return event
        raise SystemExit(f"No {kinds} within {limit} s.")

    failures = 0
    try:
        send(type="hello")
        send(type="voice.prepare", id=1, size=args.size, detector=args.detector, voice="af_heart")
        print("\n" + wait("voice.ready", limit=1800)["text"])
        for number, sentence in enumerate(SENTENCES, 2):
            started = time.monotonic()
            send(type="voice.speak", id=number, text=sentence)
            chunks, rate, first = [], 0, None
            while True:
                event = wait("voice.audio", "voice.synthesized")
                if event["type"] == "voice.synthesized":
                    break
                first = first or event["at"] - started
                rate = event["rate"]
                chunks.append(np.frombuffer(base64.b64decode(event["audio"]), "<i2"))
            speech = np.concatenate(chunks).astype(np.float32)
            size = int(len(speech) * 16000 / rate)
            speech = np.interp(np.arange(size) * rate / 16000, np.arange(len(speech)), speech)
            samples = np.concatenate([np.zeros(16000), speech, np.zeros(5 * 16000)])
            if args.noise:
                rng = np.random.default_rng(382)
                samples *= 2600 / np.std(speech)
                samples += 400 * (rng.standard_normal(len(samples)) +
                                  np.sin(2 * np.pi * 120 * np.arange(len(samples)) / 16000))
                for i in range(3200, 16000, 5400):
                    samples[i:i+250] += rng.standard_normal(250) * 3000 * np.exp(-np.arange(250) / 75)
            pcm = samples.clip(-32768, 32767).astype("<i2").tobytes()

            send(type="voice.listen", id=100 + number)
            wait("voice.listening")
            start = time.monotonic()
            for offset in range(0, len(pcm), 3200):  # 100 ms
                send(type="voice.pcm", id=100 + number,
                     audio=base64.b64encode(pcm[offset:offset + 3200]).decode())
                time.sleep(max(0, start + offset / 32000 - time.monotonic()))
            previews = []
            while True:
                result = wait("voice.partial", "voice.transcript", limit=20)
                if result["type"] == "voice.transcript":
                    break
                if result["text"]:
                    previews.append(result)
            heard = result["text"]
            quiet = np.flatnonzero(np.abs(speech) > 300)[-1] / 16000
            send(type="voice.mute", id=100 + number)
            ok = words(heard) == words(sentence)
            early = [p for p in previews if p['at'] < start + 1 + quiet]
            # A long sentence should start appearing while speech is still playing.
            ok = ok and bool(previews) and (quiet < 1.8 or bool(early))
            failures += not ok
            print(f"{'ok  ' if ok else 'FAIL'} said {sentence!r} heard {heard!r} "
                  f"{len(early)} live updates, first audio {first:.2f} s, transcript {result['at'] - start - 1 - quiet:.2f} s after speech")
    finally:
        engine.stdin.close()
        engine.wait(10)
        profile.cleanup()
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
