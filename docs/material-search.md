# Material service

## Decision

Run text extraction, OCR, EmbeddingGemma 2 and both retrieval tools in a separate backend process. Keep one model in memory across students. Use a single service process and a persistent volume for this release. Each desktop stores its own chats, topic progress and preferences. It does not keep a vector index or install a model for search.

| Operation | Route | Behavior |
|---|---|---|
| List catalog | GET /v1/materials | Authorize the user and reconcile missing or interrupted jobs. |
| Create class | POST /v1/classes | Generate an ID under the verified owner. |
| Rename or remove class | PATCH or DELETE /v1/classes/{class} | Rename in place or detach the originals and discard the class index. |
| Upload | POST /v1/materials/upload | Stream one binary object with percent-encoded X-Filename and optional X-Course headers. |
| Read or delete | GET or DELETE /v1/materials/{file} | Serve owner-only bytes as an attachment or remove the original, metadata and index entries. |
| Read Office preview | GET /v1/materials/{file}?preview=true | Serve the owner’s static PDF. The default route still serves the original. |
| Status | GET /v1/classes/{class}/index | Return indexing state by file ID. |
| Retry | POST /v1/classes/{class}/index/{file} | Resume missing vectors. |
| Retrieve | POST /v1/classes/{class}/search | Return ranked snippets, source names, page numbers, next_offset and an optional first-page preview. |

The app resolves the class from the selected lesson and supplies a Firebase ID token. The model supplies only query text and pagination. The server verifies the token, derives the UID, checks the class under that UID, and scopes each database query to both UID and class. The service has no need for a ChatGPT credential or OpenAI API key. Firebase clients cannot write or read original files or catalog records directly. The service uses server credentials. Keep these credentials out of client builds.

Speech, camera capture, image preparation and frame comparison stay on the desktop. The separate live Decisions and tutoring paths still use selected shared frames. They do not enter the material index. The material service handles saved uploads only. Live tutoring can send returned excerpts and previews to the tutor.

## Index and memory

* Original files go into private Firebase Storage under an opaque UUID. Firestore holds the catalog. Validate size and format on the service, reject unsupported or encrypted files, and treat extracted material as untrusted data. Uploads are limited to 8 MiB, 1,500 pages and 6,000 chunks for indexing. Per-account storage is limited to 512 MiB and 1,000 items. A repeated upload of identical bytes in the same class returns the existing item.
* Convert PPTX and DOCX once before saving. Use a temporary directory, an isolated LibreOffice profile and a 14-second process timeout. Reject packages above 5,000 parts or 96 MiB expanded. The generated PDF must fit 24 MiB. It counts toward the same account quota as originals. Store it under `students/{uid}/previews/{id}`, verify its digest before use and remove it on file deletion. Index the rendered text and image of each slide or page in the background.
* The backend stores extracted text, SQLite FTS5 terms and normalized 768-dimensional vectors in its own database. It stores no second copy of the original image. A file ID identifies an immutable original. Index jobs resume after a restart when the catalog is listed. Reuse vectors until the model revision changes. Deletion removes index rows, including pending work. A per-owner lock serializes catalog operations.
* Split text into 1,000-character windows with 100 characters of overlap. Index the first chunk of each PDF page with its rendered page, and index standalone pictures with their OCR text. Use Apple Vision on macOS and Tesseract on Linux for image-only pages. The keyword worker runs independently of the vector worker.
* Prefer keyword search for exact terms and numbers. Use vector search for paraphrases, pictures and diagrams. Each page returns at most three 420-character excerpts and optionally one JPEG preview up to 960 pixels on its long edge. Hoot gets two searches per turn and may choose a later offset. The desktop checks its remaining context before appending results. Manual attachments still send the entire selected excerpt.
* Review topics are capped at 200 per class. A new mistake resets its progress. Two distinct correct attempts remove the topic. Store a digest of the first correct attempt to reject repeats. Tutor topic lookup returns ten entries per page. Topic edits are available on the class page.
* Account → Tutor preferences holds up to 12 short rules totaling 1,200 characters across scopes. The app takes a snapshot of global and applicable class rules at lesson start. A change during the lesson affects future sessions only.

## Local development

Install LibreOffice on the materials host for PowerPoint and Word uploads. On macOS use `/Applications/LibreOffice.app` or set `HOOT_SOFFICE` to the full path to the executable inside the app. Local development also accepts a symlink at `build/soffice` to that executable. On Linux install LibreOffice Writer and Impress under `/usr`, fonts and Bubblewrap with user namespaces available. Test the converter in the target runtime before release. There is no desktop download.

Install dependencies in the backend environment and download the pinned public model once.

```sh
uv pip install --python .venv/bin/python -r service/search/requirements.txt
.venv/bin/python -m service.search.install
```

The model lives in `~/.cache/hootorial-backend`. Development uses the same API and model as the hosted service. Run `scripts/dev-backend.sh` for the ChatGPT profile. If the emulators and Decisions service are already running, start only `.venv/bin/python -m service.search.dev`. The material service listens on 8790. The standalone local demo starts its own service on 8791. The isolated test suite uses 8792 and skips neural inference unless requested.

```sh
HOOT_TEST_EMBEDDINGS=1 .venv/bin/python -m pytest -q tests
HOOT_TEST_EMBEDDINGS=1 HOOT_BENCH_MEMORY=1 scripts/dev.sh --check
```

The second command writes warm search measurements to `build/search-timing.json`. Its synthetic speech test uses cached models and no real microphone. Sampled RSS includes the Tauri host, its Python engine and newly launched WebKit helpers. It excludes the backend. Running the backend on the same computer still uses its memory.

## Hosted deployment

Use a private runtime with Python 3.12, Tesseract and the backend dependencies. Provision the verified model as the service user. Set HOOT_FIREBASE_PROJECT, HOOT_MATERIAL_BUCKET and HOOT_INDEX_DB (on a persistent, encrypted volume). Use a least-privilege workload identity for Firebase Admin. Remove emulator environment variables. Set HOOT_WARM_INDEX=1 for startup warmup. Run one worker behind an authenticated HTTPS ingress with request size and rate limits. Do not log bodies or credentials.

```sh
python -m uvicorn service.search.app:app --host 0.0.0.0 --port 8080 --workers 1 --no-access-log
```

Set HOOT_MATERIALS_URL to the HTTPS origin on the production client. Production sign-in still needs real Firebase federation. The development identity simulator is not a production identity provider. Apply and test access rules in staging before deployment. The server should have a separate resource boundary for parsing untrusted documents. Add malware scanning, load testing and operational monitoring before public enrollment.

This design targets a single persistent host. For horizontal scaling, use a durable work queue and a shared transactional catalog and vector database, with per-owner filtering on every read. Do not put independent SQLite replicas behind a load balancer.

## Measurements on the development Mac

The client sent authenticated HTTP requests to the separate local service. The fixture was a two-page PDF with one text page and one picture. The test discarded the first request of each type, then sampled eleven warm calls. The median and maximum are milliseconds. These small-corpus numbers measure the API, including local Firebase emulators. They exclude tutor generation.

| Request | Median | Maximum |
| --- | ---: | ---: |
| Keyword | 2.7 | 4.1 |
| Vector | 32.4 | 39.5 |
| Vector and first page preview | 42.5 | 56.6 |

For a planning estimate, assume one reused TLS connection, 50 ms network round trip, 10–40 ms for remote authorization and metadata, and backend compute similar to the test machine. This gives roughly 63–93 ms for keywords and 92–122 ms for a text-only vector result. For a 24 KB preview at 10 Mbps, allow another 19 ms of transfer plus a storage read. A 10–40 ms storage read would bring the preview estimate to 132–192 ms. This is a budget, not a cloud benchmark. Cold starts, queueing, larger previews and CPU-only inference can add more. Each subsequent page uses another request. The local tutor can also need an additional model turn to process the results.

The Mac test app peaked at 1,646,304 KiB (1.69 GB decimal) sampled aggregate RSS during the native demo with the local speech models and a PDF excerpt. The backend was a separate process. This is a sample from one machine, not an upper bound. The staged speech runtime measured 950,681,433 bytes before the desktop shell and cached speech models. Its checks rejected transformer packages and backend model code.

## Why keep both tools

For a known name, equation term or citation, start with keyword search. For a diagram, paraphrase or concept, start with vector search. The synthetic visual test used a page with only a blue circle. A text query for a blue disk located that page through embeddings. An exact text index has no corresponding words on that page. This justifies keeping semantic retrieval available without paying its cost on every request. Measure hit rate and answer quality on representative class materials before tuning ranking.

The class is selected by application code. Both search schemas accept `query` and a nullable `offset`. A null offset starts the first page. Hoot can use `next_offset` or jump farther down the ranking. Neither user IDs nor class IDs are model arguments.

See [Google's EmbeddingGemma 2 developer guide](https://developers.googleblog.com/en/embeddinggemma-2-the-developer-guide/), [Firebase ID token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens) and [Firestore server access](https://firebase.google.com/docs/firestore/security/get-started).
