"""Fetch only model data. Check all files again on the next launch."""
import hashlib
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..settings import LOCAL_DEV
from urllib.request import Request, urlopen

KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
FIRE = ("https://huggingface.co/FireRedTeam/FireRedVAD/resolve/"
        "3ffcd1a5a7315fd049e1826736677b37a9ca6043/Stream-VAD")
ROOT = Path.home() / ".cache" / "hootorial" / "speech"


@dataclass(frozen=True)
class Asset:
    file: Path
    url: str
    size: int
    check: str  # SHA-256 or Moonshine CRC32C

    def valid(self, path):
        if not path.is_file() or path.stat().st_size != self.size:
            return False
        if len(self.check) == 8:
            from moonshine_voice.download_file import crc32c_file
            return crc32c_file(path) == self.check
        if self.check:
            with path.open("rb") as source:
                return hashlib.file_digest(source, "sha256").hexdigest() == self.check
        # The small Kaldi CMVN table has no published hash. Pin its commit
        # and bind the cached copy to its first download.
        stamp = self.file.with_suffix(".sha256")
        return stamp.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == stamp.read_text()

    def prepare(self, progress):
        if self.valid(self.file):
            progress(self.size)
            return
        if LOCAL_DEV:
            raise FileNotFoundError("The local demo needs cached models.")
        self.file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.file.parent) as temp:
            path = Path(temp) / self.file.name
            # The Moonshine host refuses the default urllib agent.
            source = Request(self.url, headers={"User-Agent": "Hootorial/0.1"})
            with urlopen(source, timeout=30) as response, path.open("wb") as stream:
                while block := response.read(256 * 1024):
                    if stream.tell() + len(block) > self.size:
                        raise ValueError("Unexpected download size")
                    stream.write(block)
                    progress(len(block))
            if not self.check and path.stat().st_size == self.size:
                self.file.with_suffix(".sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest())
            if not self.valid(path):
                raise ValueError("Model verification failed")
            os.replace(path, self.file)


def manifest(size, detector):
    from moonshine_voice import string_to_model_arch
    from moonshine_voice.moonshine_api import moonshine_get_stt_dependencies_string

    arch = string_to_model_arch(size + "-streaming")
    data = moonshine_get_stt_dependencies_string("en", {"model_arch": int(arch)})
    for entry in json.loads(data)["groups"][0]["files"]:
        name = entry["name"]
        if (entry["checksum_type"] != "crc32c" or Path(name).name != name
                or not entry["url"].startswith("https://download.moonshine.ai/")):
            raise ValueError("Unknown Moonshine catalog")
        yield Asset(ROOT / size / name, entry["url"], entry["size"], entry["checksum"])
    for name, length, digest in (
        ("kokoro-v1.0.onnx", 325532387, "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5"),
        ("voices-v1.0.bin", 28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
    ):
        yield Asset(ROOT / name, f"{KOKORO}/{name}", length, digest)
    if detector == "firered":
        yield Asset(ROOT / "firered/cmvn.ark", FIRE + "/cmvn.ark", 1311, "")
        yield Asset(ROOT / "firered/model.pth.tar", FIRE + "/model.pth.tar", 2283513,
                    "ec88a8ae8ac5f004cdbd20c1eac4a9e9d12067c3d51ac5b141afa1f921fb59c9")


def missing_bytes(size, detector):
    """Check the shared cache without starting a model or a download."""
    return sum(item.size for item in manifest(size, detector) if not item.valid(item.file))


def prepare(size, detector, report):
    files = list(manifest(size, detector))
    total = sum(item.size for item in files)
    last = done = 0

    def progress(count):
        nonlocal done, last
        done += count
        if done - last >= 2_000_000 or done == total:
            report(done, total)
            last = done

    report(0, total)
    for asset in files:
        asset.prepare(progress)
