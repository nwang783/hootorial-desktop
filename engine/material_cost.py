"""Use the same local budget for selection and admission to tutor history."""
from base64 import b64decode
from math import ceil
from struct import error as StructError

from .vision.frames import dimensions

IMAGE_TOKENS = 3_000
MAX_IMAGES = 1_500


def _image_tokens(url):
    # Inspect the JPEG header only. Use a conservative patch estimate for the
    # smaller PDF previews and the original allowance for unknown formats.
    prefix = "data:image/jpeg;base64,"
    if url.startswith(prefix):
        try:
            mime, data = url[:len(prefix)+1024].split(",", 1)
            width, height = dimensions(b64decode(data, validate=True), mime)
            if width and height:
                patches = ceil(width / 32) * ceil(height / 32)
                return min(IMAGE_TOKENS, 32 + ceil(1.5 * patches))
        except (ValueError, StructError):
            pass
    return IMAGE_TOKENS


def material_tokens(name, text, images):
    return 32 + ceil((len(text.encode()) + len(name.encode())) / 3) + sum(map(_image_tokens, images))
