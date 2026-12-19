"""Page rendering, OCR and chunking. No storage or model access."""
from collections.abc import Callable, Iterator
from io import BytesIO
import sys

from engine.materials.convert import open_document, material_kind, plain_text, page_text
from engine.vision.frames import decode_lock


def picture(raw: bytes, kind: str, page: int) -> bytes:
    if kind == "pdf":
        import pymupdf
        with decode_lock, open_document(raw, kind) as doc:
            sheet = doc[page-1]
            scale = 960 / max(sheet.rect.width, sheet.rect.height, 1)
            return sheet.get_pixmap(matrix=pymupdf.Matrix(scale,scale),
                                    colorspace=pymupdf.csRGB).tobytes("jpeg", jpg_quality=85)
    from PIL import Image, ImageOps
    out = BytesIO()
    with Image.open(BytesIO(raw)) as pic:
        pic.thumbnail((960,960))
        rgb = ImageOps.exif_transpose(pic).convert("RGBA")
        canvas = Image.new("RGB",rgb.size,"white")
        canvas.paste(rgb,mask=rgb.getchannel("A"))
        canvas.save(out,"JPEG",quality=85)
    return out.getvalue()


def ocr(image: bytes) -> str:
    try:
        if sys.platform != "darwin":
            from PIL import Image
            import pytesseract
            with Image.open(BytesIO(image)) as page:
                return pytesseract.image_to_string(page,timeout=8).strip()
        # PyObjC discovers framework classes at runtime. Keep this lazy so the
        # Linux service and text-only searches do not load the Mac frameworks.
        from importlib import import_module
        from objc import autorelease_pool
        Vision = import_module("Vision")
        NSData = import_module("Foundation").NSData
        with autorelease_pool():
            req = Vision.VNRecognizeTextRequest.alloc().init()
            data = NSData.dataWithBytes_length_(image,len(image))
            handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data,{})
            ok, _ = handler.performRequests_error_([req],None)
            if ok:
                return " ".join(str(c.string()) for line in req.results() for c in line.topCandidates_(1))
    except Exception:
        pass  # An image can still be searched visually and by filename.
    return ""


def extract(raw: bytes, entry: dict, cancelled: Callable[[], bool]) -> Iterator[tuple[int, bool, str]]:
    kind = material_kind(entry["name"], raw)
    for page in range(1, max(entry["pages"],1)+1):
        if cancelled():
            return
        if kind in ("txt","md"):
            text = plain_text(raw)
        elif kind == "pdf":
            with decode_lock, open_document(raw,kind) as doc:
                text = page_text(doc[page-1])
        else:
            text = ""
        if not text:
            text = ocr(picture(raw,kind,page))
        text = " ".join(text.split())
        start = 0
        while True:
            yield page, start == 0 and kind not in ("md","txt"), text[start:start+1000]
            if start + 1000 >= len(text):
                break
            start += 900
