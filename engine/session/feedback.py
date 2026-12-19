"""Paper feedback follows an observed step, not the camera frame rate."""

from dataclasses import dataclass
from enum import Enum, auto
from html import escape
import re

from engine.vision import validate_svg
from .notebook import label


@dataclass(frozen=True)
class Correction:
    key: str
    svg: str
    question: str
    topic: str = ""

    @classmethod
    def build(cls, problem, steps, line, question, topic=""):
        """Build a complete drawing before touching the student's notebook."""
        if not isinstance(steps, list) or len(steps) > 3:
            raise ValueError("Include at most three intermediate lines.")
        rows = [label(row, 96) for row in (problem, *steps, line)]
        if any(len(row.splitlines()) != 1 for row in rows):
            raise ValueError("Keep each line separate.")
        rows = [" ".join(row.split()) for row in rows]
        marked = rows.pop()
        match = re.fullmatch(r"(.*?)\[\[(.+?)\]\](.*)", marked)
        if not match or marked.count("[[") != 1 or marked.count("]]") != 1:
            raise ValueError("Mark exactly one term with [[double brackets]].")
        left, term, right = match.groups()
        label(term, 48)
        rows.append(left + term + right)
        # Fixed-pitch math gives the ellipse the same geometry on each desktop.
        unit = 14.5
        width = max(260, 56 + unit * max(map(len, rows)))
        y = 38 + 50 * (len(rows) - 1)
        ink = "".join(f'<text x="28" y="{38 + i*50}">{escape(row)}</text>'
                      for i, row in enumerate(rows))
        cx = 28 + unit * (len(left) + len(term) / 2)
        svg = (f'<svg viewBox="0 0 {width} {y + 26}">'
               f'<g font-family="Menlo, monospace" font-size="24" fill="#223B3A">{ink}</g>'
               f'<ellipse cx="{cx}" cy="{y-8}" rx="{unit*len(term)/2+6}" ry="19" '
               'stroke="#994333" stroke-width="2" fill="none"/></svg>')
        key = (rows[0] + "|" + rows[-1]).replace(" ", "").replace("−", "-")
        return cls(key, validate_svg(svg), label(question, 280), label(topic,100) if topic else "")


class Phase(Enum):
    IDLE = auto()
    REVIEWING = auto()
    READY = auto()
    HELD = auto()
    SILENT = auto()
    DELIVERED = auto()


@dataclass
class PaperFeedback:
    phase: Phase = Phase.IDLE
    origin: str | None = None
    confirmed: str | None = None
    pending: Correction | None = None
    last_key: str = ""

    def reset(self, *, clear_history=False):
        self.phase = Phase.IDLE
        self.origin = self.confirmed = self.pending = None
        if clear_history:
            self.last_key = ""

    def observe(self, previous, view, info, review):
        # A new JPEG of the same work can arrive before the tutor finishes.
        # Preserve a pending correction only along a verified unchanged chain.
        if (previous and self.confirmed == previous.id and info["progress"] == "no_meaningful_change"
                and info["problem"] == "same" and info.get("activity") != "erasing"
                and info["visibility"] == "clear"):
            self.confirmed = view.id
            return False
        self.reset(clear_history=info["problem"] == "new_worksheet" or info["progress"] == "correction")
        if review:
            self.phase = Phase.REVIEWING
            self.origin = self.confirmed = view.id
        return review

    def reviewing(self, view):
        return self.phase == Phase.REVIEWING and self.origin == view.id

    def finish(self, view, correction, counts):
        if not self.reviewing(view):
            return
        if not correction or correction.key == self.last_key:
            self.phase = Phase.SILENT
            counts["duplicate_correction" if correction else "review_quiet"] += 1
            return
        self.pending = correction
        self.phase = Phase.READY
        counts["correction_ready"] += 1

    def deliver(self, s):
        if self.phase not in (Phase.READY, Phase.HELD):
            return
        if not s.automatic:
            self.reset()
            return
        q = s.queue
        voice = s.timer.listening or s.playing is not None
        if (voice or q.turn or q.samples or "sample" in q.jobs
                or self.confirmed != s.observations.paper.review_target):
            if self.phase == Phase.READY:
                s.metrics.diagnostic["held_voice" if voice else "held_frame"] += 1
            self.phase = Phase.HELD
            return
        correction = self.pending
        assert correction is not None  # READY and HELD always carry a correction.
        self.phase = Phase.DELIVERED
        self.last_key = correction.key
        self.pending = None
        s.tools.show_correction(correction)
        s.history.add({"role": "assistant", "content": correction.question})
        s.emit({"type": "reply", "text": correction.question, "streamed": False, "questionId": None})
        s.timer.feedback = s.timer.generated = s.clock()
        s.metrics.count["feedback"] += 1
        s.metrics.diagnostic["correction_delivered"] += 1
