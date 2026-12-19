#!/bin/bash
# Local checks for the standalone desktop source. No live model calls or devices.
set -euo pipefail
cd "$(dirname "$0")/.."
unset OPENAI_API_KEY GOOGLE_APPLICATION_CREDENTIALS HOOT_TEST_EMULATORS HOOT_TEST_EMBEDDINGS HOOT_LOCAL_DEV HOOT_ENABLE_PLAN HOOT_CHECK HOOT_DECISIONS_KEY HOOT_DECISIONS_URL
export HF_HUB_OFFLINE=1
cargo fmt --manifest-path src-tauri/Cargo.toml --check
npm --prefix web run check:python
npm --prefix web run check
.venv/bin/python -m pytest -q tests
npm --prefix web test
