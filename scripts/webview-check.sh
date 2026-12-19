#!/bin/bash
# Run one tests/webview script inside the real Tauri webview of a development build.
# The script reports through the debug-only log frame. Build the release app first.
#   scripts/webview-check.sh tests/webview/sandbox.js
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f "${1:-}" && -d build/Hootorial.app ]] || { echo "Usage: scripts/webview-check.sh tests/webview/<check>.js" >&2; exit 1; }
export CARGO_PROFILE_DEV_DEBUG=0 MACOSX_DEPLOYMENT_TARGET=14.0 CARGO_TARGET_DIR="$PWD/src-tauri/target"
cargo build --manifest-path src-tauri/Cargo.toml
dev=build/HootorialDev.app
rm -rf "$dev"
cp -cR build/Hootorial.app "$dev"
cp "$CARGO_TARGET_DIR/debug/hootorial" "$dev/Contents/MacOS/Hootorial"
codesign --force --sign - --timestamp=none "$dev" 2>/dev/null
profile=$(mktemp -d)
log="$profile/check.log"
mkdir -p "$profile/.cache"
ln -s "$HOME/.cache/hootorial" "$profile/.cache/hootorial"
unset HOOT_LOCAL_DEV HOOT_ENABLE_PLAN HOOT_DECISIONS_KEY HOOT_DECISIONS_URL OPENAI_API_KEY
HOME="$profile" HOOT_EVAL="$PWD/$1" "$dev/Contents/MacOS/Hootorial" 2> "$log" &
app=$!
trap 'kill $app 2>/dev/null || true; rm -rf "$profile"' EXIT
for _ in $(seq 1 90); do sleep 1; grep -q '^DONE' "$log" && break; done
cat "$log"
grep -q '^DONE' "$log"
