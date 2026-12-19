"""Walk the desktop event API using generated paper and recorded tutor turns."""

import asyncio
import base64
from collections import deque
import json
import unittest

import pymupdf

from engine.session import Session


def paper(*lines):
    with pymupdf.open() as doc:
        page = doc.new_page(width=440, height=320)
        for index, line in enumerate(lines):
            page.insert_text((25, 35 + 35 * index), line, fontsize=20)
        data = page.get_pixmap().tobytes("png")
    return "data:image/png;base64," + base64.b64encode(data).decode()


def call(key, name, **args):
    return {"id": key, "name": name, "args": args}


def reply(*calls, text="", **usage):
    return {"text": text, "calls": list(calls), "usage": usage}


def step(progress="completed_step", **kwargs):
    return {"visibility": "clear", "activity": "paused", "progress": progress,
            "problem": "same", "meaningful": .99, "checkpoint": .9, **kwargs}


class Recorded:
    window = 1_050_000
    model = "gpt-6.2-sol"

    def __init__(self):
        self.images, self.requests = [], []
        self.decisions, self.replies = deque(), deque()

    async def decide(self, previous, current):
        self.images.append((previous, current))
        result = self.decisions.popleft()
        if isinstance(result, Exception):
            raise result
        return result

    async def review(self, history, suffix, *, on_phrase, on_tool=None, mode="automatic"):
        self.requests.append((history, json.loads(suffix)))
        response = self.replies.popleft()
        if callable(response):
            return await response(on_phrase)
        return response


INITIAL = "3(x + 2) = 21"
MISTAKE = "3x + 2 = 21"
OPEN = call("start", "update_problem", problem_id="distribution", description=INITIAL)
WAIT = call("hold", "wait")


class Lesson(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 0
        self.provider = Recorded()
        self.events = []
        self.session = Session(emit=self.events.append, provider=self.provider, clock=lambda: self.now)
        self.addCleanup(self.session.close)

    def start(self, **options):
        self.send("start", **{"mode": "developer", "watching": True, "consent": True, **options})
        self.send("source", source="camera")

    def send(self, event, **kwargs):
        self.session.handle({"type": event, **kwargs})

    def advance(self, seconds):
        self.now += seconds
        self.session.tick()

    def results(self, event):
        return [item for item in self.events if item["type"] == event]

    def sample(self, *lines):
        self.send("sample", source="camera", image=paper(*lines))

    async def drain(self):
        async with asyncio.timeout(3):
            while self.session.queue.jobs:
                await asyncio.wait(list(self.session.queue.jobs.values()))
                await asyncio.sleep(0)
