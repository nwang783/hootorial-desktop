"""Optional Pipecat imports stay outside the launch and typed-question path."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import assets


def load(size, detector, voice, report):
    os.environ["PIPECAT_SMART_TURN_LOG_DATA"] = "false"
    from loguru import logger
    logger.disable("pipecat")
    from moonshine_voice import Transcriber, string_to_model_arch
    from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
    from pipecat.audio.vad.vad_analyzer import VADAnalyzer, VADParams
    from pipecat.services.kokoro.tts import KokoroTTSService

    params = VADParams(confidence=.65, start_secs=.12, stop_secs=.20, min_volume=.4)
    if detector == "firered":
        import torch
        # FireRed runs a tiny CPU inference every 10 ms. A worker team per frame
        # can fall behind real time, especially while Kokoro synthesizes a reply.
        torch.set_num_threads(1)
        from fireredvad import FireRedStreamVad, FireRedStreamVadConfig
        from fireredvad.core.constants import FRAME_LENGTH_SAMPLE, FRAME_SHIFT_SAMPLE

        class FireRed(VADAnalyzer):
            def __init__(self):
                super().__init__(params=params)
                self.model = FireRedStreamVad.from_pretrained(
                    str(assets.ROOT / "firered"), FireRedStreamVadConfig(use_gpu=False)
                )
                self.window = b""

            def num_frames_required(self):
                return FRAME_SHIFT_SAMPLE

            def voice_confidence(self, buffer):
                # Shift a 25 ms window by 10 ms. The network keeps its own state.
                self.window = (self.window + buffer)[-2 * FRAME_LENGTH_SAMPLE:]
                if len(self.window) < 2 * FRAME_LENGTH_SAMPLE:
                    return 0.0
                frame = np.frombuffer(self.window, dtype="<i2")
                return float(self.model.detect_frame(frame).smoothed_prob)

            def reset(self):
                self.window = b""
                self.model.reset()

        def factory() -> VADAnalyzer:
            return FireRed()
    else:
        from pipecat.audio.vad.silero import SileroVADAnalyzer

        class Silero(SileroVADAnalyzer):
            def reset(self):
                self._model.reset_states()
                self._windows_since_reset = self._low_confidence_windows = 0

        def factory() -> VADAnalyzer:
            return Silero(params=params)

    assets.prepare(size, detector, report)
    stt = Transcriber(str(assets.ROOT / size), string_to_model_arch(size + "-streaming"))
    tts = KokoroTTSService(
        model_path=str(assets.ROOT / "kokoro-v1.0.onnx"),
        voices_path=str(assets.ROOT / "voices-v1.0.bin"),
        settings=KokoroTTSService.Settings(voice=voice, speed=1.0),
    )
    return Models(factory(), stt, tts, LocalSmartTurnAnalyzerV3())


class Models:
    def __init__(self, vad, stt, tts, turn):
        self.stt, self.tts, self.turn = stt, tts, turn
        self.turn.set_sample_rate(16000)
        self.vad = vad
        self.vad.set_sample_rate(16000)
        # One native recognizer serves both previews and final transcripts. A cancelled
        # coroutine cannot interrupt a native call, so serialize them on one worker.
        self.closed = False
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="speech")
        self.stream = None

    async def warm(self):
        silence = bytes(16000)
        await self.vad.analyze_audio(silence)
        await self.endpoint(silence)
        await self.recognize(silence)
        if not [audio async for audio in self.synthesize("Ready.", "warm")]:
            raise RuntimeError("No speech audio")
        await self.reset()

    async def reset(self):
        self.turn.clear()
        # Wait for any in-flight analysis from the prior source to finish.
        await self.vad.analyze_audio(b"")
        self.vad.reset()
        # Pipecat's sample-rate setter does not flush partial bytes.
        self.vad._vad_buffer = b""
        self.vad.set_sample_rate(16000)

    async def endpoint(self, audio):
        self.turn.clear()
        self.turn.append_audio(audio[-8 * 32000:], True)
        state, _ = await self.turn.analyze_end_of_turn()
        return state.name == "COMPLETE"

    def _end_stream(self):
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    def reset_preview(self):
        if not self.closed:
            self.worker.submit(self._end_stream)

    def _transcribe(self, audio, final):
        samples = (np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768).tolist()
        if final:
            self._end_stream()
            result = self.stt.transcribe_without_streaming(samples, 16000)
        else:
            if self.stream is None:
                # Turns schedules the updates itself. Disable implicit updates for
                # the lifetime of this segment (at most 20 seconds).
                self.stream = self.stt.create_stream(update_interval=60)
                self.stream.start()
            self.stream.add_audio(samples, 16000)
            result = self.stream.update_transcription()
        return " ".join(line.text for line in result.lines).strip()

    async def preview(self, audio):
        return await asyncio.get_running_loop().run_in_executor(self.worker, self._transcribe, audio, False)

    async def recognize(self, audio):
        return await asyncio.get_running_loop().run_in_executor(self.worker, self._transcribe, audio, True)

    async def synthesize(self, text, key):
        from pipecat.frames.frames import TTSAudioRawFrame, ErrorFrame
        async for f in self.tts.run_tts(text, key):
            if isinstance(f, ErrorFrame):
                raise RuntimeError("Synthesis failed")
            if isinstance(f, TTSAudioRawFrame):
                yield f.audio, f.sample_rate

    async def close(self):
        if self.closed:
            return
        self.reset_preview()
        self.closed = True
        self.worker.submit(self.stt.close)
        self.worker.shutdown(wait=False)
        await self.vad.cleanup()
        await self.turn.cleanup()
