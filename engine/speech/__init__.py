"""Speech bridge. No model import, download or microphone use at startup."""
import asyncio
import base64
from importlib.util import find_spec

from ..settings import LOCAL_DEV
from . import assets, models
from .turns import Turns


class Voice:
    def __init__(self, emit):
        self.emit = emit
        self.models = self.setup = self.reader = self.writer = None
        self.mic = None
        self.queue = None
        self.inspection = None

    def send(self, event, key, text="", **extra):
        self.emit({"type": "voice." + event, "id": key, "text": text, **extra})

    async def handle(self, event):
        kind, key = event.get("type"), event.get("id")
        if not isinstance(key, int):
            return
        if kind == "voice.status":
            packages = ("pipecat", "moonshine_voice", "kokoro_onnx", "fireredvad", "torch")
            self.send("status", key, installed=all(find_spec(name) for name in packages))
        elif kind == "voice.cache":
            size, detector = event.get("size"), event.get("detector")
            if size in ("small", "medium") and detector in ("silero", "firered"):
                if self.inspection:
                    self.inspection.cancel()
                self.inspection = asyncio.create_task(self.inspect_cache(key, size, detector))
        elif kind == "voice.prepare":
            if self.setup and not self.setup.done():
                return
            self.reset()
            self.setup = asyncio.create_task(self.prepare(key, event))
        elif kind == "voice.mute":
            self.mute()
        elif kind == "voice.cancel":
            self.cancel()
        elif kind == "voice.listen":
            self.mute()
            if not self.models:
                self.send("inputError", key, "Prepare speech first. You can still type.")
                return
            self._start_reader(key)
        elif kind == "voice.pcm" and self.mic == key and self.queue is not None:
            try:
                raw = event["audio"]
                if not isinstance(raw, str) or len(raw) > 8192:
                    raise ValueError
                data = base64.b64decode(raw, validate=True)
                if len(data) % 2:
                    raise ValueError
            except (KeyError, ValueError):
                self.mute()
                self.send("inputError", key, "Invalid microphone audio. Turn the microphone on again.")
                return
            try:
                self.queue.put_nowait(data)
            except asyncio.QueueFull:
                # Recover at the live edge. Never splice a partial utterance across
                # the dropped interval or close a healthy capture device.
                self.mute()
                self.send("gap", key)
                self._start_reader(key)
                self.queue.put_nowait(data)
        elif kind == "voice.speak":
            self.cancel()
            text = event.get("text")
            if self.models and isinstance(text, str) and 0 < len(text) <= 2000:
                self.writer = asyncio.create_task(self.speak(key, text))
            else:
                self.send("outputError", key)

    async def inspect_cache(self, key, size, detector):
        try:
            missing = await asyncio.to_thread(assets.missing_bytes, size, detector)
        except Exception:
            missing = None
        self.send("cache", key, missing=missing, offline=LOCAL_DEV)

    async def prepare(self, key, event):
        loop = asyncio.get_running_loop()

        def progress(done, total):
            loop.call_soon_threadsafe(self.emit, {"type": "voice.progress", "id": key, "progress": done / total})

        size = event.get("size")
        detector = event.get("detector")
        voice = event.get("voice")
        if size not in ("small", "medium") or detector not in ("firered", "silero") or voice not in ("af_heart", "am_michael"):
            self.send("failed", key, "Choose an English voice and detector.")
            return
        try:
            if self.models:
                await self.models.close()
                self.models = None
            model = await asyncio.to_thread(models.load, size, detector, voice, progress)
            await asyncio.wait_for(model.warm(), 45)
            self.models = model
            self.send("ready", key, f"{detector.title()} · Smart Turn · Moonshine {size.title()} · Kokoro {voice}")
        except FileNotFoundError:
            self.send("failed", key, "Speech files are missing. Prepare them outside the demo or type your question.")
        except ImportError:
            self.send("failed", key, "This build does not include the Pipecat speech packages. You can still type.")
        except Exception:
            self.send("failed", key, "Speech setup failed. Check your connection and disk space, then try again.")

    def _start_reader(self, key):
        self.mic, self.queue = key, asyncio.Queue(50)
        self.reader = asyncio.create_task(self.listen(key, self.queue))

    async def listen(self, key, queue):
        def notify(kind, text):
            if key == self.mic and queue is self.queue:
                self.send(kind, key, text)
                if kind == "inputError":
                    self.mute()

        if self.models is None:
            return
        turns = Turns(self.models, notify)
        try:
            await self.models.reset()
            notify("listening", "")
            while True:
                await turns.push(await queue.get())
        except Exception:
            notify("inputError", "The speech detector stopped. Try again or type your question.")
        finally:
            turns.close()

    async def speak(self, key, text):
        if self.models is None:
            return
        try:
            produced = False
            async for pcm, rate in self.models.synthesize(text, str(key)):
                for start in range(0, len(pcm), 24000):
                    raw = base64.b64encode(pcm[start:start+24000]).decode("ascii")
                    self.send("audio", key, audio=raw, rate=rate)
                    produced = True
                    await asyncio.sleep(0)
            self.send("synthesized" if produced else "outputError", key)
        except Exception:
            self.send("outputError", key)

    def mute(self):
        self.mic = self.queue = None
        if self.reader:
            self.reader.cancel()
            self.reader = None

    def cancel(self):
        if self.writer:
            self.writer.cancel()
            self.writer = None

    def reset(self):
        self.mute()
        self.cancel()

    def close(self):
        self.reset()
        if self.inspection:
            self.inspection.cancel()
        if self.setup:
            self.setup.cancel()
        if self.models:
            asyncio.create_task(self.models.close())
            self.models = None
