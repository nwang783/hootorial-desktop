# Hootorial desktop providers

The interface requires a test class account. Use [the local demo](../README.md) for simulated tutoring or the offline desk for notes. Use the offline desk or the fixture tests in `tests/` for a test without provider charges. A live lesson uses the internet. The Tauri app sends selected content from its local Python process to OpenAI.

| Operation | Input to OpenAI | Billing source |
| --- | --- | --- |
| Visual check in Watching mode | A changed color image and the previous stable image, if available | Developer API project for Decisions |
| Tutor in developer mode | Selected materials, session history, admitted images, tool results and the current request | Developer API project for Responses |
| Tutor in ChatGPT plan mode | The same lesson input | The connected student's eligible plan |

Camera review samples the shared view every three seconds. A local obstruction flag can come from a moving hand or shadow. During continuous motion, Decisions can check one nonblank camera frame every six seconds. A newly settled change can be checked sooner. A rejected stationary obstruction is held until the work changes. This additional check does not apply to photos and shared windows.

When context use is below 65%, the camera can send readable partial work for review even while the student writes. At higher usage, the standard review thresholds apply. A partly readable frame requires evidence of work to qualify. It can support a correction on the scratchpad but cannot receive an overlay. Dark, blank, invalid and unchanged frames stay out of this additional path. A delayed approval cannot restore a superseded camera frame.

When image checks are available, selecting a source starts background reviews. Stop sharing, pause or end the session to stop them. Without image checks, the tutor gets a fresh image only with a direct question. Audio stays on the device. Earlier shared images can remain in session history. Start a new session to clear that history.

## Developer setup

1. For one run, enter a development API key in the app. The local process keeps it until exit. Do not put a developer key in a distributed build.
2. Select developer mode. Check the selected files and sharing mode before you start.
3. Select a camera, window or photo to start automatic checks when available.

For local development, you can also use environment variables or a JSON object in `~/Library/Application Support/Hootorial/settings.json`. Only the file owner may read or write the file. Use mode `0600`. Use string values. Existing environment variables take priority over the file. Restart the app after a file change.

| Setting | Use |
| --- | --- |
| `OPENAI_API_KEY` | Developer tutor calls and, by default, Decisions |
| `HOOT_DECISIONS_KEY` | Optional separate developer project key for Decisions only |
| `HOOT_TUTOR_MODEL` | `gpt-6.3-astra` by default. Also supports `gpt-6.2-sol` and `gpt-6.1-sol`. |
| `HOOT_REASONING_EFFORT` | `low` by default. Also supports `medium`, `high`, `xhigh` and `max`. |
| `HOOT_MATERIALS_URL` | HTTPS materials service origin. The local launchers select their own loopback ports. |
| `HOOT_DECISIONS_URL` | Address of the Hootorial image check service. See below. |
| `HOOT_ENABLE_PLAN` | `"1"` enables the plan sign-in option for eligible local tests. The default is off. |

Open **Tutor settings** in New session to change the model, reasoning and speed for that session. Setup checks the selected account's model catalog before sending lesson content. [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra), [GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol) and [GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol) support images and tools. Each has a documented 1,050,000 token window, 922,000 maximum input and 128,000 maximum output. The API catalog can omit the window. The app uses these documented limits and applies any lower account window it receives. Setup cannot guarantee that a later request will succeed.

The developer route limits output to 8,192 tokens. The plan route reserves the full model output capacity. The local session also stops new requests at 85% of context. The provider rejects requests over 512 MB or 1,500 images before transmission. Read the [image limits](https://developers.openai.com/api/docs/guides/images-vision) before changing these checks.

## Tutor speed

Standard is the default. Selecting **Fast** requests [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode) for direct and background tutor requests. Developer mode sends `service_tier=fast`. Plan mode uses the Fast tier ID from the model catalog, usually `priority`. If the catalog explicitly lists no Fast option, setup asks for Standard. OpenAI can process the request at Standard speed. Session details show the last reported tier for a direct reply. It does not change reasoning effort, local speech or the image classifier. Availability depends on the model and account. The app does not retry on another billing source. Developer cost estimates use the tier returned at completion when available, including a downgrade to standard. Plan usage is never converted to API dollars. Select Fast again for each new session.

## Image checks that Hootorial pays for

A student with a ChatGPT plan has no API key. For Watching, the desktop app can send image checks to the Hootorial service in `service/app.py`. The service holds the Hootorial OpenAI key and the Decisions questions. The app sends the current image, the previous stable image and the Firebase ID token of the class account. It sends no ChatGPT token, text or file. The service keeps no image and logs no content.

The app uses the service only if all of these are true: `HOOT_DECISIONS_URL` is set, the student is signed in to a class account, and no local developer key is set. A guest cannot use Watching through the service. The address must use HTTPS. Plain HTTP is accepted only for `http://127.0.0.1:<port>`.

The service refuses a request with no valid token (401), an image that is not a JPEG, PNG or WebP data URL (400), and a student or a day that is over its limit (429). The default limits are $0.50 for each student and $10 in total for each UTC day. Set `HOOT_DECISIONS_USER_USD` and `HOOT_DECISIONS_TOTAL_USD` to change them. The live development launcher saves daily totals in `build/live-spend.sqlite3`. Direct server runs use memory unless HOOT_SPEND_DB is set. The service reserves $0.001 for each request and reconciles reported costs. Failed calls retain the reservation. See the [release checks](release.md).

Run it locally with the Firebase Auth emulator. Only the service process gets the key.

```sh
(cd firebase && firebase emulators:start --project demo-hootorial-desktop --only auth,firestore,storage)
# In another terminal from hootorial-desktop
OPENAI_API_KEY=... FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9112 \
  .venv/bin/python -m uvicorn service.app:app --host 127.0.0.1 --port 8787 --no-access-log
```

Then add `"HOOT_DECISIONS_URL": "http://127.0.0.1:8787"` to `settings.json`, restart the app and sign in to a test class account.

## Desktop login for development

**Hootorial ChatGPT.command** starts a separate profile in `build/chatgpt/profile`. Run the live emulator backend first. The desktop can use the existing backend on ports 9112, 8182, 9212 and 8787. This is the only launcher with live identity and plan support. Keep its profile if you want to reuse your sign-in.

1. Select **Continue with ChatGPT** to open the system browser. Hootorial checks the returned identity and scopes. It uses the verified subject and issued registration to select a local Firebase emulator account. Only the locally derived identifier goes to the emulator. Existing email classes stay separate.
2. Later launches restore the class account and any saved plan grant. If the grant expires or is revoked, reconnect through **Account → Tutor access**. **Disconnect** removes the stored plan token.
3. The email fallback uses the local Firebase emulator. Use test credentials. For real Google sign-in, supply an installed desktop OAuth client in the profile's owner-only `Library/Application Support/Hootorial/settings.json` file with string fields `HOOT_GOOGLE_CLIENT_ID` and `HOOT_GOOGLE_CLIENT_SECRET`. When configured, **Continue with Google** appears in the email dialog. Google login alone grants no access to ChatGPT.
4. All class identities here use emulator-only records. Production needs server-verified federation and account linking. Never trust a desktop assertion of identity on a production server.

## ChatGPT plan setup

1. Check [eligibility](https://developers.openai.com/siwc/token-sharing-open-source) and the [terms](https://openai.com/policies/sign-in-with-chatgpt-terms/). Leave the option off if eligibility is uncertain. A private or paid release needs a separate review. Check licensing, age, consent and commercial approval before distribution. Plan access through this integration must remain free.
2. Enable the local option. Select **Continue with ChatGPT**. The system browser opens the OpenAI sign-in page. Use your own account. Firebase sign-in is separate.
3. In [ChatGPT usage settings](https://chatgpt.com/settings/usage), turn off extra credit use for Hootorial. The Responses request cannot enforce this account setting. Check it before you permit plan use.
4. Choose **Start with ChatGPT** to use your plan. Sharing a source starts background reviews when image checks are available. The app never switches the tutor to developer billing after a plan error.
5. Use **Disconnect** to end access. If the app cannot confirm remote revocation, disconnect Hootorial in ChatGPT settings.

The [sign-in flow](https://developers.openai.com/siwc/token-sharing-open-source/sign-in) uses authorization code exchange, PKCE, a random state and nonce, and a temporary callback on `127.0.0.1`. The app verifies the issuer signature, audience, expiry, nonce and account binding. Only inference requires plan permission. Identity alone can open a class profile. The app keeps one ChatGPT registration per local profile. It saves an opaque installation ID, the issued client ID and hashed account identifiers in a private `registration.json` beside the settings file. Access tokens stay in memory. The app saves rotating refresh tokens in the owner-only credentials.json file for each personal account. Disconnect removes the saved token. The shared Google test account cannot connect a plan. A local sign-out alone cannot remove an app registration in ChatGPT.

The [plan route](https://developers.openai.com/siwc/token-sharing-open-source/preview-limitations) uses streamed Responses with storage disabled. It sends local history and seven functions in the `hoot` namespace. It uses no remote conversation, previous response ID, hosted file search or audio. The tutor sends SVG or LaTeX for live visuals. A tool call can take effect only after the stream completes. A revoked account or usage limit stops requests. A remote revocation takes effect locally when OpenAI reports it.

## Usage and verification

[Decisions](https://developers.openai.com/api/docs/guides/decisions) uses `gpt-6-luna`. Six questions share one request. A low checkpoint probability cannot cancel a completed step. The tutor checks the work.

The usage estimate uses [standard prices](https://developers.openai.com/api/docs/pricing) from 12 December 2026 and the default 30-minute [cache writes](https://developers.openai.com/api/docs/guides/prompt-caching). It subtracts cache reads and writes from total input before it applies each rate. It includes the long-context adjustment above 272,000 input tokens. Decisions output has no charge. Estimates exclude regional charges, discounts and tax. Missing billing counters leave the estimate unavailable. The app never converts student plan use to API dollars.

Run the provider tests from the desktop directory with `python -m pytest -q tests/test_provider*.py`. Use Python 3.12 with HTTPX and PyJWT with cryptography. These tests use generated keys, simulated browser results, local HTTP fixtures and synthetic streams. They do not verify live eligibility, browser authorization, price, handwriting accuracy or latency.
