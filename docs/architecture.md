# Desktop architecture

Hootorial has one Mac application, a local Python lesson engine and two small HTTP services. The desktop source includes the services so contributors can run a complete demo. The packaged app includes the engine. Run the services separately.

![Main runtime components and data paths](architecture.svg)

## Where to make a change

| Area | Owner | Responsibility and boundary |
| --- | --- | --- |
| Window and permissions | [src-tauri](../src-tauri/src/main.rs), [native](../native/) | Rust starts the engine and controls the webviews. Swift handles Mac microphone input, playback, window capture and the floating panel. Only the main window can send lesson commands. |
| Interface | [App.svelte](../web/src/App.svelte), [desk](../web/src/desk/) | Navigation, session setup, chat and asynchronous UI state. [events.ts](../web/src/events.ts) describes incoming events. [bridge.ts](../web/src/bridge.ts) owns the transport. |
| Shared work and voice | [paper](../web/src/paper/), [voice](../web/src/voice/) | The UI owns device controls and the preview. The engine owns frame selection, speech boundaries and review timing. |
| Scratchpad | [board](../web/src/board/), [artifact frame](../src-tauri/src/artifact.html) | Render equations and diagrams. Run interactive blocks in sandboxed frames. The floating view receives only the latest page revision. |
| Application lifetime | [main.py](../engine/main.py), [application.py](../engine/application.py) | Decode one JSON command per line. Own the current account, lesson and speech pipeline. End or cancel outstanding work before switching owners. |
| Lesson | [session](../engine/session/) | Session owns consent and lifecycle. Scheduler serializes tutor turns. Paper selects observations. Review runs the bounded tool loop. Feedback holds or discards obsolete corrections. History counts context. Restore rebuilds saved lessons. |
| Tutor and image checks | [providers](../engine/providers/), [service/app.py](../service/app.py) | The engine selects a tutor route and checks streamed calls. The hosted image route verifies the account and meters usage. The local demo substitutes fixtures. |
| Audio and vision | [speech](../engine/speech/), [vision](../engine/vision/) | Local speech detection, transcription, synthesis, image comparison and SVG validation. A partial transcript is temporary. Only a completed question enters a lesson. |
| Classes and personal data | [materials](../engine/materials/), [study](../engine/study/) | Read and prepare files. Keep saved chats, preferences, topics and reusable activities in the local profile. A saved attachment is a reference to an original. |
| Materials backend | [service/search](../service/search/) | API verifies the user. Store owns the catalog and blobs. Office renders slides and documents. Pages handles OCR and excerpts. Index runs two workers. Encoder owns the shared model. |
| Data and build | [firebase](../firebase/), [scripts](../scripts/) | Auth, Firestore and Storage emulators and access rules. Packaging stages a private Python runtime. The demo and native checks use separate ports and profiles. |
| Verification | [tests](../tests/), [web/checks](../web/checks/) | Python tests, native WebKit scenarios and Chromium workflows with a simulated bridge. The preview runner starts one session for each window size. |

## What the review found

The transport, local storage and media boundaries are useful. The most coupled part of the code is the lesson loop. One turn needs the scheduler, history, tools, camera state, timing and study context. The most important change for contributors is making the contracts at those boundaries explicit.

| Measurement on 12 December 2026 | Before | After |
| --- | ---: | ---: |
| Pyright standard diagnostics in `engine/` and `service/` | 107 | 0 |
| Explicitly typed Python parameters | 163 of 656 | 288 of 663 |
| Functions with a return annotation | 72 of 417 | 156 of 424 |
| Explicit TypeScript `any` uses in UI source | 4 | 0 |
| Browser preview runner | 909 lines | 54 lines plus seven fixture and workflow modules |
| Paper component | 422 lines | 357 lines plus an independent share menu |
| Search index | 267 lines | 218 lines plus a page processor |

The Python counts use the syntax tree. They exclude overload declarations, `self`, `cls` and variadic arguments. Standard checking also uses inferred types. A clean run still leaves untyped functions, broad dictionaries and a generic library result assertion. The desktop check covers the engine and services. It does not type-check Python tests or the packaging scripts.

## What crosses each boundary

1. **Question.** The UI assigns a question ID. Rust forwards a JSON line to the engine. The engine admits the permitted material and shared view, then starts a turn. Streamed labels and the final answer keep that ID so the UI can ignore a late response.
2. **Camera.** The student starts sharing. Local comparison filters frames before classification. A frame can qualify for review without permission to mark the paper. The scheduler and feedback state check whether a correction is still current before speaking. See [session behavior](../engine/session/README.md).
3. **Search.** The model supplies a query and optional offset. The engine resolves the active class. The API derives the account from its token and checks the class. The index returns short excerpts and an optional image. See [material search](material-search.md).
4. **Resume.** The engine retrieves a chat under the current owner. The app restores available attachment references, notebook revisions and visible entries. It does not replay old requests or restart sharing.

## Engineering assessment

Keep the process layout. Splitting the engine into more services would add failure modes to the latency-sensitive path. The largest remaining risks are contracts that span modules.

| Priority | Finding | Smallest useful change | Proof |
| --- | --- | --- | --- |
| 1 | The UI types incoming events but the command envelope is open-ended. Python still accepts many untyped dictionaries. | Start with question, capture and attachment commands. Define required fields and validate decoded payloads once. Share examples between Python and TypeScript. | Missing IDs, bad types and stale responses fail the same way on both sides. |
| 2 | The scheduler, review loop and paper callbacks can all access most of the session. | Give the paper path a narrow interface for admission, scheduling and feedback. Preserve event ordering and cancellation. | Run the seeded paper tests and compare the order of emitted events. |
| 3 | Cloud search reuses engine code for document conversion, validation and decoding. Some package initializers also import client code. | Keep shared helpers free of profile state. Move a helper when a second consumer needs it. Keep provider and database access behind their existing owners. | Run the architecture checks and the packaged runtime test. |
| 4 | Speech startup, device state, transcripts and playback share one UI controller. | Extract playback only when the next audio change requires it. Keep one owner for microphone intent and cancellation. | Test mute during startup, interruption, delayed permission and playback errors. |

The highest-risk file to split mechanically is [review.py](../engine/session/review.py). Its request budget, tool results and speech decisions must agree. Keep those decisions together until tests cover the proposed boundary. Use [the contributor checks](../CONTRIBUTING.md) before and after each extraction.
