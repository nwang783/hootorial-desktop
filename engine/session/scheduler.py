"""Local sampling, Decisions and tutor work can progress independently."""

import asyncio
from collections import deque

from engine.providers import ProviderError
from .history import View
from .review import Turn


class Scheduler:
    def __init__(self, lesson):
        self.lesson = lesson
        self.jobs: dict[str, asyncio.Task] = {}
        self.samples: deque[View] = deque()
        self.checks: deque[tuple[View | None, View]] = deque()
        self.pending: deque[Turn] = deque()
        self.turn: Turn | None = None

    def _end_turn(self, interrupted=False):
        if self.turn and self.turn.direct:
            self.lesson.emit({"type": "question_end", "questionId": self.turn.question_id,
                              "interrupted": interrupted, "deferred": self.turn.deferred and not interrupted})
        self.turn = None

    def cancel(self, *, include_direct=True, finish_turn=False):
        for key in list(self.jobs):
            if key == "turn" and (finish_turn or (self.turn and self.turn.direct and not include_direct)):
                continue
            self.jobs.pop(key).cancel()
            self.lesson.metrics.count["cancellations"] += 1
        if "turn" not in self.jobs:
            self._end_turn(interrupted=True)
        self.samples.clear()
        self.checks.clear()
        self.lesson.metrics.count["cancellations"] += len(self.pending)
        self.pending.clear()
        self.lesson.feedback.reset(clear_history=True)
        self.lesson.tools.clear()
        if not self.turn:
            self.lesson.emit({"type": "stop_audio"})

    def interrupt(self):
        self.lesson.emit({"type": "stop_audio"})
        if self.turn:
            if self.turn.trigger == "review":
                self.turn.historical = True
                self.pending.appendleft(self.turn)
            self.jobs.pop("turn").cancel()
            self.lesson.metrics.count["cancellations"] += 1
            self._end_turn(interrupted=True)

    def _spawn(self, name, coroutine):
        task = asyncio.create_task(coroutine)
        self.jobs[name] = task
        task.add_done_callback(lambda job: self._done(name, job))

    def launch(self, turn: Turn) -> None:
        self.turn = turn
        self._spawn("turn", turn.run(self.lesson))

    def _done(self, name: str, job: asyncio.Task) -> None:
        exc = None if job.cancelled() else job.exception()
        if self.jobs.get(name) is not job:
            return
        del self.jobs[name]
        code = ""
        if exc:
            turn = self.turn if name == "turn" else None
            if turn and turn.trigger == "review" and self.lesson.feedback.reviewing(turn.view):
                self.lesson.feedback.reset()
            self.lesson.metrics.count["failures"] += 1
            code = getattr(exc, "code", "")
            if code == "context":
                if name == "turn":
                    self._end_turn()
                return self.lesson.limit()
            question_id = turn.question_id if turn else None
            if isinstance(exc, ProviderError):
                self.lesson.error(str(exc), code, question_id=question_id)
            else:
                self.lesson.error("The request failed. You can still type a question.", question_id=question_id)
        if name == "turn":
            self._end_turn()
        if exc and code in ("auth", "limit", "policy", "invalid"):
            self.lesson.watching = False
            self.cancel(include_direct=name == "turn")
        self.pump()

    def pump(self) -> None:
        if self.lesson.live and self.lesson.watching and self.samples and "sample" not in self.jobs:
            self._spawn("sample", self.lesson.observations.sample(self.samples.popleft()))
        self.lesson.feedback.deliver(self.lesson)
        if self.lesson.automatic:
            if self.checks and "decide" not in self.jobs:
                self._spawn("decide", self.lesson.observations.classify(*self.checks.popleft()))
            if not self.turn and not self.lesson.timer.listening:
                if self.pending:
                    self.launch(self.pending.popleft())
                elif not self.jobs and self.lesson.playing is None and not self.lesson.feedback.pending:
                    due = self.lesson.timer.due(self.lesson.tools.book.active)
                    view = self.lesson.observations.paper.stable
                    if due == "offer":
                        self.lesson.timer.offered = True
                        self.launch(Turn(due, view if view and view.reviewed else None))
        self.lesson._state()
