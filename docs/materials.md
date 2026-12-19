# Materials and local test accounts

Use **+** beside Classes or **New class** in session setup. Enter a name and optionally choose one or more files. Select **Create class** to save. If an upload fails, the class and earlier uploads remain saved. Remove the failed file or retry the remaining uploads.

During a session, drag files onto the conversation, or paste a screenshot into the message box. Each upload adds a preview card. Click it to open the file. Your draft stays in the message box. Uploads are saved in Materials under the current class or under **No class**. Ending a chat without saving does not delete these uploads.

The app attaches each file to the lesson when it fits. A large document can still be previewed if it exceeds the lesson limit. Open **Materials** to select a page range. If a file already has a selected range, dropping it again keeps that range. Saving the chat preserves file references and the position of each card.

Choose a class or leave **No class** selected. Class files are indexed automatically. Hoot can search the current class. Files without a class require manual selection. Use **Upload files** to save an original. Expand **Attach files** and select a checkbox to include a specific file in full. The selection shows an approximate token count. You can start with no files.

Signed-in users can upload PowerPoint (.pptx) and Word (.docx) files from the class page, the new class dialog or session materials. Hootorial keeps the original and creates a static PDF for search and preview. Slide numbers include hidden slides. Animations, video playback and speaker notes are unavailable. Fonts and layout can differ. For locked files, linked media, macros or older Office formats, export a PDF first. The temporary paper camera menu still accepts images and PDFs only.

Select a PowerPoint file to include all slides. Use **All slides** to select a range. Select a PDF or Word file to include all pages. For part of a file, click **All pages**. Drag either end of the slider, move a selected interval by dragging its center, or type a page or range such as `42` or `28–76`. Press Enter or select **Use pages**. Cancel keeps the previous selection.

Each selected page includes its extracted text and a color image. The app scales down page images for long documents. Choose a shorter range for finer detail and lower usage. The app labels excerpts and identifies pages without extracted text. The separate search service uses OCR on image-only pages.

The original file limit is 8 MiB. Plain text and Markdown support 96 KiB of text. PDF extraction allows 384 KiB of text. The combined selection must fit 14 MiB after conversion and the model's available context. Hootorial estimates PDF image costs from the dimensions of each rendered JPEG using 32-pixel patches and a local safety margin. Estimates can differ from the provider's count. The app checks limits again before sending a request.

The app prepares manual attachments locally. The [materials service](material-search.md) handles authenticated uploads and search. Live tutoring sends the selected class name, preferences, retrieved references and selected file content to OpenAI. Clearing a checkbox keeps the saved original. Removing a file or replacing a page range during a lesson requires a fresh session. This clears previous references from future requests. The app cannot recall earlier requests. The trash button deletes a saved original after confirmation.

## Storage

Guest files and operational measurements stay in `~/Library/Application Support/Hootorial/guest.sqlite3` on macOS. Guests on the same macOS login share this database. It uses the file permissions of the local user. It has no separate encryption. The app removes guest summaries older than 30 days on the next report.

Test accounts use a separate Firebase emulator project, `demo-hootorial-desktop`. Use test data only. Sign in with a test email and a unique test password. Choose **Continue with email** and then **Create account** for a new test profile. The local service saves the email, account ID and refresh token in an owner-only account.json file. Sign-out removes the file. ID tokens stay in memory. Firebase sign-in and ChatGPT plan access are separate.

The live development app uses the following ports. The [isolated demo](../README.md) adds 10000 to each port.

| Service | Host | Port |
|---|---|---|
| Authentication | 127.0.0.1 | 9112 |
| Firestore | 127.0.0.1 | 8182 |
| Storage | 127.0.0.1 | 9212 |
| Materials | 127.0.0.1 | 8790 |

Firestore stores metadata under `students/{uid}/items/{id}`. Storage uses the same path for each original. Firestore stores one summary per lesson under `telemetry/{uid}/sessions/{session_id}`. Rules check the owner, accepted fields and measurement types. Clients cannot read summaries or totals. The desktop service retries a failed report once from memory. It does not save a retry queue or a development trace. The local emulator keeps summaries until its test state is discarded. Limit test exports to 30 days. Set a retention policy before any production use.

## Run the emulators

Use the Firebase CLI and Java 21. Follow the [material service setup](material-search.md). Run `scripts/dev-backend.sh` for the live development profile or `scripts/dev.sh` for the isolated demo. Keep local exports private. Use `scripts/dev.sh --check` to test a separate disposable suite with account isolation, upload and deletion, token refresh, duplicate reports and invalid summary fields.
