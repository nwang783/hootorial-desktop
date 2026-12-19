# Desktop source release

## What to publish

Create a new repository with this desktop folder as its root. Start from a reviewed source snapshot. Include the webview, native host, Python engine, local demo services, emulator rules, tests, scripts and documentation. Keep the parent repository and its history private. The demo needs the service implementations. The Mac bundle excludes those processes and the embedding model.

The [architecture map](architecture.md) shows each module and the main data paths. The first practical milestone is a contributor who can run the local demo on a clean Mac without credentials.

## Highest return for the first release

| Order | Work | Why it matters | Exit check |
| --- | --- | --- | --- |
| 1 | Review the source snapshot, artwork, brand assets, fonts, native packages and model downloads. | Each third-party component has its own terms. | Record the origin, license and required notices for each component. |
| 2 | Verify the clean checkout on another Mac. Keep the desktop check workflow enabled at the new repository root. | Prevents hidden dependencies on a developer's Python installation, cached models, files or credentials. | Follow [Contributing](../CONTRIBUTING.md) from an empty profile. Complete sign-in with a dummy account and a full demo lesson. |
| 3 | Keep the public demo independent of live services. Document a private security reporting channel before opening issues. | Contributors need a repeatable, low-risk path. | The demo works without a live account. No test requires a real key, student image or transcript. |
| 4 | Add runtime validation for the most important bridge messages and a contract test for each. | Pyright and TypeScript check their own languages. The pipe carries JSON at runtime. | A bad capture ID or incomplete message is rejected without losing the lesson or forwarding data. |

## Dependency decisions

The [Apache License, Version 2.0](../LICENSE) covers Hootorial's original code. Start with the [third-party licenses](../THIRD_PARTY.md). Check PyMuPDF in both Mac builds and the materials service. If you replace it, test the camera filter and document preview together.

| Surface | Files to review |
| --- | --- |
| Bundled assets | `web/public/aegean.webp`, `chatgpt.svg`, `owl.svg`, and `src-tauri/icons/` |
| Native libraries, JS and fonts | `src-tauri/Cargo.lock`, `web/package-lock.json` and KaTeX font assets |
| Packaged Python code | `scripts/requirements.txt`, `engine/speech/requirements.txt` and the wheel files selected by `scripts/package-runtime.py` |
| Downloaded weights | Speech catalog in `engine/speech/assets.py` and embedding model in `service/search/install.py` |
| External tools and services | LibreOffice, the Firebase emulators, and [live provider access](providers.md) |

The source snapshot excludes downloaded model weights.

## Before distribution to students

* Replace development sign-in with production account verification. Test account and class isolation against staging rules. Keep provider credentials out of client resources and move persistent device tokens to Keychain.
* Isolate document processing and set operational limits for uploads, storage, model traffic and retention. Review provider eligibility and the data sent by each live mode.
* Test Mac signing, notarization, upgrades and uninstall on a second machine. Exercise actual camera, microphone and screen-sharing permission denial and revocation.
* Check both Python runtime variants. Confirm that the bundle contains no hosted service, model weights, test profiles or credentials.

## Snapshot review

The ignore rules are a convenience. Review the final archive independently. Omit `HANDOFF.md`, developer-only notes, `.env` files, account exports, SQLite files, local emulator state, caches, logs, generated screenshots, dependency directories and build output. Check the candidate files for credentials and private data before publishing. If retaining Git history, review every exported revision as well.

The standalone [check workflow](../.github/workflows/check.yml) runs type checks, synthetic tests and a debug build. It does not publish source, upload artifacts or deploy services. The native WebKit smoke test and real-device checks remain separate.
