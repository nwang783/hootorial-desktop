# Local speech

In a lesson, click **Microphone** to start listening or **Speaker** to hear Hoot. The first click prepares speech and then activates the selected control. Click again to cancel. Pausing or ending the lesson cancels pending device activation. The app asks for microphone access only when you turn on the microphone. Loaded models stay ready across lessons until you quit the app or change the voice.

Use **Voice settings** to choose Heart, Michael or the Mac voice. Recognition and pause detection are automatic.

A temporary transcript shows the words as you speak. The text can change as you continue. Only the final transcript goes into the conversation. Muting, pausing or sending a typed message clears the preview and keeps typed drafts separate.

Hoot processes audio on this device. A live lesson sends the final question as text to the selected tutor, with any permitted lesson context. Speech never switches to a cloud service. The offline desk does not require an API key.

Plain sentences can play while the answer streams. If Markdown appears, the app waits for the rest of that answer and converts the remaining text to speech. The chat retains lists and emphasis. Speech omits formatting, code blocks, URLs and embedded drawings.

## Speech options

- **Pipecat** uses FireRed Streaming, Smart Turn, English Moonshine Medium and Kokoro Heart by default. The engine also supports Silero and Moonshine Small for development tests. Use an Apple Silicon Mac with macOS 15 or later for the Moonshine wheel.
- **Mac speech** uses the speech APIs in the Tauri app. This option needs an installed US English voice. Dictation also needs local US English recognition and speech recognition permission. If local recognition is unavailable, use the keyboard. Mac speech uses its own pause detection. It does not use Smart Turn.

On macOS the app uses built-in speech if the local packages are absent or the voice models fail to load. No service starts on launch.

## Build with Pipecat

Use a dedicated Python 3.12 build environment with the desktop dependencies. Install the extra packages from the desktop directory before packaging the Tauri app.

```sh
.venv/bin/python -m pip install -r engine/speech/requirements.txt
```

Include the full environment in the Python runtime for this build. The app checks local files first and downloads missing or invalid files on first use in the live build. **Download for offline use** can prepare them in advance. The isolated demo never downloads models. It needs about 625 MB for Medium or 498 MB for Small. Pipecat includes Silero and Smart Turn. The app downloads Moonshine data from Moonshine, Kokoro from GitHub and FireRed from Hugging Face.

Both development launchers and tests reuse `~/.cache/hootorial/speech` across profiles. Moonshine Small and Medium have separate weights. Switching the detector or Kokoro voice keeps the existing Moonshine files. The app checks the Moonshine catalog sizes and CRC32C values. It checks SHA-256 for Kokoro and the FireRed weights. The small FireRed normalization table uses a fixed repository revision and a local checksum from the first download. On retry, the app reuses valid files. It runs silent input and a short synthesis test without playback before it reports that setup is complete.

## Turn and playback checks

The Pipecat input path requests echo cancellation. Audio uses 16 kHz mono 16-bit PCM and a 300 ms buffer before speech. FireRed advances a 25 ms window by 10 ms. After a 120 ms speech detection threshold, the app checks the sound against recent room noise. It looks for at least 60 ms of sound at twice the background amplitude in the last 300 ms. This reduces false triggers from distant voices and taps. It cannot identify which person spoke.

Both speech services pause playback while they check a possible interruption. The tutor keeps working. Empty input, fillers and matched echoes release the pause and keep queued speech. An accepted transcript interrupts playback and starts a new question. Typing a question discards any unfinished microphone input.

Smart Turn checks pauses while Moonshine transcribes each segment. A complete answer needs at least 1.1 seconds of silence. A short, uncertain answer gets 1.45 seconds. A trailing phrase or longer uncertain answer gets 4 seconds. Mac dictation uses 1.1 seconds after its last update or 4 seconds for a trailing phrase. Continued speech during this time stays in one message.

Hoot can also wait silently after receiving an unfinished voice transcript. The next message includes the earlier fragment in its context. Typed questions, manual retries, quiz submissions and follow-up tool results still require an answer.

A completed playback event comes from the audio player. Mac speech reports word boundaries. Kokoro does not supply word times. For an interruption, the app counts completed phrases and leaves the partial Kokoro phrase unconfirmed. It does not infer words from elapsed time.

Run these tests from the desktop directory. They use synthetic input and simulated devices.

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_voice*.py'
# Optional with installed speech models. This uses generated sound and no devices.
.venv/bin/python scripts/voice-loopback.py --noise
cd web
node --test src/voice/voice.test.mjs
```

For a live trial, compare both detectors on the same recording. Include pencil noise, a long pause, a short answer and an interruption. Check microphone denial, mute, pause, source change and end of session. Measure stop delay and end-to-first-audio delay separately. The automated tests do not establish speech accuracy or latency.

## Integration references

- [Pipecat Moonshine](https://docs.pipecat.ai/api-reference/server/services/stt/moonshine) and [Kokoro](https://docs.pipecat.ai/api-reference/server/services/tts/kokoro)
- [FireRed streaming API](https://github.com/FireRedTeam/FireRedVAD/blob/main/fireredvad/stream_vad.py) and [model revision](https://huggingface.co/FireRedTeam/FireRedVAD/tree/3ffcd1a5a7315fd049e1826736677b37a9ca6043/Stream-VAD)
- [Pipecat Smart Turn](https://github.com/pipecat-ai/smart-turn) and [Moonshine package](https://pypi.org/project/moonshine-voice/0.1.6/)
- [Apple on-device recognition](https://developer.apple.com/documentation/speech/sfspeechrecognitionrequest/requiresondevicerecognition)
