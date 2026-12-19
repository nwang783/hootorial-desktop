# Hootorial desktop

Hootorial is a Mac tutoring app with a shared scratchpad, local speech processing and class materials. The local demo uses synthetic tutoring responses and runs without a provider key.

[Set up a checkout](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Build the Mac app](docs/build.md)

## Run on this Mac

Open **Hootorial Local.command** in Finder or run `scripts/dev.sh` here. The launcher builds the Svelte interface and Tauri host when needed. It starts Firebase Auth, Firestore, Storage, the image service, the materials service and the desktop app. Use **Continue with email → Create account** on the first visit. After signing in, select **Start demo**. The sliders beside Start demo open session options. Quit the app to stop the services.

The local demo uses a separate profile and test accounts. It needs no API key. Use test files only. Use a test email and a unique test password.

| Component | Local demo |
| --- | --- |
| Python lesson engine | Runs from this checkout through private pipes |
| Authentication, metadata, files | Firebase emulators on 127.0.0.1 ports 19112, 18182 and 19212 |
| Watching | Real local frame filter. The service on port 8788 checks the emulator token and compares image bytes. It treats each changed image as a completed step. |
| Tutor | Fixed distribution example with real scratchpad tools and silent automatic reviews |
| Materials | Backend on port 8791. [Install the search model once](docs/material-search.md) for semantic search. |
| Voice | Uses verified cached speech files. No model downloads in the demo. |
| State | Profile in `build/local/profile`, emulator exports in `build/local/state` after normal shutdown |
| Online tests | Separate app and `scripts/dev-backend.sh`. That script reads the service key and can incur charges. |

The demo simulates teaching and classification. Use it to check interaction, cancellation and storage. It cannot assess a student's work. The offline desk is a separate notes mode. For fresh installation and optional online testing, see [Build](docs/build.md), [Providers](docs/providers.md), [Materials](docs/materials.md) and [Speech](docs/voice.md).

## Live development

Open **Hootorial ChatGPT.command** for browser sign-in and live tutoring. It uses the separate local backend started by `scripts/dev-backend.sh`. Sign-in alone makes no inference request. Live tutoring and image checks can use paid allowances. See [account setup](docs/providers.md).

## Classes and memory

Click a class name to open its chats, searchable files and review topics. The arrow expands its sidebar chats. Use **Upload** to index a file. Class lessons can retrieve relevant pages without attaching the whole file. **Attach files** still lets you select specific pages. Search by keywords or choose **Meaning** for semantic and visual retrieval. Select a hit to open its source.

Click a topic to edit or remove it. Two distinct correct answers clear a tracked topic. Under **Account → Tutor preferences**, add or edit short rules for one class or all classes. The next lesson uses the new rules.

See [material search architecture, measurements and setup](docs/material-search.md).

## Class artifacts

Use **+** beside **Artifacts** below **Topics to review**, choose Quiz, Flashcards, Diagram or Animation, and enter a topic. **Create with Hoot** starts a class lesson and requests the activity. You can also ask Hoot to make or find one during a lesson. The local demo uses fixed geometry examples.

Click the title to preview or delete an artifact. Click the play icon for a fresh attempt. Switch between the activity and **Scratchpad** without resetting your answers. **Submit** sends the answers to Hoot. **Ask Hoot** requests a discussion of a diagram or animation. Neither action adds a camera capture. The existing automatic paper review runs independently if you share your work.

Activities are saved on this Mac for the current account and class, separately from saved chats. A saved conversation can retain submitted answers and feedback. It links to the reusable template by ID. Removing the template leaves that transcript readable. Deleting the class removes its artifacts, topics and class preferences.

## Desk

**New session** shows your class and files. Expand **Tutor settings** for model, reasoning, speed, voice and account controls. Standard is the default for new and resumed chats. Fast requests higher processing speed and can use more credits. The live default is GPT-6.3 Astra with low reasoning. A transient failure before output offers **Retry**. The app waits for your action.

Drag the scratchpad or scroll with two fingers. Pinch over the scratchpad to zoom. Select the hand or hold Space to drag over an interactive control. Click the zoom percentage to reset. The dot grid remains visible over sandboxed drawings.

On Mac, **Share window** opens a floating scratchpad when Hoot has work to show. It follows the latest page across apps and Spaces. Drag its header to move it, drag an edge to resize it, or use the header controls to collapse, enlarge or close it. Use the small window icon on the shared preview to reopen it. Closing the scratchpad leaves the share active. Pausing, stopping the share or ending the lesson closes the floating view. Only the window you selected is shared.

Hover over or click the round share button at the lower left for **Camera**, **Image or PDF** or **Window**. Camera prefers Desk View if macOS lists it. If device names are hidden until access is granted, the app can briefly open the default camera locally to identify Desk View. Sharing starts only after selection. If Desk View is unavailable, Camera uses the default camera. Use the camera menu to change it. The selected source starts automatic review when available. Use the arrows to share a different PDF page. Drag the preview by its title and resize it from the top left. Use the chevron to fold the preview into a movable bar. Sharing continues until you stop it. Drag the conversation divider to resize the chat. Double-click the divider to reset it. The microphone, speaker, Pause and End controls sit above the question field. The three-dot menu contains voice settings and session details. Hoot announces the first direct drawing once per session. Later additions are silent until the explanation. Page and revision controls sit at the top of the scratchpad.

On the home screen, select a recent chat to resume it or use the class sidebar to find older chats. The compose button on a class opens setup with that class selected. End the current chat to return home before you open another one. On normal exit from a lesson choose **Save and end** to retain the transcript and scratchpad. Unsaved work is cleared on an app quit or idle timeout.

Hoot receives a view with each question and can request one fresh view of the same shared source during the answer. In the local demo, share an image and ask “Look again” to test this step. The progress indicator shows elapsed seconds below the latest message while Hoot works. If a voice question interrupts an answer, use **Ask again** under the original question.

Saved chats live in `chats.sqlite3` in the local profile, scoped to the class account. They include text, scratchpad revisions, model and reasoning settings, and file references. Source captures, raw audio, provider tokens and original document bytes stay out of this database. Resuming opens the same tutor mode and reloads available files. It starts with devices off and a fresh context containing the saved text and latest scratchpad state. It does not retain the live state of sliders or animations. Hover over a chat or class and use the three dots to rename it. Delete asks for confirmation. Deleting a class moves its chats to **Other chats** and its files to **No class**. Deleting a single chat removes that saved chat.

| Shortcut | Action |
| --- | --- |
| ⌘B | Toggle classes on the home screen |
| ⌘N | New chat from the home screen |
| ⌘2 | Toggle sharing choices |
| ⌘3 | Toggle conversation |
| ⌘K | Open and focus the question field |
| Return or Shift-Return | Send or add a line |

## Verify

Run `scripts/check.sh` for Python and UI type checks, fixture tests, a web build and browser checks. Run `scripts/dev.sh --check` separately for the native app and disposable emulator suite. The latter uses ports 29112, 28182, 29212, 8789 and 8792.

See [Contributing](CONTRIBUTING.md) for dependencies and focused checks, and [Release preparation](docs/release.md) for outstanding work.

## License

Hootorial's original source code is licensed under the [Apache License, Version 2.0](LICENSE). You can use, modify and distribute this code in commercial products under that license.

Third-party software, model weights and brand assets have separate terms. Both Mac builds include PyMuPDF. The optional speech build also includes Phonemizer and eSpeak NG. Review [third-party licenses](THIRD_PARTY.md) before you distribute a build or run a hosted service.
