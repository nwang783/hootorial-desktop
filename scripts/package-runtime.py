#!/usr/bin/env python3
"""Stage a relocatable Python runtime for either host."""

import argparse
from importlib import metadata
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.base_prefix)
SITE = Path(sysconfig.get_path("purelib"))
PACKAGES = """
    pymupdf fitz numpy httpx httpcore h11 idna certifi anyio sniffio typing_extensions.py
    jwt cryptography cffi pycparser _cffi_backend.cpython-312-darwin.so
""".split()
EXCLUDE = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "test", ".DS_Store", "*.pth",
                                 "mupdf-devel", "layout", "ensurepip", "idlelib", "tkinter",
                                 "_tkinter.*", "site-packages", "config-3.12-*", "direct_url.json")


def copy(source: Path, target: Path):
    if source.is_dir():
        shutil.copytree(source, target, ignore=EXCLUDE, copy_function=shutil.copyfile)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def add_speech(site: Path):
    """Follow the selected extras. Copy only files listed by their installed wheels."""
    from packaging.requirements import Requirement

    manifest = (ROOT / "engine/speech/requirements.txt").read_text().splitlines()
    pending = [Requirement(line) for line in manifest if line and not line.startswith("#")]
    seen = set()
    while pending:
        req = pending.pop()
        dist = metadata.distribution(req.name)
        if dist.version not in req.specifier:
            raise SystemExit(f"Install {req} for the speech build.")
        key = (dist.name, frozenset(req.extras))
        if key in seen:
            continue
        seen.add(key)
        for dep in map(Requirement, dist.requires or []):
            if not dep.marker or any(dep.marker.evaluate({"extra": e}) for e in {"", *req.extras}):
                pending.append(dep)
        for path in dist.files or []:
            if ".." in path.parts or path.is_absolute() or "__pycache__" in path.parts:
                continue
            if path.name == "direct_url.json" or path.suffix in {".pyc", ".pth"}:
                continue
            source = SITE / path
            if source.is_file() and not (site / path).exists():
                copy(source, site / path)


def stage(destination: Path, speech: bool):
    if sys.version_info[:2] != (3, 12) or sys.platform != "darwin":
        raise SystemExit("Use a macOS Python 3.12 virtual environment.")
    if speech:
        for package in ("packaging", "pipecat-ai", "moonshine-voice", "fireredvad", "torch"):
            try:
                metadata.version(package)
            except metadata.PackageNotFoundError:
                raise SystemExit(f"Missing {package}. Install the speech dependencies in docs/build.md.") from None
    if destination.exists():
        if destination.is_symlink() or not (destination / ".packaged").is_file():
            raise SystemExit("Use a new destination or a previous runtime build.")
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    (destination / ".packaged").touch()
    python = destination / "bin/python3.12"
    copy(PYTHON / "bin/python3.12", python)
    python.chmod(0o755)
    standard = destination / "lib/python3.12"
    copy(PYTHON / "lib/python3.12", standard)
    site = standard / "site-packages"
    for name in PACKAGES:
        copy(SITE / name, site / name)
        dist = {"jwt": "pyjwt"}.get(name, name.removesuffix(".py"))
        for info in SITE.glob(f"{dist}-*.dist-info"):
            copy(info, site / info.name)
    if speech:
        add_speech(site)
    for source in (ROOT / "engine").rglob("*.py"):
        copy(source, destination / source.relative_to(ROOT))

    command = [python, "-IB", ROOT / "scripts/check-runtime.py"]
    if speech:
        command.append("--pipecat")
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": "/usr/bin:/bin", "HOME": home, "HF_HUB_OFFLINE": "1",
               "PYMUPDF_SUGGEST_LAYOUT_ANALYZER": "0"}
        subprocess.run(command, cwd=destination, env=env, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, nargs="?", default=ROOT / "build/runtime")
    parser.add_argument("--pipecat", action="store_true")
    args = parser.parse_args()
    stage(args.destination.absolute(), args.pipecat)
