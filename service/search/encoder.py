"""One pinned offline text/vision encoder per backend process."""
from io import BytesIO
import os
from pathlib import Path
from threading import Lock

import numpy as np

REVISION = "f9972ac22e696a105c482202646979e33e4b5a1e"
ROOT = Path.home() / ".cache/hootorial-backend/embeddinggemma-2" / REVISION
MODEL = "embeddinggemma-2:" + REVISION
_lock = Lock()
_model = None


def installed() -> bool:
    return (ROOT / "model.safetensors").exists() and (ROOT / "tokenizer.json").exists()


def encode(text: str, image: bytes | None = None, *, query: bool = False) -> np.ndarray:
    global _model
    with _lock:
        if _model is None:
            if not installed():
                raise FileNotFoundError("EmbeddingGemma 2 is not installed.")
            os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                              PYTORCH_ENABLE_MPS_FALLBACK="1")
            import torch
            from sentence_transformers import SentenceTransformer
            device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
            if device == "cpu":
                torch.set_num_threads(min(4, os.cpu_count() or 1))
            _model = SentenceTransformer(
                str(ROOT), device=device, local_files_only=True,
                config_kwargs={"audio_config":None},
                model_kwargs={"dtype":torch.float16 if device != "cpu" else torch.float32})
        # Never interpret a literal media marker in student material as a file.
        text = text.replace("<|", "< |")
        if image:
            from PIL import Image
            with Image.open(BytesIO(image)) as pic:
                item = {"image":pic.convert("RGB"), "text":"<|image|> " + text}
            encoded = _model.encode([item], show_progress_bar=False)
        else:
            prompt = "SearchQuery" if query else "Document"
            encoded = _model.encode([text], show_progress_bar=False, prompt_name=prompt)
        vector = encoded[0].astype(np.float32)
        norm = np.linalg.norm(vector)
        if vector.shape != (768,) or not np.isfinite(norm) or norm == 0:
            raise ValueError("Invalid embedding")
        return vector / norm
