# Desktop review · 12 December 2026

**Ready for local trials. Hold deployment.** The latest local build uses Tauri 2, Svelte 5, Swift media controls and a Python lesson engine. The original design brief and the later design choices in the December 11 handoff differ. Keep the required class sign-in and the stacked desk. Let students hide the transcript and resize the desk.

## Standards

| Finding | Assessment |
| --- | --- |
| Shared account | The simulated Google login used one identity and could restore a saved plan. The engine now blocks plan connection and restoration for that identity. Pending reports cannot rewrite a signed-out account file. |
| Consent | Setup preselected a paid service and enabled Watching from availability. Starting a session with ChatGPT authorizes plan use. Selecting a source starts automatic review when available. Stop sharing or pause to cancel. |
| Test isolation | The old backend required a provider key. The local launcher now runs a separate suite and profile. The desktop and service use simulated providers. |
| Spending | The service checked limits before a network wait and recorded only successful calls. It now reserves an estimated $0.001 per check before dispatch. The live local launcher uses a SQLite ledger across restarts. This estimate cannot enforce a hard dollar ceiling if actual usage exceeds the reservation. Production needs shared accounting. |
| Credentials | The documentation now identifies the saved refresh tokens. Move live credentials to the OS keychain and handle multiple app instances before distribution. |
| Native checks | Checks now use separate profiles. The demo test exercises sign-in, the board, Watching, panels, pause, end and quick start. |

## Spec

| Finding | Assessment |
| --- | --- |
| Automatic review | Keep the separate local filter, image classification and tutor queues. Fixtures cover stale feedback, direct questions, timing and context. Handwriting accuracy is unmeasured. |
| Paused materials | The user could submit a change that the paused engine ignored. The desk now disables the action while paused. |
| Capture failure | A lost source could discard a typed question. The desk now sends the question without the stale image. A browser test forces capture failure. |
| Voice | Recognition and playback work with generated speech. The in-app response timer starts at transcript completion. Measure physical end of speech to first audible reply, interruption delay and echo on real devices before making latency claims. |
| Interactive pages | Keep the isolated frame. Add execution limits and a way to terminate a stalled interactive block before release. |

Keep the live tutor on the student's Mac. Only the image service should hold the project key for automatic checks. Replace the emulator-only account client with a tested production configuration before release. Verify current provider eligibility, pricing and terms separately. Test a complete lesson with real handwriting in quiet and noisy rooms. Measure step detection, interruptions, cost and cache reuse. Test a crash, account changes, camera and selected-window permissions. Distribution signing and release packaging remain separate work.

## Evidence

Apple Silicon, macOS 26.6.2, Python 3.12.15, Node 24.22.1. 133 Python tests passed with four emulator tests skipped. The separate suite passed all 13 selected tests including those four. Browser OAuth tests used signed fixtures. Native Tauri and browser checks passed. Browser previews use sample data at 980 × 620 and 1250 × 805. The generated speech loopback used FireRed, Smart Turn, Moonshine Medium and Kokoro. All three phrases matched after number normalization. Transcript delays were 0.53, 0.46 and 2.32 seconds. These are single-run results. Microphone, camera and window checks used synthetic inputs.

A second check reproduced a FireRed microphone queue overflow at 11.36 seconds with concurrent Kokoro speech. With one CPU thread for FireRed, the 20-second check completed. The same three generated utterances took 0.47, 0.35 and 1.07 seconds to transcribe after speech. The microphone now recovers from overflow without mixing fragments from either side of a gap. Real device latency remains unmeasured.

Three short, authorized Fast mode requests tested ChatGPT plan routing. The literal fast tier returned HTTP 400. The account catalog advertised priority. Two requests with that ID succeeded but both reported the default processing tier. No latency improvement was established. The native test verified the pre-drawing cue, pinch events, returning home before switching chats, and resuming a saved conversation.

The desktop directory is untracked in the parent checkout. A fresh clone will omit this work until the source is added to version control.
