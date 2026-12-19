# Contributing to Hootorial desktop

Start with the [architecture map](docs/architecture.md). Use an Apple Silicon Mac with macOS 15 or later for the full development environment. Install Apple Command Line Tools, Rust with Cargo and rustfmt, Node.js 24, npm and uv.

Submit original code under the [Apache License, Version 2.0](LICENSE). If you add third-party code or assets, include their origin, license and required notices in [THIRD_PARTY.md](THIRD_PARTY.md).

## First checkout

Run these commands in the folder containing this file.

```sh
uv venv --managed-python --python 3.12.15 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
uv pip check --python .venv/bin/python
npm --prefix web ci
(cd web && npx playwright install chromium)
scripts/check.sh
```

This installs the full development dependencies, including the libraries for speech and search. Model weights are separate. The default checks use synthetic inputs. They require no live provider key or physical camera.

## Check a change

| Change | Command |
| --- | --- |
| Python engine or service | `npm --prefix web run check:python` and `.venv/bin/python -m pytest -q tests` |
| Interface | `npm --prefix web run check` and `npm --prefix web run build` |
| Lesson timing or camera | `HOOT_FUZZ_SEEDS=1000 .venv/bin/python -m pytest -q tests/test_paper_fuzz.py tests/test_camera_review.py` |
| Desktop and emulator integration | `scripts/dev.sh --check` |
| Before a pull request | `scripts/check.sh` |

The native check needs Java 21, the Firebase CLI and LibreOffice for Office uploads. See [material setup](docs/material-search.md). Leave the test window visible during its run. See [build instructions](docs/build.md) for the app and [voice checks](docs/voice.md) for generated speech.

Keep a behavior change separate from a file move. Add a regression test that reproduces the problem. For a bridge change, update the TypeScript event, its Python or Swift producer and a fixture in the same change. Preserve account isolation and cancellation on pause, sign-out and source changes.

Use synthetic files and accounts in tests and issue reports. Do not include student work, real transcripts, tokens, private keys, emulator exports or local profiles. Report sensitive issues privately to the maintainers.

## Updating dependencies

Edit the relevant requirements input first. Refresh the development lock on Apple Silicon using the command at the top of `requirements-dev.txt`. Review the diff. The smaller packaging list in `scripts/requirements.txt` controls what goes into the base app. Commit the npm and Cargo lockfiles with dependency changes.
