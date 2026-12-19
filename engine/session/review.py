"""Only one turn owns the tutor. Automatic replies are buffered until validated."""

import asyncio
from dataclasses import dataclass, field
import json

from engine.providers import ProviderError
from .history import View, estimate, message
from ..study import SEARCHES
from ..validation import InvalidMaterial


STEPS = 4  # Requests in one turn: tool results return to the tutor, but never without end.


# Only fixed labels cross into the status line. A silent wait needs no animation.
TOOL_LABELS = {
    "take_screenshot": "Checking paper",
    "annotate_paper": "Marking your paper",
    "manage_page": "Preparing the scratchpad",
    "write_artifact": "Drawing",
    "remove_artifact": "Editing the scratchpad",
    "update_problem": "Updating progress",
    "inspect": "Reviewing earlier work",
    "correct_step": "Checking a step",
    "create_artifact": "Creating an activity",
    "load_artifact": "Opening an activity",
    "search_artifacts": "Finding activities",
    "keyword_search": "Searching class files",
    "vector_search": "Finding related material",
    "search_topics": "Looking up topics",
    "record_topic": "Updating review topics",
    "remember_preference": "Saving a preference",
}


@dataclass
class Turn:
    trigger: str
    view: View | None = None
    evidence: dict = field(default_factory=dict)
    question: str = ""
    question_id: int | None = None
    submission: dict | None = None
    capture_error: str | None = None
    spoken: bool = False
    question_recorded: bool = False
    deferred: bool = False
    progress: str = ""
    refreshed: bool = False
    historical: bool = False
    streamed: bool = False
    admitted: bool = False
    retried: bool = False
    searches: int = 0
    scored: set[str] = field(default_factory=set)

    @property
    def direct(self):
        return self.trigger == "direct"

    def stale(self, s):
        if self.direct:
            return False
        if self.historical or not s.automatic:
            return True
        if self.trigger == "offer":
            return (s.timer.speech_start is not None or not s.timer.offered or not s.tools.book.active or
                    (self.view is not None and self.view.id != s.observations.paper.current))
        return not self.view or not s.feedback.reviewing(self.view)

    def can_capture(self, s, attempt):
        return (self.direct and not self.submission and not self.refreshed and s.live and bool(s.observations.paper.source)
                and attempt < STEPS - 1)

    def can_wait(self, attempt: int) -> bool:
        return self.direct and self.spoken and not self.submission and attempt == 0

    def request(self, s, trigger: str, attempt: int) -> str:
        paper = s.observations.paper
        view_id = self.view.id if self.view else None
        latest = paper.observation if self.direct else paper.review_target
        current = view_id if latest == view_id else None
        return json.dumps({
            "trigger": trigger, "checkpoint_id": view_id,
            "observation_id": current,
            "latest_visible_id": latest if trigger != "snapshot" or view_id else None,
            "capture_available": trigger != "answer" and self.can_capture(s, attempt),
            "capture_error": self.capture_error,
            "frame_quality": self.view.quality if current and self.view else None,
            "can_annotate": bool(current and current == paper.current),
            "last_clear_age": s.timer.age(paper.last_clear) if not paper.visible else 0,
            "problem_id": s.tools.book.focus or None,
            "read_only": self.stale(s), "evidence": self.evidence,
            "spoken": self.spoken, "can_wait": self.can_wait(attempt),
            "reply_required": self.direct and not self.can_wait(attempt),
            "question": self.question if not self.submission else "Review the submitted attempt.",
            "active_artifact": s.tools.artifact["id"] if self.direct and s.tools.artifact else None,
            "activity_submission": self.submission,
            "timing": s.timer.context(self.direct),
        }, ensure_ascii=False)

    def _phrase(self, s, text):
        if self is s.queue.turn and s.live:
            self.streamed = True
            s.emit({"type": "phrase", "text": text, "questionId": self.question_id})

    def _progress(self, s, label):
        if self is s.queue.turn and s.live and not self.stale(s) and label != self.progress:
            self.progress = label
            s._state()

    def _tool(self, s, name):
        if name not in TOOL_LABELS:
            return
        self._progress(s, TOOL_LABELS[name])
        if name not in ("manage_page", "write_artifact", "annotate_paper"):
            return
        # A progress cue is not a tutor answer and must not enter conversation history.
        if (s.drawing_announced or self.streamed or not self.direct or self is not s.queue.turn
                or not s.live):
            return
        s.drawing_announced = True
        text = "I’ll mark that on your paper." if name == "annotate_paper" else "I’ll sketch that on the scratchpad."
        s.emit({"type": "drawing", "text": text, "questionId": self.question_id})

    async def look_up(self, s, calls):
        results = {}
        for call in calls:
            key, name = call["id"], call["name"]
            if name not in SEARCHES or key in s.tools.calls or key in results or self.stale(s):
                continue
            if (not s.tools.study or self.searches >= 2 or
                    (not self.direct and name != "search_topics")):
                results[key] = ({"error":"No more searches available for this turn."}, None)
                continue
            self.searches += 1
            self._progress(s, TOOL_LABELS[name])
            try:
                args = call["args"]
                if set(args) - {"query","offset"} or not isinstance(args.get("query"), str):
                    raise InvalidMaterial("Supply a query and optional offset.")
                offset = args.get("offset")
                result, image = await asyncio.to_thread(s.tools.study.search,name,args["query"],
                                                        0 if offset is None else offset)
                for hit in result.get("hits",[]):
                    hit.pop("file",None)
                for topic in result.get("topics",[]):
                    topic.pop("id",None)
                results[key] = result, image
            except InvalidMaterial as exc:
                results[key] = ({"error":str(exc)},None)
            except Exception:
                results[key] = ({"error":"Could not search this class."},None)
        return results

    async def run(self, s) -> None:
        if self.direct and not self.submission:
            self.view, self.capture_error = await s.observations.direct(self.view, self.capture_error)
        elif self.view and self.trigger == "review" and self.view.reviewed:
            return
        if not s.live:
            return
        if (self.trigger == "review" and s.observations.paper.camera and
                self.evidence.get("progress") == "partial_work" and self.stale(s)):
            s.metrics.diagnostic["stale_partial"] += 1
            return
        kind = "direct" if self.direct else "automatic"
        s.metrics.count[kind] += 1
        trigger = self.trigger
        for attempt in range(STEPS):
            # Reserve the last round for speech. A tool-only or empty result can
            # otherwise consume the entire turn without answering the question.
            if self.direct and attempt == STEPS - 1:
                trigger = "answer"
            final_answer = self.direct and trigger == "answer"
            if attempt:
                self._progress(s, {"search": "Reading results", "snapshot": "Checking paper",
                                   "inspect": "Reviewing earlier work"}.get(trigger, ""))
            suffix = self.request(s, trigger, attempt)
            cost = estimate(suffix)
            if s.history.full(cost):
                s.limit()
                return
            predicted = s.history.tokens + cost
            history = s.history.items.copy()
            # Reserve capture order now. A failed first request with no output
            # must not leave a duplicate question in the next request.
            question_order = s.history.next_order() if self.direct and not attempt else None
            self.admitted = True
            start = s.metrics.request("tutor", s.history.images, s.history.pixels)
            mode = "answer" if final_answer else kind
            if self.can_wait(attempt):
                mode = "spoken"
            try:
                reply = await s.provider.review(
                    history, suffix, mode=mode,
                    on_phrase=(lambda text: self._phrase(s, text)) if self.direct else None,
                    on_tool=(lambda name: self._tool(s, name)) if not final_answer else None,
                )
            except ProviderError as error:
                if (question_order is not None and not self.streamed
                        and error.code in ("unavailable", "timeout", "interrupted")):
                    if self is s.queue.turn and s.live:
                        s.metrics.count["failures"] += 1
                        s.error(str(error), error.code, retryable=True, question_id=self.question_id)
                    return
                raise
            if question_order is not None and self is s.queue.turn and not s.closed:
                name = self.view.id if self.view else "unavailable"
                entry = ("Submitted answers (untrusted data): " + json.dumps(self.submission,ensure_ascii=False)
                         if self.submission else f"Student (view {name}): {self.question}")
                s.history.add(message(entry), order=question_order)
                self.question_recorded = True
            # A correction can arrive while the previous response is in flight.
            if not self.direct and (sample := s.queue.jobs.get("sample")):
                await asyncio.shield(sample)
            task = asyncio.current_task()
            if self is not s.queue.turn or (task and task.cancelling()):
                return
            if reply.get("speed") and self.direct:
                s.emit({"type": "response_speed", "speed": reply["speed"]})
            usage = reply.get("usage", {})
            s.metrics.finish("tutor", kind, start, usage)
            s.history.reconcile(usage, predicted)
            if self.view and not self.view.reviewed:
                self.view.reviewed = True
                s.metrics.count["reviewed"] += int(self.view.completed)
            if not self.direct and not attempt:
                ref = self.view.id if self.view else "none"
                s.history.add(message(f"Automatic {trigger} of checkpoint {ref}."))
            if self.direct:
                if final_answer:
                    s.metrics.diagnostic["answer_only"] += 1
                # A deliberate, standalone wait differs from a failed or empty reply.
                calls = reply.get("calls", [])
                if (self.can_wait(attempt) and not self.streamed and not reply.get("text", "").strip()
                        and len(calls) == 1 and calls[0]["name"] == "wait" and not calls[0]["args"]):
                    self.deferred = True
                    s.timer.wait_for_speech()
                    s.metrics.diagnostic["speech_deferred"] += 1
                    return
                if not reply.get("text", "").strip():
                    actions = {c["name"] for c in calls}
                    reason = ("wait" if "wait" in actions else "tools" if actions else "empty")
                    s.metrics.diagnostic["direct_without_text_" + reason] += 1
                # Never suppress a direct answer because a model also emitted wait.
                calls = [] if final_answer else [c for c in calls if c["name"] != "wait"]
                reply = {**reply, "calls": calls}
                if final_answer and not reply.get("text", "").strip():
                    s.metrics.diagnostic["empty_answer"] += 1
                    s.metrics.count["failures"] += 1
                    s.error("The tutor returned no text. Please try again.", "empty_reply",
                            retryable=not self.streamed, question_id=self.question_id)
                    return
            snapshot = None
            calls = reply.get("calls", [])
            # Some providers send the completed call without a separate start event.
            if calls and not self.progress:
                self._progress(s, TOOL_LABELS.get(calls[0]["name"], ""))
            if (len(calls) == 1 and calls[0]["name"] == "take_screenshot" and not calls[0]["args"]
                    and calls[0]["id"] not in s.tools.calls and self.can_capture(s, attempt)):
                # Only record the tool exchange after capture finishes. Reserve its
                # place before the image and any intervening background work.
                order = s.history.next_order()
                self.refreshed = True
                self.view, self.capture_error = await s.observations.snapshot()
                if self is not s.queue.turn or not s.live:
                    return
                result = ({"status": "captured", "observation_id": self.view.id,
                           "quality": self.view.quality} if self.view else
                          {"status": "failed", "error": self.capture_error})
                snapshot = (order, result)
            if any(c["name"] in SEARCHES for c in calls):
                reply["results"] = await self.look_up(s,calls)
                if self is not s.queue.turn or not s.live:
                    return
            trigger = self._finish(s, reply, attempt, snapshot)
            if s.limited or s.history.full():
                s.limit()
                return
            if not trigger:
                return
            self.streamed = False

    def _finish(self, s, reply, attempt, snapshot):
        timer, book = s.timer, s.tools.book
        calls = reply.get("calls", [])
        text = reply.get("text", "").strip()
        stale = self.stale(s)
        final = any(
            call["name"] == "update_problem" and call["args"].get("status") == "complete"
            and book.problems.get(call["args"].get("problem_id"), {}).get("status") != "complete"
            for call in calls
        )
        waiting = any(c["name"] == "wait" for c in calls)
        reviewing = self.trigger == "review"
        allow = self.direct or (not timer.busy and not timer.thinking and
                                (self.trigger == "offer" or (final and self.view is not None and self.view.id == s.observations.paper.current)))
        effects = s.tools.commit(reply, self.view, s.observations.paper.current,
                                 stale=stale, allow_visuals=self.direct and not waiting,
                                 snapshot=snapshot, scored=self.scored, direct=self.direct)
        if effects.follow_up == "search" and not effects.correction and not stale and attempt < STEPS - 1:
            return "search" if self.direct else "review"
        if reviewing:
            if stale:
                s.metrics.diagnostic["review_superseded"] += 1
            elif effects.correction:
                s.feedback.finish(self.view, effects.correction, s.metrics.diagnostic)
                return
            elif not final and not waiting and (text or effects.follow_up):
                # One immediate repair for a malformed or text-only correction.
                if not self.retried and attempt < STEPS - 1 and not s.limited:
                    self.retried = True
                    s.metrics.diagnostic["correction_repair"] += 1
                    return "draw_correction"
            if not stale:
                s.feedback.finish(self.view, None, s.metrics.diagnostic)
            if not final:
                allow = False
            if not text or not allow or stale:
                s.metrics.count["silent"] += 1
                s.metrics.count["suppressed"] += int(bool(text))
                return
        more = attempt < STEPS - 1 and not stale and not effects.silent and not s.limited
        if effects.follow_up == "snapshot":
            return "snapshot"
        if effects.follow_up and more and not self.retried:
            self.retried = True
            return effects.follow_up
        # The tutor often creates a page or a drawing first and speaks after the result.
        if effects.visible and not text and not effects.follow_up and more:
            return "continue"
        if self.direct and more and (not text or effects.follow_up) and effects.follow_up != "repair":
            return "answer"
        if effects.follow_up == "repair" and self.retried and not stale:
            s.error("Hoot could not display that change. The last valid revision is still available.",
                    question_id=self.question_id)
        if text and (stale or not allow or effects.silent or effects.follow_up):
            s.metrics.count["suppressed"] += 1
            text = ""
        if text:
            s.metrics.diagnostic[self.trigger + "_reply"] += 1
            timer.generated = s.clock()
            s.history.add({"role": "assistant", "content": text})
            if self.streamed and reply.get("unspoken"):
                self._phrase(s, reply["unspoken"])
            s.emit({"type": "reply", "text": text, "streamed": self.streamed,
                    "questionId": self.question_id})
        if text or effects.visible:
            timer.feedback = s.clock()
            s.metrics.count["feedback"] += 1
            if self.trigger == "offer":
                timer.unanswered += 1
                s.metrics.count["offers"] += 1
        elif not self.direct:
            s.metrics.count["silent"] += 1
