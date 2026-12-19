"""Install only data files from the pinned public Google model. No account required."""
import hashlib
from pathlib import Path
import httpx

MODEL = "google/embeddinggemma-2"
REVISION = "f9972ac22e696a105c482202646979e33e4b5a1e"
ROOT = Path.home() / ".cache/hootorial-backend/embeddinggemma-2" / REVISION


def install():
    with httpx.Client(follow_redirects=True, timeout=90) as client:
        files = client.get(f"https://huggingface.co/api/models/{MODEL}/revision/{REVISION}?blobs=true").raise_for_status().json()
        assert files["sha"] == REVISION
        for item in files["siblings"]:
            name = item["rfilename"]
            if not name.endswith((".json", ".jinja", ".safetensors", ".model")):
                continue
            path = ROOT / name
            if not path.resolve().is_relative_to(ROOT.resolve()):
                raise ValueError("Invalid file")
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(path.suffix + ".part")
            if not path.exists():
                offset = part.stat().st_size if part.exists() else 0
                print(name, item["size"], flush=True)
                with client.stream("GET", f"https://huggingface.co/{MODEL}/resolve/{REVISION}/{name}",
                                   headers={"Range": f"bytes={offset}-"} if offset else {}) as response:
                    if response.status_code not in (200, 206):
                        raise RuntimeError(f"Could not download {name} (HTTP {response.status_code})")
                    with part.open("ab" if response.status_code == 206 else "wb") as out:
                        for data in response.iter_bytes(1024*1024):
                            out.write(data)
            source = path if path.exists() else part
            lfs = item.get("lfs")
            digest = hashlib.sha256() if lfs else hashlib.sha1(f"blob {item['size']}\0".encode())
            with source.open("rb") as raw:
                while data := raw.read(1024 * 1024):
                    digest.update(data)
            if digest.hexdigest() != (lfs["sha256"] if lfs else item["blobId"]):
                source.unlink()
                raise ValueError(f"Checksum failed for {name}. Run the installer again.")
            if source == part:
                part.replace(path)
    print("Verified", ROOT)


if __name__ == "__main__":
    install()
