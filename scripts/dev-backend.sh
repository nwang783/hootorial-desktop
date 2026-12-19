#!/bin/bash
# LIVE provider calls. For no-charge development use scripts/dev.sh.
# Local stand-in for the hosted backend: Firebase emulators for class accounts, and the
# image check service with the key in service/.env. Stop with Control-C. Accounts are kept
# in firebase/.state. Do not run a second copy.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -f service/.env ]] || { echo "Put OPENAI_API_KEY=... in service/.env (mode 600)." >&2; exit 1; }
python=${HOOT_PYTHON:-.venv/bin/python}
export PATH="/opt/homebrew/opt/openjdk@21/bin:/opt/homebrew/bin:$PATH"
export TMPDIR="$PWD/build/emulator-tmp"
mkdir -p "$TMPDIR"
(
  set -a; . service/.env; set +a
  export HOOT_SPEND_DB="$PWD/build/live-spend.sqlite3"
  FIREBASE_AUTH_EMULATOR_HOST=127.0.0.1:9112 exec "$python" -m uvicorn service.app:app \
    --host 127.0.0.1 --port 8787 --no-access-log
) &
service=$!
"$python" -m service.search.dev &
materials=$!
trap 'kill $service $materials 2>/dev/null' EXIT
cd firebase
state=""
[[ -d .state ]] && state="--import=.state"
firebase emulators:start --project demo-hootorial-desktop --only auth,firestore,storage \
  $state --export-on-exit=.state
