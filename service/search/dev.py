"""Same material API, bound only to loopback Firebase emulators."""
import os
from pathlib import Path
import sys

from engine.materials.firebase import AUTH, STORE, FILES, PROJECT
from engine.settings import LOCAL_DEV, CHECK

PORT = 8792 if CHECK else 8791 if LOCAL_DEV else 8790
PROFILE = "check" if CHECK else "local" if LOCAL_DEV else "chatgpt"


def environment():
    folder = Path.cwd() / "build" / PROFILE / "backend"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    local_office = Path.cwd() / "build" / "soffice"
    return dict(PATH=os.environ["PATH"], HOME=str(Path.home()), HOOT_FIREBASE_PROJECT=PROJECT,
                HOOT_SOFFICE=os.getenv("HOOT_SOFFICE", str(local_office)),
                HOOT_MATERIALS_DEV="1", HOOT_CHECK="1" if CHECK and not os.getenv("HOOT_TEST_EMBEDDINGS") else "0",
                HOOT_INDEX_DB=str(folder / "search.sqlite3"),
                HOOT_MATERIAL_BUCKET=PROJECT+".appspot.com",
                FIREBASE_AUTH_EMULATOR_HOST=f"127.0.0.1:{AUTH}",
                FIRESTORE_EMULATOR_HOST=f"127.0.0.1:{STORE}",
                STORAGE_EMULATOR_HOST=f"http://127.0.0.1:{FILES}",
                PYMUPDF_SUGGEST_LAYOUT_ANALYZER="0")


if __name__ == "__main__":
    os.execve(sys.executable,[sys.executable,"-m","uvicorn","service.search.app:app",
              "--host","127.0.0.1","--port",str(PORT),"--no-access-log"],environment())
