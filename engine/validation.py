"""Small input contracts shared by class memory, uploads and search."""


class InvalidMaterial(ValueError):
    """A message safe to display in the materials panel."""


def clean(text: object, limit: int) -> str:
    if not isinstance(text, str) or not text.strip() or not text.strip().isprintable() or len(text.strip()) > limit:
        raise InvalidMaterial(f"Use one line of up to {limit} characters.")
    return " ".join(text.split())


def page_offset(offset: object) -> int:
    if type(offset) is not int or not 0 <= offset <= 100000:
        raise InvalidMaterial("Invalid search offset.")
    return offset
