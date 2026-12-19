"""Read explicit local settings once, before the first provider status check."""

import json
import os
from pathlib import Path
import stat

# Only the debug Tauri launcher forwards this flag. Keep demo ports off the live test suite.
LOCAL_DEV = os.getenv("HOOT_LOCAL_DEV") == "1"
CHECK = LOCAL_DEV and os.getenv("HOOT_CHECK") == "1"
PORT_OFFSET = 20000 if CHECK else 10000 if LOCAL_DEV else 0

SETTINGS = Path.home() / "Library/Application Support/Hootorial/settings.json"
ALLOWED = {"HOOT_GOOGLE_CLIENT_ID", "HOOT_GOOGLE_CLIENT_SECRET", "OPENAI_API_KEY", "HOOT_DECISIONS_KEY", "HOOT_TUTOR_MODEL", "HOOT_REASONING_EFFORT", "HOOT_ENABLE_PLAN", "HOOT_DECISIONS_URL", "HOOT_MATERIALS_URL"}


def load_settings(path: Path = SETTINGS) -> str | None:
    """Reject unsafe files and the entire object if any entry is invalid."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as source:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                return "Only you can have access to settings.json. Set its file mode to 600."
            values = json.loads(source.read(16385)) if info.st_size <= 16384 else None
            if not isinstance(values, dict) or not values.keys() <= ALLOWED:
                raise ValueError
            for key, value in values.items():
                if not isinstance(value, str) or not value or not value.isprintable() or value != value.strip():
                    raise ValueError
                if key == "HOOT_ENABLE_PLAN" and value not in ("0", "1"):
                    raise ValueError
            for key, value in values.items():
                os.environ.setdefault(key, value)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, RecursionError):
        return "Cannot read settings.json. Check the file format and permissions."
    return None
