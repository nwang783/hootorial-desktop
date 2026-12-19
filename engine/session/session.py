"""The UI sends events. This object owns lifecycle, consent and all work queues."""

from collections.abc import Callable
import time

from .history import History, View, message, estimate
from .feedback import PaperFeedback
from ..study.artifacts import reference, submission
from ..validation import InvalidMaterial
from .metrics import Metrics
from .paper import Observations, Paper
from .review import Turn
from .scheduler import Scheduler
from .restore import restore_chat
from .timing import Timing, STOP_REQUESTS, STOP_DEVICES, WARN, END
from .tools import Tools


class Session:
    def __init__(self, *, emit: Callable[[dict], None], provider, clock: Callable[[], float] = time.monotonic) -> None:
        self.emit, self.provider, self.clock = emit, provider, clock
        self.started = self.closed = self.limited = False
        self.paused = self.suspended = self.warning = self.watching = False
        self.review_while_sharing = False
        self.drawing_announced = False
        self.feedback = PaperFeedback()
        self.queue = Scheduler(self)
        self.playing = None
        self.last_state = None
        self.history: History | None = None
        self.tools: Tools | None = None
        self.observations: Observations | None = None
        self.direct_after_speech = False

    @property
    def live(self) -> bool:
        return self.started and not (self.closed or self.limited or self.paused)

    @property
    def automatic(self) -> bool:
        return self.live and self.watching and not self.suspended and self.timer.idle < STOP_REQUESTS

    def error(self, message: str, code: str = "session", *, retryable: bool = False,
              question_id: int | None = None, request_id: str | None = None) -> None:
        self.emit({"type": "error", "message": message, "code": code, "retryable": retryable,
                   "questionId": question_id, "requestId": request_id})

    def _start(self, event: dict) -> None:
        mode = event["mode"]
        if mode not in ("developer", "plan", "local", "demo"):
            return self.error("Choose a tutor mode.")
        if mode == "plan" and event.get("planConsent") is not True:
            return self.error("Allow use of your plan before starting.")
        self.timer = Timing(self.clock)
        self.history = History(self.provider.window, mode)
        self.metrics = Metrics(self.timer, mode, self.provider.model)
        study = getattr(self.provider, "study", None)
        if study:
            self.history.tokens += estimate(study.preferences) + (1900 if study.course else 300)
        self.tools = Tools(self.history, self.metrics, self.emit, study)
        self.observations = Observations(self)
        if event.get("course"):
            self.history.add(message(f'Student class: {event["course"]}'))
        if not self._materials(event.get("materials", [])):
            return
        if event.get("savedChat"):
            restore_chat(event["savedChat"], self.history, self.tools, self.emit)
            if self.history.full():
                return self.error("This chat exceeds the model's context limit.", "oversize")
        key = event.get("artifactId") or (event.get("savedChat") or {}).get("artifactId")
        if key:
            try:
                if not study or not study.course:
                    raise InvalidMaterial("Choose the class that owns this artifact.")
                item = study.artifacts.get(key)
                self.history.add(message(reference(item)))
                if self.history.full():
                    return self.error("This artifact exceeds the remaining context.", "oversize")
                self.tools.open_artifact(item)
            except InvalidMaterial as exc:
                # A deleted exercise must not prevent reopening a saved conversation.
                if not event.get("savedChat"):
                    return self.error(str(exc), "artifact")
        self.watching = event.get("watching") is True and event.get("consent") is True
        self.started = True
        self._state()
        self._flush()

    def _materials(self, selected: list[dict], request_id: str | None = None) -> bool:
        assert self.history is not None
        ids = [item["id"] for item in selected]
        if self.history.materials.difference(ids):
            self.error("Start a new session to remove a file and its effects on earlier turns. "
                       "Earlier requests cannot be recalled.", "restart_required", request_id=request_id)
            return False
        if not self.history.include(selected):
            self.error("These files exceed the session limit. Select fewer pages or a smaller file.",
                       "oversize", request_id=request_id)
            return False
        self.metrics.count["file_changes"] += int(self.started)
        self.emit({"type": "materials_accepted", "ids": ids, "requestId": request_id})
        return True

    def _state(self) -> None:
        assert self.history is not None and self.tools is not None
        status = ("limited" if self.limited else "warning" if self.warning else
                  "paused" if self.paused else "suspended" if self.suspended else
                  "reviewing" if self.queue.turn else "ready")
        book = self.tools.book
        state = {
            "type": "state", "status": status, "usage": self.history.ratio,
            "remaining": max(0, int(self.history.ceiling - self.history.tokens) - 1),
            "watching": self.watching,
            "awaitingSpeech": self.clock() < self.timer.continuing_until,
            "tool": self.queue.turn.progress if self.queue.turn else "",
            "workId": self.queue.turn.question_id if self.queue.turn else None,
            "work": ("answer" if self.queue.turn and self.queue.turn.direct else
                     "paper" if self.queue.turn or "decide" in self.queue.jobs else ""),
            "problem": book.problems.get(book.focus, {}).get("description", ""),
        }
        if state != self.last_state:
            self.emit(state)
            self.last_state = state

    def activity(self) -> None:
        self.timer.touch()
        self.suspended = False

    def _flush(self, reason: str = "running") -> None:
        assert self.history is not None
        self.emit({"type": "metrics", "summary": self.metrics.summary(self.history.ratio, reason)})

    def _pause(self, *, finish_turn: bool = False) -> None:
        assert self.observations is not None
        self.queue.cancel(finish_turn=finish_turn)
        self.timer.active_seconds = self.timer.active
        self.playing = None
        self.paused = True
        if self.review_while_sharing:
            self.watching = False
        self.timer.running = False
        self.timer.continuing_until = 0
        self.timer.speech_start = None
        self.observations.paper = Paper()

    def limit(self) -> None:
        if not self.limited:
            self.limited = True
            turn = self.queue.turn
            self._pause(finish_turn=bool(turn and turn.admitted))
            self._state()

    def close(self, reason: str = "end") -> None:
        if self.closed:
            return
        self.closed = True
        if self.started:
            self.queue.cancel()
            self._flush(reason)
            self.history = self.tools = self.observations = self.last_state = None
            self.started = False
            self.emit({"type": "end", "reason": reason})

    def tick(self) -> None:
        if not self.started or self.limited:
            return
        idle = self.timer.idle
        if idle >= END:
            return self.close("timeout")
        if idle >= STOP_REQUESTS and not self.suspended and not self.paused:
            self.suspended = True
            self.queue.cancel(include_direct=False)
        if idle >= STOP_DEVICES and not self.paused:
            self._pause()
        self.warning = idle >= WARN
        if self.clock() - self.metrics.last_flush >= 60:
            self._flush()
        self.queue.pump()

    def handle(self, event: dict) -> None:
        kind = event.get("type")
        if self.closed or self.limited:
            return
        if not self.started:
            if kind == "start":
                self._start(event)
            return
        assert self.history is not None and self.tools is not None and self.observations is not None
        if kind == "resume":
            self.activity()
            self.paused = self.warning = False
            self.timer.running = True
        elif self.paused:
            return
        elif kind == "pause":
            self.activity()
            self._pause()
        elif kind in ("source", "watch"):
            self.activity()
            self.queue.cancel()
            source = self.observations.paper.source
            if kind == "watch":
                self.watching = event.get("watching") is True and event.get("consent") is True
            else:
                source = event["source"]
                if "review" in event:
                    self.review_while_sharing = True
                    self.watching = bool(source and event["review"] is True)
            camera = self.observations.paper.camera if kind == "watch" else event.get("camera") is True
            self.observations.paper = Paper(source, camera=bool(source and camera))
        elif kind == "paper_snapshot":
            self.observations.receive_snapshot(event)
        elif kind == "materials":
            self.activity()
            self._materials(event["materials"], event.get("requestId"))
        elif kind in ("clear", "activity"):
            self.activity()
            if kind == "clear":
                self.tools.clear()
        elif kind in ("question", "sample"):
            paper = self.observations.paper
            permitted = paper.source and event.get("source") == paper.source and event.get("image")
            if kind == "sample" and self.watching and permitted:
                self.metrics.count["candidates"] += 1
                self.queue.samples.append(self.observations.capture(event["image"]))
            if kind == "question" and event.get("text", "").strip():
                attempt = None
                if event.get("submission") is not None:
                    try:
                        attempt = submission(self.tools.artifact, event["submission"])
                    except InvalidMaterial as exc:
                        return self.error(str(exc), "artifact", question_id=event.get("questionId"))
                self.activity()
                spoken = event.get("spoken") is True and attempt is None
                prior = self.queue.turn
                if spoken and prior and prior.spoken and not prior.question_recorded:
                    # The student continued before the first model request returned.
                    # Keep the fragment even though its response will be cancelled.
                    self.history.add(message("Student (continued speaking): " + prior.question))
                self.queue.interrupt()
                self.feedback.reset()
                self.timer.speech_start = None
                view = self.observations.capture(event["image"]) if permitted and not attempt else None
                self.timer.continuing_until = 0
                self.queue.launch(Turn("direct", view, question=event["text"].strip(), submission=attempt,
                                       spoken=spoken,
                                       question_id=event.get("questionId"),
                                       capture_error=event.get("captureError")))
        elif kind in ("speaking", "playback"):
            self._voice(event)
        self.queue.pump()

    def _voice(self, event: dict) -> None:
        assert self.history is not None
        timer = self.timer
        if event["type"] == "speaking":
            if event.get("active"):
                # A detection is provisional. Only a submitted question interrupts
                # the tutor. Keep automatic feedback quiet while decoding the audio.
                timer.speech_start = self.clock()
            elif event.get("cancelled"):
                if self.playing is not None and timer.speech_start is not None:
                    # Playback resumed. Do not count the hold as audible speech.
                    self.playing += self.clock() - max(self.playing, timer.speech_start)
                timer.speech_start = None
            elif timer.speech_start is not None:
                # The confirmed transcript precedes its question (and camera
                # capture). Never release a held hint in that gap.
                self.feedback.reset()
                self.metrics.seconds["student_speaking"] += timer.age(timer.speech_start)
                timer.speech_end = self.clock()
                timer.speech_start = None
                self.direct_after_speech = True
        elif event["state"] == "start":
            self.playing = self.clock()
            if self.direct_after_speech and timer.speech_end is not None:
                self.metrics.latencies["response_audio"].append(timer.age(timer.speech_end) * 1000)
                self.direct_after_speech = False
        elif self.playing is not None:
            heard = event.get("heard", "")
            self.metrics.count["synthesized_chars"] += len(heard)
            ended = timer.speech_start if timer.speech_start is not None else self.clock()
            self.metrics.seconds["tutor_speaking"] += round(max(0, ended - self.playing), 2)
            timer.voice_end = timer.feedback = ended
            self.playing = None
            if event["state"] == "interrupted":
                self.metrics.count["interruptions"] += 1
                self.history.add(message(f"Playback interrupted. Student heard only: {heard}"))

    def admit(self, view: View) -> bool:
        assert self.history is not None
        if self.history.admit(view):
            self.timer.checkpoint = max(self.timer.checkpoint or view.captured, view.captured)
            self.metrics.count["checkpoints"] += 1
        if self.history.full():
            self.limit()
            return False
        return True

    def enqueue(self, view: View, evidence: dict) -> None:
        self.queue.pending.append(Turn("review", view, evidence))
