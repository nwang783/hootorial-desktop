"""All session deadlines use the same monotonic clock. No sleeps or polling calls."""

from collections.abc import Callable
from typing import overload

OFFER = 40
STOP_REQUESTS = 120
STOP_DEVICES = 300
WARN = 840
END = 900
THINK = 15
CONTINUATION = 8


class Timing:
    def __init__(self, now: Callable[[], float]):
        self.now = now
        self.started = self.activity = now()
        self.active_seconds = 0.0
        self.running = True
        self.speech_start: float | None = None
        self.speech_end: float | None = None
        self.continuing_until = 0.0
        self.voice_end: float | None = None
        self.feedback: float | None = None
        self.generated: float | None = None
        self.writing: float | None = None
        self.pen_down = False
        self.checkpoint: float | None = None
        self.offered = False
        self.unanswered = 0

    @property
    def idle(self):
        return self.now() - self.activity

    @property
    def active(self):
        return self.active_seconds + (min(self.idle, STOP_REQUESTS) if self.running else 0)

    def touch(self):
        self.active_seconds = self.active
        self.activity = self.now()
        self.offered = False
        self.unanswered = 0

    @overload
    def age(self, timestamp: float) -> float: ...

    @overload
    def age(self, timestamp: None) -> None: ...

    def age(self, timestamp: float | None) -> float | None:
        return None if timestamp is None else round(max(0.0, self.now() - timestamp), 2)

    @property
    def thinking(self):
        return self.feedback is not None and self.now() - self.feedback < THINK

    def wait_for_speech(self):
        # Give the student time to continue before automatic paper feedback resumes.
        self.continuing_until = self.now() + CONTINUATION

    @property
    def listening(self):
        return self.speech_start is not None or self.now() < self.continuing_until

    @property
    def busy(self):
        # Keep quiet through at least one more three-second sample after writing.
        writing = self.pen_down and self.writing is not None and self.now() - self.writing < 4
        return self.listening or writing

    def due(self, active_problem: bool) -> str | None:
        if self.busy or self.thinking or self.idle >= STOP_REQUESTS:
            return None
        if active_problem and self.idle >= OFFER and not self.offered:
            return "offer"
        return None

    def context(self, direct: bool) -> dict:
        return {
            "session_seconds": self.age(self.started),
            "since_tutor_speech": self.age(self.voice_end),
            "since_reply_generated": self.age(self.generated),
            "since_feedback": self.age(self.feedback),
            "since_student_speech": self.age(self.speech_end),
            "since_writing": self.age(self.writing),
            "since_checkpoint": self.age(self.checkpoint),
            "speaking": self.speech_start is not None,
            "writing": self.pen_down and self.writing is not None and self.now() - self.writing < 4,
            "help_requested": direct,
            "unanswered_offers": self.unanswered,
        }
