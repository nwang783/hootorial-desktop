"""Append-only Responses input, with a capture sequence for delayed classifications."""

from bisect import bisect_right
from dataclasses import dataclass
import json

from ..material_cost import IMAGE_TOKENS, MAX_IMAGES, material_tokens

PROMPT_AND_TOOLS = 2_200
LIMIT = 0.85


def message(text: str, images=()) -> dict:
    content = [{"type": "input_text", "text": text}]
    content.extend({"type": "input_image", "image_url": image, "detail": "high"} for image in images)
    return {"role": "user", "content": content}


def estimate(text: str) -> int:
    return 12 + len(text.encode("utf-8")) // 3


@dataclass
class View:
    id: str
    source: str
    order: int
    captured: float
    image: str
    pixels: int = 0
    blank: bool = False
    reviewed: bool = False
    completed: bool = False
    quality: str = "clear"


class History:
    def __init__(self, window: int, mode: str):
        self.window = window
        reserve = 128_000 if mode == "plan" else 8_192
        self.ceiling = min(window * LIMIT, window - reserve, 922_000)
        self.tokens = PROMPT_AND_TOOLS
        self.sequence = 0
        self._order: list[int] = []
        self.items: list[dict] = []
        self.checkpoints: dict[str, View] = {}
        self.materials: set[str] = set()
        self.pixels = self.images = 0

    @property
    def ratio(self):
        return min(1.0, self.tokens / self.window)

    def full(self, extra=0):
        return self.tokens + extra >= self.ceiling

    def next_order(self):
        self.sequence += 1
        return self.sequence

    def add(self, item: dict, *, cost: int | None = None, order: int | None = None):
        order = self.next_order() if order is None else order
        at = bisect_right(self._order, order)
        self._order.insert(at, order)
        self.items.insert(at, item)
        self.tokens += estimate(json.dumps(item, ensure_ascii=False)) if cost is None else cost

    def reconcile(self, usage: dict, predicted: int):
        # Charge concurrent additions even if this response started on an older prefix.
        actual = usage.get("input_tokens")
        if type(actual) is int and actual > 0:
            self.tokens = max(PROMPT_AND_TOOLS, self.tokens + actual - predicted)

    def include(self, materials: list[dict]) -> bool:
        additions = []
        ids = set()
        for item in materials:
            if item["id"] in ids:
                continue
            ids.add(item["id"])
            if item["id"] in self.materials:
                continue
            text = f'Student material: {item["name"]}\n{item["text"]}'
            images = item["images"]
            cost = max(item["tokens"], material_tokens(item["name"], item["text"], images))
            additions.append((message(text, images), cost, len(images)))
        if self.images + sum(count for _, _, count in additions) > MAX_IMAGES:
            return False
        if self.full(sum(cost for _, cost, _ in additions)):
            return False
        for entry, cost, images in additions:
            self.add(entry, cost=cost)
            self.images += images
        self.materials = ids
        return True

    def admit(self, view: View):
        if view.id in self.checkpoints:
            return False
        label = f"Historical checkpoint {view.id}. Current view is identified in the latest request."
        self.add(message(label, [view.image]), cost=estimate(label) + IMAGE_TOKENS, order=view.order)
        self.checkpoints[view.id] = view
        self.images += 1
        self.pixels += view.pixels
        return True
