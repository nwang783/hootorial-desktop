# Local session

The desktop process creates one `Session` for each lesson. Call `handle(event)` on
the event loop and call `tick()` twice each second. Call `close()` before changing
accounts or starting another lesson. Pass a monotonic clock for repeatable tests.

## Turn order

- The paper view supplies a sample every three seconds in Watching mode. The
  session checks the source ID, sharing mode and consent before processing it.
- Local comparisons, Decisions and tutor reviews have separate queues. Only
  one tutor turn can update the notebook. The session assigns an image ID at
  capture, so a slow result keeps its position in the history.
- Decisions checks settled soft ink or blur once. Camera motion can trigger a
  check every six seconds. A partly readable frame may support a scratchpad
  correction. Only a clear verdict can promote it to the stable reference.
  New work invalidates the check.
- An explicit question uses its own capture. It interrupts playback and can
  satisfy an outstanding review of the same image. The tutor can check older
  work silently. Only the current observation can receive a paper mark.
- An unfinished voice transcript can use a standalone silent wait.
  Typed questions and submitted activities require answers. Empty replies and tool-only
  updates can use one text-only answer within the existing four-request budget.
  A transport failure still requires manual retry.
- The tutor can call `take_screenshot` once while answering a direct question.
  Only the active shared preview can respond. The response must match the request
  and source IDs within three seconds. The tool reports a captured observation ID
  with a quality estimate, or a failure reason such as `track_muted`, `invalid_image`
  or `delivery_timeout`. The app never starts a device for the tutor.
- Direct questions and refreshes use the latest valid image, even if a local
  heuristic flags possible obstruction, blur or low light. An uncertain frame
  cannot receive marks or replace the stable reference for automatic checks.
  An older clear checkpoint is never a substitute for a failed capture.
- A microphone detection holds playback. Only an accepted question replaces the
  current answer. Each question has an ID and a terminal event, including silent
  results and cancellations. Background checks have a separate progress state.
- On a readable step, paper feedback moves from idle to reviewing. The tutor
  checks the work now. It can stay silent or return one `correct_step` action
  with the original problem, preceding steps, a marked term and a question.
  The app builds and validates the drawing locally. No grace timer or second
  model verdict is required. Malformed or text-only corrections get one repair.
- A ready correction delivers the drawing and question together. During speech
  or a pending camera comparison it can be held. A confirmed unchanged frame
  preserves the step identity. Changed work, a new question, pause, timeout or
  source replacement invalidates pending feedback. A repeated correction for
  the same line is suppressed. An idle offer keeps its separate timer.
- At two minutes of inactivity the session stops automatic calls. A local change
  can resume them. At five minutes the desk pauses and requires explicit resume.
  The app warns at 14 minutes and clears the lesson at 15 minutes.

## Context and local data

The initial estimate reserves 2,200 tokens for instructions and tools. Each
new image adds an estimated 3,000 tokens. Reported usage adjusts the estimate.
The engine reserves space for output and stops new requests at 85 percent
or an earlier model limit. An admitted answer can finish. The desk stays
available for reading. To remove selected files and any copies in previous
turns, start a fresh lesson with the remaining files. A restart cannot recall
earlier provider requests.

Working history and captures stay in memory. Explicitly saving a chat retains the visible conversation and scratchpad revisions on this Mac. See the desktop README for resume behavior.
In local ChatGPT development, `last-session-counts.json` beside the chat database
contains the latest active lesson's aggregate counts for image filtering, step
checks and replies. The app overwrites the report. It contains no images, audio,
messages or tool arguments and stays separate from the remote report.

The engine reports numeric measurements and fixed session metadata at start,
about once a minute and at the end. Playback times come from client events.
The speech response interval starts when the client reports the end of a turn.
It does not measure the physical end of sound at the microphone.

## Local verification

From the desktop directory with the project dependencies installed, run
`python -m pytest -q tests/test_session*.py`. The tests use generated paper,
simulated provider responses, a controlled clock and the actual image comparison
and SVG validation code. They make no paid calls and use no real student data.
Live camera accuracy, voice latency, billing and provider access require
separate checks on the target device.

Run `HOOT_FUZZ_SEEDS=1400 .venv/bin/python -m pytest -q tests/test_paper_fuzz.py`
to exercise camera and speech events, late results, bad tool arguments and
session changes in different orders. A failure includes its reproducible seed.

## Reusable activities

The class tutor can call `create_artifact`, `search_artifacts` and `load_artifact`. Scratchpad blocks created with `write_artifact` remain temporary. The student controls deletion. Each class can store 200 templates of up to 24 KiB each in the local study database. Search matches titles, descriptions, types and visible HTML text. It returns six summaries at a time. Loading adds one template to the tutor context.

HTML runs in the existing sandboxed frame. A template declares one listener, `submit`, `discuss` or `none`. Only the host renders the tutor action. After the user clicks Submit, the host opens a one-shot MessageChannel to the displayed frame. It accepts up to 24 named field values within 3,500 serialized characters. The session verifies the active artifact ID and treats the values as untrusted data. A fresh attempt restores the original template. Timers and unsolicited frame messages cannot request a tutor reply.

Use `tests/test_artifacts.py` for storage and engine checks. The desktop check runs an isolated demo through creation, submission, feedback, reuse, preview and deletion. The browser preview uses a synthetic frame to test input, navigation, ignored messages and reduced motion.
