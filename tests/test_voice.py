"""Synthetic audio, model and download fixtures. No device or network calls."""
import asyncio
import base64
import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine.speech import Voice
from engine.speech.assets import Asset
from engine.speech.turns import TAIL, Turns, clean


class Fixture:
    """Synthetic detector uses the first PCM sample to mark a voice frame."""
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.segments = []
        self.vad = self
        self.warmed = False
        self.block = asyncio.Event()

    async def warm(self):
        self.warmed = True

    async def close(self):
        self.block.set()

    async def reset(self):
        pass

    def num_frames_required(self):
        return 160

    async def analyze_audio(self, frame):
        return SimpleNamespace(name="SPEAKING" if frame[0] else "QUIET")

    async def preview(self, audio):
        return ""

    def reset_preview(self):
        pass

    async def recognize(self, audio):
        self.segments.append(audio)
        return next(self.responses)

    async def endpoint(self, audio):
        return True

    async def synthesize(self, text, key):
        yield b"\x01\x02" * 3, 24000
        await self.block.wait()
        yield b"\x03\x04", 24000


QUIET = bytes(320)
SPEECH = b"\x01\x00" * 160


class Utterance(unittest.IsolatedAsyncioTestCase):
    def turns(self, *responses):
        self.events = []
        self.models = Fixture(*responses)
        self.stream = Turns(self.models, lambda *args: self.events.append(args))
        self.addCleanup(self.stream.close)

    @property
    def committed(self):
        return [event for event in self.events if event[0] != "partial"]

    async def segment(self):
        # Deliberately split the first frame at an odd byte boundary.
        await self.stream.push(SPEECH[:77])
        await self.stream.push(SPEECH[77:] + SPEECH * 8 + QUIET)
        await asyncio.gather(*self.stream.jobs)

    async def test_thinking_pause_preserves_first_syllable_and_two_segments(self):
        self.turns("I think the answer is …", "negative three")
        await self.stream.push(QUIET * 60)
        await self.segment()
        await self.stream.push(QUIET * 365)
        self.assertEqual(self.committed, [("speech", "")])
        self.assertEqual(self.models.segments[0], QUIET * 30 + SPEECH * 9 + QUIET + TAIL)
        await self.segment()
        await self.stream.push(QUIET * 120)
        self.assertEqual(self.committed, [("speech", ""), ("transcript", "I think the answer is … negative three")])

    async def test_endpoint_failure_is_bounded(self):
        self.turns("It is negative three")

        async def failed(audio):
            raise RuntimeError

        self.models.endpoint = failed
        await self.segment()
        await self.stream.push(QUIET * 100)
        self.assertEqual(len(self.committed), 1)
        await self.stream.push(QUIET * 350)
        self.assertEqual(self.committed[-1], ("transcript", "It is negative three"))

    async def test_short_reply_does_not_wait_for_smart_turn(self):
        self.turns("No")

        async def incomplete(audio):
            return False

        self.models.endpoint = incomplete
        await self.segment()
        await self.stream.push(QUIET * 120)
        self.assertEqual(self.committed, [("speech", "")])
        await self.stream.push(QUIET * 20)
        self.assertEqual(self.committed[-1], ("transcript", "No"))

    async def test_smart_turn_controls_submission(self):
        self.turns("I am thinking", "yes")

        async def endpoint(audio):
            return len(self.models.segments) > 0 and audio.startswith(QUIET)

        self.models.endpoint = endpoint
        await self.segment()
        await self.stream.push(QUIET * 200)
        self.assertEqual(self.committed, [("speech", "")])
        await self.segment()
        await self.stream.push(QUIET * 120)
        self.assertEqual(self.committed[-1], ("transcript", "I am thinking yes"))

    async def test_confident_endpoints_still_join_across_a_pause(self):
        self.turns("Maybe three", "or four")
        await self.segment()
        await self.stream.push(QUIET * 85)
        self.assertEqual(self.committed, [("speech", "")])
        await self.segment()
        await self.stream.push(QUIET * 91)
        self.assertEqual(self.committed, [("speech", ""), ("transcript", "Maybe three or four")])

    async def test_open_short_thought_waits_even_when_the_endpoint_is_confident(self):
        self.turns("I think.")
        await self.segment()
        await self.stream.push(QUIET * 370)
        self.assertEqual(self.committed, [("speech", "")])
        await self.stream.push(QUIET * 11)
        self.assertEqual(self.committed[-1], ("transcript", "I think."))

    async def test_previews_replace_the_active_segment_and_keep_prior_words(self):
        self.turns("I think the answer is", "negative three")
        guesses = iter(["I think", "I think the answer", "negative tree"])
        chunks = []
        async def preview(audio):
            chunks.append(audio)
            return next(guesses)
        self.models.preview = preview
        for _ in range(2):
            await self.stream.push(SPEECH * 28)
            await self.stream.preview_job
        self.assertEqual(chunks, [SPEECH * 28, SPEECH * 28])
        await self.stream.push(QUIET)
        await asyncio.gather(*self.stream.jobs)
        await self.stream.push(QUIET * 300)
        self.assertEqual(self.events[-1], ("partial", "I think the answer is"))
        await self.stream.push(SPEECH * 28)
        await self.stream.preview_job
        self.assertEqual(self.events[-1], ("partial", "I think the answer is negative tree"))
        await self.stream.push(QUIET)
        await asyncio.gather(*self.stream.jobs)
        self.assertEqual(self.events[-1], ("partial", "I think the answer is negative three"))
        await self.stream.push(QUIET * 125)
        self.assertEqual(self.committed, [("speech", ""), ("transcript", "I think the answer is negative three")])

    async def test_late_preview_cannot_overwrite_final_transcript(self):
        self.turns("A question")
        release = asyncio.Event()
        async def slow(audio):
            await release.wait()
            return "Obsolete"
        self.models.preview = slow
        await self.stream.push(SPEECH * 65 + QUIET)
        await asyncio.gather(*self.stream.jobs)
        await self.stream.push(QUIET * 130)
        release.set()
        await self.stream.preview_job
        self.assertEqual(self.events[-1], ("transcript", "A question"))
        self.assertNotIn(("partial", "Obsolete"), self.events)

    async def test_failed_preview_does_not_drop_the_turn(self):
        self.turns("A question")
        async def failed(audio):
            raise RuntimeError
        self.models.preview = failed
        await self.stream.push(SPEECH * 28)
        await self.stream.preview_job
        await self.stream.push(QUIET)
        await asyncio.gather(*self.stream.jobs)
        await self.stream.push(QUIET * 130)
        self.assertEqual(self.committed, [("speech", ""), ("transcript", "A question")])

    async def test_noise_and_short_replies(self):
        self.assertEqual(clean(" [noise] ..."), "")
        for word in ("yes", "two", "no", "2"):
            self.assertEqual(clean(word), word)


class Pipeline(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.events = []
        self.voice = Voice(self.events.append)
        self.models = Fixture("No")

    async def asyncTearDown(self):
        self.voice.close()
        await asyncio.sleep(0)

    async def send(self, kind, **kwargs):
        await self.voice.handle({"type": "voice." + kind, "id": 7, **kwargs})

    async def test_progress_failure_and_retry(self):
        params = dict(size="medium", detector="firered", voice="af_heart")
        with patch("engine.speech.models.load", side_effect=OSError("private data")):
            await self.send("prepare", **params)
            await self.voice.setup
        self.assertEqual(self.events[-1]["type"], "voice.failed")
        self.assertNotIn("private data", str(self.events))

        def load(size, detector, voice, report):
            report(50, 100)
            return self.models

        with patch("engine.speech.models.load", side_effect=load):
            await self.send("prepare", **params)
            await self.voice.setup
        self.assertTrue(self.models.warmed)
        self.assertEqual(self.events[-2]["progress"], .5)
        self.assertEqual(self.events[-1]["type"], "voice.ready")

    async def test_pause_drops_pcm_and_pending_synthesis(self):
        self.voice.models = self.models
        await self.send("listen")
        await self.send("speak", text="What comes next?")
        await asyncio.sleep(0)
        self.assertEqual(self.events[-1]["type"], "voice.audio")
        self.voice.reset()
        await self.send("pcm", audio=base64.b64encode(SPEECH).decode())
        self.models.block.set()
        await asyncio.sleep(0)
        self.assertEqual([e["type"] for e in self.events], ["voice.listening", "voice.audio"])

    async def test_synthesis_is_separate_from_playback(self):
        self.voice.models = self.models
        self.models.block.set()
        await self.send("speak", text="Ready?")
        await self.voice.writer
        self.assertEqual([e["type"] for e in self.events], ["voice.audio"] * 2 + ["voice.synthesized"])


class Cache(unittest.TestCase):
    def test_verify_before_install_and_detect_later_corruption(self):
        with TemporaryDirectory() as root, patch("engine.speech.assets.urlopen") as get:
            path = Path(root) / "model"
            asset = Asset(path, "https://example.invalid", 4, hashlib.sha256(b"good").hexdigest())
            get.side_effect = [BytesIO(b"bad!"), BytesIO(b"good"), BytesIO(b"good")]
            counts = []
            with self.assertRaises(ValueError):
                asset.prepare(counts.append)
            self.assertFalse(path.exists())
            asset.prepare(counts.append)
            asset.prepare(counts.append)
            self.assertEqual(get.call_count, 2)
            path.write_bytes(b"bad!")
            asset.prepare(counts.append)
            self.assertEqual(path.read_bytes(), b"good")

    def test_missing_bytes_counts_only_unverified_files(self):
        from engine.speech.assets import missing_bytes
        with TemporaryDirectory() as root, patch("engine.speech.assets.urlopen") as get:
            good = Path(root) / "cached"
            good.write_bytes(b"good")
            files = [Asset(good, "", 4, hashlib.sha256(b"good").hexdigest()),
                     Asset(Path(root) / "missing", "", 12, "")]
            with patch("engine.speech.assets.manifest",return_value=files):
                self.assertEqual(missing_bytes("medium","firered"), 12)
                good.write_bytes(b"oops")
                self.assertEqual(missing_bytes("medium","firered"), 16)
                get.assert_not_called()


class Backpressure(unittest.IsolatedAsyncioTestCase):
    async def test_overflow_keeps_device_and_discards_partial_turn(self):
        events = []
        voice = Voice(events.append)
        voice.models = Fixture("Recovered")
        async def send(kind, **fields):
            await voice.handle(dict(type="voice."+kind,id=4,**fields))
        try:
            await send("listen")
            await asyncio.sleep(0)
            await send("pcm",audio=base64.b64encode(SPEECH).decode())
            await asyncio.sleep(0)
            self.assertEqual(events[-1]["type"],"voice.speech")
            old = voice.reader
            for _ in range(51):
                await send("pcm",audio=base64.b64encode(QUIET).decode())
            await asyncio.sleep(0)
            self.assertTrue(old.cancelled())
            self.assertEqual(voice.mic,4)
            self.assertIn("voice.gap", [e["type"] for e in events])
            await send("pcm",audio=base64.b64encode(SPEECH*2+QUIET).decode())
            for _ in range(155):
                await asyncio.sleep(0)
                await send("pcm",audio=base64.b64encode(QUIET).decode())
                if events[-1]["type"]=="voice.transcript":
                    break
            self.assertEqual([e["text"] for e in events if e["type"]=="voice.transcript"],["Recovered"])
            self.assertNotIn("voice.inputError", [e["type"] for e in events])
            await send("mute")
            self.assertIsNone(voice.mic)
        finally:
            voice.close()


class TestBackground(unittest.TestCase):
    def test_room_level_and_single_tap_do_not_open_mic_but_short_answer_does(self):
        from engine.speech.turns import Background
        gate = Background()
        def pcm(value):
            return value.to_bytes(2, 'little') * 160
        for _ in range(100):
            gate.accepts(pcm(200), "QUIET")
        self.assertFalse(gate.accepts(pcm(4200), "SPEAKING"))
        for _ in range(40):
            self.assertFalse(gate.accepts(pcm(270), "SPEAKING"))
        self.assertTrue(any(gate.accepts(pcm(550), "SPEAKING") for _ in range(8)))
