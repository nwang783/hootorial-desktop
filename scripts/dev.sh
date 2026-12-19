#!/bin/bash
# Local by default. Only --chatgpt enables browser authorization.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:/opt/homebrew/opt/openjdk@21/bin:$PATH"
export CARGO_HOME="${CARGO_HOME:-$PWD/build/cargo}" MACOSX_DEPLOYMENT_TARGET=14.0 CARGO_PROFILE_DEV_DEBUG=0
unset HOOT_CHECK HOOT_EVAL HOOT_SPEND_DB HOOT_FIREBASE_PROJECT HOOT_DECISIONS_USER_USD HOOT_DECISIONS_TOTAL_USD OPENAI_API_KEY HOOT_DECISIONS_KEY HOOT_DECISIONS_URL HOOT_ENABLE_PLAN GOOGLE_APPLICATION_CREDENTIALS
[[ -x .venv/bin/python && -d web/node_modules ]] || { echo 'See docs/build.md for local setup.' >&2; exit 1; }
case "${1:-}" in
  "") name=Local; port=8788 ;;
  --check) name=Check; port=8789; export HOOT_CHECK=1 ;;
  --chatgpt) name=ChatGPT; port=0 ;;
  *) echo "Usage: scripts/dev.sh [--check|--chatgpt]" >&2; exit 1 ;;
esac
bundle="build/Hootorial$name.app/Contents"
if [[ $name == ChatGPT ]]; then
  if /usr/sbin/lsof -a -d txt -t "$PWD/$bundle/MacOS/Hootorial" >/dev/null 2>&1; then
    echo 'The ChatGPT build is already running.' >&2; exit 1
  fi
  for required in 9112 8182 9212 8787 8790; do
    /usr/sbin/lsof -nP -iTCP:$required -sTCP:LISTEN >/dev/null 2>&1 || {
      echo 'Start scripts/dev-backend.sh for live development.' >&2; exit 1;
    }
  done
elif /usr/sbin/lsof -nP -iTCP:$port -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $port is in use. Quit the other copy first." >&2
  exit 1
fi
if [[ ! -f web/dist/index.html || -n "$(find web/src web/public web/index.html web/package*.json web/vite.config.ts web/svelte.config.js -newer web/dist/index.html -print -quit)" ]]; then
  npm --prefix web run build
fi
cargo build --locked --manifest-path src-tauri/Cargo.toml
mkdir -p "$bundle/MacOS" "$bundle/Resources"
cp native/Info.plist "$bundle/"
/usr/libexec/PlistBuddy -c "Merge src-tauri/Info.plist" "$bundle/Info.plist"
plutil -replace CFBundleIdentifier -string com.hootorial."$name" "$bundle/Info.plist"
plutil -replace CFBundleDisplayName -string "Hootorial $name" "$bundle/Info.plist"
cp src-tauri/icons/icon.icns "$bundle/Resources/"
cp src-tauri/target/debug/hootorial "$bundle/MacOS/Hootorial"
codesign --force --sign - --timestamp=none "build/Hootorial$name.app"
if [[ $name == ChatGPT ]]; then
  profile="$PWD/build/chatgpt/profile"
  mkdir -p "$profile/.cache" "$HOME/.cache/hootorial"
  [[ -e "$profile/.cache/hootorial" ]] || ln -s "$HOME/.cache/hootorial" "$profile/.cache/hootorial"
  export HOOT_LOCAL_DEV=chatgpt HOME="$profile"
  exec "$bundle/MacOS/Hootorial"
fi
export HOOT_LOCAL_DEV=1
exec .venv/bin/python -m service.dev "$@"
