"""Assemble one utterance from segments while the detector keeps running."""
import asyncio
import re
from collections import deque
from statistics import median

import numpy as np

RATE = 32000  # bytes per second, 16 kHz mono signed PCM
PREROLL = int(.30 * RATE)
PREVIEW_INTERVAL = int(.28 * RATE)
COMPLETE = 1.1  # Minimum silence even when Smart Turn is confident.
SHORT = 1.45      # Short answers such as "no" rarely get a confident endpoint.
WAIT = 4.0       # Leave space to think through a longer or unfinished answer.
TAIL = bytes(int(.6 * RATE))  # Moonshine misreads a short answer that ends abruptly.
OPEN = re.compile(r"\b(is|are|and|because|so|the|to|minus|plus|times|equals|over|divided by|but|if|then|um+|uh+|I think|let me think)[\s.?!…]*$", re.I)


def clean(text):
    text = re.sub(r"\[(?:noise|silence|music|inaudible|blank_audio)\]", "", text, flags=re.I).strip()
    return text if any(c.isalnum() for c in text) else ""


class Background:
    """Require sustained sound above the recent room level as well as a VAD match."""

    def __init__(self):
        self.quiet = deque(maxlen=150)
        self.recent = deque(maxlen=30)
        self.floor = 0

    def accepts(self, frame, state):
        # Measure 10 ms blocks, independent of the detector's frame size.
        samples = np.frombuffer(frame, dtype="<i2").astype(np.float32)
        for start in range(0, len(samples) - 159, 160):
            block = samples[start:start + 160]
            power = float(block @ block) / len(block)
            self.recent.append(power)
            if state == "QUIET":
                self.quiet.append(power)
                if len(self.quiet) >= 30:
                    self.floor = median(self.quiet)
        # Keep quiet voices in quiet rooms. A single click cannot open the gate.
        if state != "SPEAKING" or (self.floor and sum(p > 4 * self.floor for p in self.recent) < 6):
            return False
        self.recent.clear()
        return True


class Turns:
    def __init__(self, models, emit):
        self.models, self.emit = models, emit
        self.background = Background()
        self.pending = bytearray()
        self.audio = bytearray()
        self.parts = []
        self.active = False
        self.quiet = 0
        self.segment = 0
        self.complete = False
        self.jobs = set()
        self.preview_job = None
        self.preview_offset = 0
        self.draft = self.displayed = ""
        self.preview_failed = False

    async def push(self, data):
        self.pending.extend(data)
        n = 2 * self.models.vad.num_frames_required()
        while len(self.pending) >= n:
            frame = bytes(self.pending[:n])
            del self.pending[:n]
            state = await self.models.vad.analyze_audio(frame)
            self.frame(frame, state.name)

    def frame(self, frame, state):
        self.audio.extend(frame)
        if not self.active and self.background.accepts(frame, state):
            self.active = True
            self.complete = False
            self.quiet = 0
            if not self.parts:
                self.emit("speech", "")
        if self.active:
            if state == "QUIET" or len(self.audio) >= 20 * RATE:
                self.active = state != "QUIET"
                self.segment += 1
                self.preview_offset = 0
                self.draft = ""
                self.preview_failed = False
                self.parts.append("")
                job = asyncio.create_task(self.decode(bytes(self.audio), len(self.parts) - 1, self.segment))
                self.jobs.add(job)
                job.add_done_callback(self.jobs.discard)
                self.audio.clear()
                # The VAD already waited for this silence.
                self.quiet = 0 if self.active else int(.20 * RATE)
            elif (not self.preview_failed and len(self.audio) - self.preview_offset >= PREVIEW_INTERVAL
                  and (not self.preview_job or self.preview_job.done())):
                # Only one preview in flight. If the CPU is busy the next batch
                # absorbs all intervening frames. Never stall the voice detector.
                chunk = bytes(self.audio[self.preview_offset:])
                self.preview_offset = len(self.audio)
                self.preview_job = asyncio.create_task(self.preview(chunk, self.segment))
            return
        del self.audio[:-PREROLL]
        if self.parts and state == "QUIET":
            self.quiet += len(frame)
            if self.jobs:
                return
            text = clean(" ".join(self.parts))
            if OPEN.search(text):
                limit = WAIT
            elif self.complete:
                limit = COMPLETE
            else:
                limit = SHORT if len(text.split()) <= 2 else WAIT
            if not text or self.quiet >= limit * RATE:
                self.emit("transcript", text)
                self.displayed = ""
                self.parts.clear()

    def display(self):
        text = clean(" ".join([*self.parts, self.draft]))
        if text != self.displayed:
            self.emit("partial", text)
            self.displayed = text

    async def preview(self, audio, segment):
        if segment != self.segment:
            return
        try:
            text = await self.models.preview(audio)
        except Exception:
            # A preview is optional. Keep the full audio for final recognition.
            if segment == self.segment:
                self.preview_failed = True
            return
        if self.active and segment == self.segment and text:
            self.draft = clean(text)
            self.display()

    async def decode(self, audio, index, segment):
        async def endpoint():
            try:
                return await asyncio.wait_for(self.models.endpoint(audio), .7)
            except Exception:
                return False  # WAIT caps the pause even on analyzer failure.

        try:
            text, done = await asyncio.gather(
                asyncio.wait_for(self.models.recognize(audio + TAIL), 8), endpoint()
            )
            self.parts[index] = clean(text)
            self.display()
            if self.segment == segment and not self.active:
                self.complete = done and bool(self.parts[index])
        except Exception:
            self.emit("inputError", "Speech recognition stopped. Type your question or try the microphone again.")

    def close(self):
        if self.preview_job:
            self.preview_job.cancel()
            self.models.reset_preview()
        for job in self.jobs:
            job.cancel()
        self.audio.clear()
        self.pending.clear()
        self.parts.clear()
