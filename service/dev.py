"""Run a second, isolated Firebase suite and the real image route with a fake upstream."""

import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import ProxyHandler, build_opener

from engine.materials.firebase import AUTH, PROJECT
from engine.providers.demo import PORT
from service.search.dev import PORT as SEARCH_PORT
from engine.settings import CHECK, LOCAL_DEV, PORT_OFFSET

ROOT = Path.cwd()
WORK = ROOT / ("build/check" if CHECK else "build/local")
APP = ROOT / "build" / ("HootorialCheck.app" if CHECK else "HootorialLocal.app") / "Contents/MacOS/Hootorial"


def suite(check):
    # Separate project directory, emulator hub and ports, even if the live suite is open.
    WORK.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = json.loads(Path("firebase/firebase.json").read_text())
    ports = [PORT, SEARCH_PORT]
    for settings in config["emulators"].values():
        if isinstance(settings, dict):
            for key in ("port", "websocketPort"):
                if key in settings:
                    settings[key] += PORT_OFFSET
                    ports.append(settings[key])
    for port in ports:
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                sys.exit(f"Local development port {port} is busy. Quit the other local demo first.")
    for name in ("firestore.rules", "storage.rules"):
        shutil.copyfile(Path("firebase") / name, WORK / name)
    (WORK / "firebase.json").write_text(json.dumps(config))
    args = ["firebase", "emulators:exec", "--project", PROJECT, "--only", "auth,firestore,storage"]
    if not check:
        if (WORK / "state/firebase-export-metadata.json").exists():
            args.append("--import=state")
        args.append("--export-on-exit=state")
    args.append("cd ../.. && .venv/bin/python -m service.dev " + ("test" if check else "open"))
    # Firebase uses TMPDIR to find its hub. Never discover the other suite's hub.
    env = dict(os.environ, TMPDIR=str(WORK) + "/", CI="true", FIREBASE_CLI_DISABLE_USAGE="true")
    return subprocess.call(args, cwd=WORK, env=env)


def processes():
    data = subprocess.check_output(["ps","-Ao","pid=,ppid=,rss=,comm="],text=True)
    return {int(pid):(int(parent),int(rss),Path(exe).name)
            for pid,parent,rss,exe in (row.split(None,3) for row in data.splitlines() if len(row.split(None,3))==4)}


def run_app(home, check):
    home.mkdir(exist_ok=True, mode=0o700)
    cache = home / ".cache"
    cache.mkdir(exist_ok=True)
    models = Path.home() / ".cache/hootorial"
    if models.is_dir() and not (cache / "hootorial").is_symlink():
        (cache / "hootorial").symlink_to(models)
    env = dict(os.environ, HOME=str(home))
    if not check:
        print("Local demo ready. Quit Hootorial to save test accounts and stop the emulators.", flush=True)
        return subprocess.call([APP], env=env)
    env["HOOT_TEST_EMULATORS"] = "1"
    subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_materials_emulator.py",
                    "tests/test_local_dev.py", "tests/test_material_api.py", "tests/test_decisions_service.py"], env=env, check=True)
    script = ROOT / "tests/webview/local.js"
    measure = os.getenv("HOOT_BENCH_MEMORY") == "1"
    prior, clients, peak = {}, {}, 0
    if measure:
        bench = home/"bench.js"
        bench.write_text(script.with_name("measure.js").read_text() + "\n" + script.read_text())
        script = bench
        prior = processes()
    env["HOOT_EVAL"] = str(script)
    with tempfile.TemporaryFile() as log, subprocess.Popen([APP], env=env, stderr=log) as app:
        try:
            logged = 0
            lines = []
            # A covered WebKit window can throttle test timers to one tick per
            # second. Give the same two-minute budget to both native runs.
            for _ in range(480):
                time.sleep(.25)
                lines = os.pread(log.fileno(), 65536, 0).splitlines()
                for line in lines[logged:]:
                    if line.startswith(b"STEP "):
                        print(line.decode(errors="replace"),flush=True)
                logged=len(lines)
                if measure:
                    clients = {pid:(name,rss) for pid,(parent,rss,name) in processes().items()
                               if pid==app.pid or parent==app.pid or (pid not in prior and name.startswith("com.apple.WebKit."))}
                    peak = max(peak,sum(rss for name,rss in clients.values()))
                if b"DONE local demo" in lines:
                    if measure:
                        assert b"STEP speech loaded" in lines
                        print("Sampled desktop peak RSS (KiB)",peak,"last sample",clients,flush=True)
                    print("Native local demo passed.", flush=True)
                    return 0
                if app.poll() is not None or any(s.startswith(b"FAIL ") for s in lines):
                    break
            for line in lines:
                if line.startswith((b"FAIL ", b"STEP ")):
                    print(line.decode(errors="replace"))
            sys.exit("Native local demo failed.")
        finally:
            app.terminate()


def launch(check):
    if os.getenv("FIREBASE_AUTH_EMULATOR_HOST") != f"127.0.0.1:{AUTH}":
        sys.exit("Missing isolated Firebase suite.")
    with subprocess.Popen([sys.executable, "-m", "service.search.dev"]) as search, \
            subprocess.Popen([sys.executable, "-m", "uvicorn", "service.demo:app", "--host", "127.0.0.1",
                           "--port", str(PORT), "--no-access-log"]) as server:
        try:
            http = build_opener(ProxyHandler({}))
            for _ in range(100):
                if server.poll() is not None:
                    sys.exit("The local image service stopped.")
                try:
                    with http.open(f"http://127.0.0.1:{PORT}/health", timeout=1) as response:
                        if json.load(response) == {"mode": "demo"}:
                            with http.open(f"http://127.0.0.1:{SEARCH_PORT}/health", timeout=1) as ready:
                                if json.load(ready)=={"service":"materials"}:
                                    break
                except OSError:
                    time.sleep(.1)
            else:
                sys.exit("The local image service did not start.")
            if check:
                with tempfile.TemporaryDirectory(dir=WORK) as home:
                    return run_app(Path(home), True)
            return run_app(WORK / "profile", False)
        finally:
            server.terminate()
            search.terminate()


if __name__ == "__main__":
    if not LOCAL_DEV:
        sys.exit("Use scripts/dev.sh.")
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(launch(action == "test") if action in ("open", "test") else suite(action == "--check"))
