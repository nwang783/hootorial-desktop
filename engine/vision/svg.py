"""Static SVG for diagrams and paper marks. Return only the rebuilt XML."""

import re
from xml.etree import ElementTree as ET

SVG = "http://www.w3.org/2000/svg"
TAGS = {
    "g", "path", "rect", "circle", "ellipse", "line", "polygon", "polyline",
    "text", "tspan", "title", "desc",
}
LENGTHS = {
    "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "r", "rx", "ry", "dx", "dy",
    "width", "height", "font-size", "stroke-width", "stroke-dashoffset",
    "letter-spacing", "stroke-miterlimit", "opacity", "stroke-opacity", "fill-opacity",
}
WORDS = {
    "stroke-linecap", "stroke-linejoin", "fill-rule", "text-anchor", "font-weight",
    "font-style", "dominant-baseline", "alignment-baseline", "vector-effect",
    "font-family", "paint-order", "role", "aria-hidden", "preserveAspectRatio",
}
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
TRANSFORM = r"(?:\s*(?:translate|scale|rotate|skew[XY]|matrix)\([0-9eE.,+\s-]+\)[ ,]*){1,6}"
PAINT = r"#[a-fA-F0-9]{3,8}|[a-zA-Z]+|(?:rgba?|hsla?)\([\d%., +/-]+\)"


def _check_attribute(name: str, value: str) -> None:
    if name in {"d", "points", "viewBox", "stroke-dasharray"}:
        pattern = r"[MmLlHhVvZzCcSsQqTtAa0-9eE.,+\s-]+" if name == "d" else r"[0-9eE.,+\s-]+"
    elif name in LENGTHS:
        pattern = NUMBER + "(?:px|pt|em|%)?"
    elif name in WORDS:
        pattern = r"""[\w ,'"-]{1,160}"""
    elif name in {"stroke", "fill", "color"}:
        pattern = PAINT
    elif name == "transform":
        pattern = TRANSFORM
    elif name == "aria-label":
        pattern = r".{1,200}"
    else:
        raise ValueError("Use only static SVG drawing attributes.")
    if not re.fullmatch(pattern, value):
        raise ValueError("Use simple SVG numbers, colors and labels.")
    if name not in WORDS | {"aria-label", "stroke", "fill", "color"}:
        if any(abs(float(n)) > 100_000 for n in re.findall(NUMBER, value)):
            raise ValueError("Reduce the SVG coordinate range.")


def validate_svg(source: str, *, annotation: bool = False) -> str:
    """Allow bounded static shapes and text. Reject unknown features before rendering."""
    if not isinstance(source, str) or len(source) > (8_192 if annotation else 65_536):
        raise ValueError("Use a smaller SVG.")
    # Block entity declarations before parsing. Only built-in XML escapes are needed.
    if "\x00" in source or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", source, re.I):
        raise ValueError("Remove XML declarations for document types and entities.")
    try:
        root = ET.fromstring(source)
    except (ET.ParseError, ValueError) as error:
        raise ValueError("Use well-formed SVG.") from error
    box = root.get("viewBox", "").replace(",", " ").split()
    if len(box) != 4 or not all(re.fullmatch(NUMBER, n) for n in box) or not all(
        1e-3 <= float(n) <= 100_000 for n in box[2:]
    ):
        raise ValueError("Give the SVG a viewBox with a positive width and height.")

    nodes = 0
    letters = 0

    def check(element: ET.Element, depth: int) -> None:
        nonlocal nodes, letters
        nodes += 1
        if depth > 12 or nodes > (32 if annotation else 512):
            raise ValueError("Reduce the SVG node count or depth.")
        element.tag = element.tag.removeprefix(f"{{{SVG}}}")
        if (depth == 0 and element.tag != "svg") or (depth and element.tag not in TAGS):
            raise ValueError("Use static SVG shapes, groups and text only.")
        letters += len((element.text or "").strip()) + len((element.tail or "").strip())
        if letters > (120 if annotation else 8_192):
            raise ValueError("Use shorter SVG labels.")
        for name, value in element.items():
            _check_attribute(name, value.strip())
        for child in element:
            check(child, depth + 1)

    check(root, 0)
    root.set("xmlns", SVG)
    # Use the viewBox as the intrinsic size. The paper layer scales with the whole image.
    root.attrib.pop("width", None)
    root.attrib.pop("height", None)
    if annotation:
        root.set("preserveAspectRatio", "none")
    return ET.tostring(root, encoding="unicode")
