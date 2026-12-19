"""Keep the last stable comparison separate from the latest clear evidence."""

import asyncio
from dataclasses import dataclass
from uuid import uuid4

from engine.vision import analyze
from .history import View
from .timing import STOP_REQUESTS

TRANSIENT = ("timeout", "unavailable", "interrupted")
PROBE_INTERVAL = 6  # Seconds between checks during continuous camera motion.


@dataclass
class Paper:
    source: str = ""
    stable: View | None = None
    settling: str | None = None
    visible: bool = False
    last_clear: float | None = None
    uncertain: View | None = None
    last_order: int = 0
    verification: View | None = None
    camera: bool = False
    last_probe: float | None = None

    @property
    def review_target(self):
        # A partly readable camera view can support a scratchpad explanation,
        # but never replace the clear comparison reference or receive an overlay.
        if self.verification and self.verification.quality == "partly_readable":
            return self.verification.id
        return self.current

    @property
    def observation(self):
        # Only a clear observation (current) can receive marks.
        return self.uncertain.id if self.uncertain else self.current

    @property
    def current(self):
        return self.stable.id if self.stable and self.visible else None

    async def compare(self, view: View, *, direct=False):
        before = self.stable
        try:
            result = await asyncio.to_thread(
                analyze, before.image if before else None, view.image,
                settling=self.settling, direct=direct, checked=self.camera and self.verification is not None,
            )
        except ValueError:
            result = {"clear": False, "moving": False, "error": "invalid_image"}
        if (task := asyncio.current_task()) and task.cancelling():
            raise asyncio.CancelledError
        if view.order < self.last_order:
            return None
        self.last_order = view.order
        self.visible = result["clear"]
        # Verify an ambiguous scene at most once until the work changes.
        if not result.get("settled"):
            self.verification = None
            self.settling = (view.image if result.get("quality") in
                             ("blurred", "possibly_obstructed", "faint") else None)
        elif self.verification is self.stable and self.stable is not None:
            self.visible = True
            self.last_clear = view.captured
        self.uncertain = None
        if "error" in result:
            return result
        view.blank = result["blank"]
        view.pixels = result["width"] * result["height"]
        view.quality = result["quality"]
        if result["clear"]:
            self.last_clear = view.captured
            if before is None or result["changed"] or (direct and view.image != before.image):
                self.stable = view
        elif direct:
            # Quality estimates are advisory for a student-requested view. Keep
            # the independent comparison reference for subsequent automatic work.
            self.uncertain = view
        return result


def should_review(evidence: dict, initial: bool, *, camera: bool = False) -> bool:
    if evidence["visibility"] not in ("clear", "uncertain"):
        return False
    if evidence["progress"] in ("completed_step", "correction"):
        return True
    if evidence["problem"] in ("possible_new_problem", "new_worksheet"):
        return True
    score = evidence.get("checkpoint", 0)
    if initial and score >= 0.5:
        return True
    if evidence["progress"] == "partial_work":
        if camera and evidence.get("activity") not in ("erasing", "changing_page"):
            # A finished line often shares a frame with the start of the next.
            return (initial or evidence.get("activity") == "paused" or
                    score >= .25 or evidence.get("meaningful", 0) >= .35)
        return (evidence.get("activity") == "paused" and
                (score >= .45 or evidence.get("meaningful", 0) >= .6))
    return score >= .6 or evidence["progress"] == "uncertain"


class Observations:
    """Local comparison and network classification run in independent queues."""

    def __init__(self, session):
        self.session = session
        self.paper = Paper()
        self.request_id = None
        self.pending = None

    def receive_snapshot(self, event: dict) -> None:
        if (self.pending and not self.pending.done() and event.get("id") == self.request_id
                and self.paper.source and event.get("source") == self.paper.source):
            self.pending.set_result(event)

    async def snapshot(self):
        paper = self.paper
        if not paper.source or not self.session.live:
            return None, "not_sharing"
        request_id = self.request_id = uuid4().hex
        pending = self.pending = asyncio.get_running_loop().create_future()
        try:
            self.session.emit({"type": "capture_paper", "id": request_id, "source": paper.source})
            event = await asyncio.wait_for(pending, 3)
            if self.paper is not paper or not self.session.live:
                return None, "source_changed"
            image = event.get("image")
            return await self.direct(self.capture(image) if image else None, event.get("captureError"))
        except TimeoutError:
            return await self.direct(None, "delivery_timeout")
        finally:
            if self.request_id == request_id:
                self.pending = self.request_id = None

    def capture(self, image: str) -> View:
        order = self.session.history.next_order()
        return View(f"v{order}", self.paper.source, order, self.session.clock(), image)

    async def sample(self, view: View) -> None:
        s = self.session
        paper = self.paper
        before = paper.stable
        result = await paper.compare(view)
        if not result:
            return
        if not result["clear"] or result["changed"]:
            s.tools.clear()
        # A hand or a shadow outside the writing can trip the motion detector
        # indefinitely. Ask the classifier about a changed camera view even if
        # two adjacent samples have not settled. A settled change still goes first.
        possible = paper.camera and view.quality == "possibly_obstructed" and not view.blank
        probe = possible and (paper.last_probe is None or view.captured - paper.last_probe >= PROBE_INTERVAL)
        if (result.get("settled") or probe) and not paper.verification and s.automatic:
            if possible:
                paper.last_probe = view.captured
                s.metrics.diagnostic["camera_obstruction_check"] += 1
            paper.verification = view
            paper.settling = view.image
            s.queue.checks.append((before, view))
            s.metrics.diagnostic["verification"] += 1
            return
        if result["clear"]:
            paper.last_probe = None
        if not result["clear"] or not result["changed"] or result["blank"]:
            reason = result.get("quality", "invalid")
            if result["clear"]:
                reason = "blank" if result["blank"] else "unchanged"
            s.metrics.diagnostic["excluded_" + reason] += 1
            s.metrics.count["excluded"] += 1
            s.metrics.count["duplicates"] += int(result["clear"] and not result["changed"])
            if result.get("blank") and result["clear"]:
                s.feedback.reset(clear_history=True)
            return
        if (s.suspended or s.timer.idle >= STOP_REQUESTS) and not result["moving"]:
            s.activity()
        if s.automatic:
            s.queue.checks.append((before, view))

    async def direct(self, view, error=None):
        paper = self.paper
        if not view:
            paper.visible = False
            paper.verification = paper.settling = paper.uncertain = None
            self.session.tools.clear()
            if not paper.source:
                return None, "not_sharing"
            reasons = ("track_muted", "track_ended", "capture_timeout", "delivery_timeout",
                       "encoding_failed", "frame_not_ready")
            return None, error if error in reasons else "missing_frame"

        previous = paper.uncertain or paper.stable
        result = await paper.compare(view, direct=True)
        if result is None:
            return None, "superseded"
        if not paper.visible or paper.stable is not previous:
            self.session.tools.clear()
        if "error" in result:
            return None, result["error"]
        current = paper.uncertain or paper.stable
        if paper.uncertain and previous and previous.image == view.image and previous.quality == view.quality:
            current = paper.uncertain = previous
        if not self.session.admit(current):
            return None, "context_limit"
        return current, None

    async def classify(self, previous: View | None, view: View) -> None:
        s = self.session
        count = s.metrics.count
        count["decisions_calls"] += 1
        pixels = view.pixels + (previous.pixels if previous else 0)
        start = s.metrics.request("decisions", 2 if previous else 1, pixels)
        try:
            info: dict = await s.provider.decide(previous.image if previous else None, view.image)
        except Exception as exc:
            if not isinstance(exc, TimeoutError) and getattr(exc, "code", "") not in TRANSIENT:
                raise
            # Exactly one verification on this locally changed frame, never a retry loop.
            info = {"progress": "uncertain", "visibility": "uncertain", "problem": "uncertain"}
        task = asyncio.current_task()
        if (task and task.cancelling()) or not s.automatic:
            return
        s.metrics.finish("decisions", "decisions", start, info.pop("usage", {}))
        progress = info["progress"]
        visibility = info["visibility"]
        s.metrics.diagnostic["visibility_" + visibility] += 1
        camera = self.paper.camera
        if view.quality != "clear":
            if self.paper.verification is not view:
                s.metrics.diagnostic["verification_superseded"] += 1
                return
            if visibility == "clear":
                self.paper.stable = view
                self.paper.visible = True
                self.paper.last_clear = view.captured
                view.quality = "clear"
                s.metrics.diagnostic["verified"] += 1
            elif (camera and view.quality == "possibly_obstructed" and visibility == "uncertain"
                  and (progress in ("completed_step", "correction") or
                       (progress == "partial_work" and
                        (info.get("meaningful", 0) >= .5 or info.get("checkpoint", 0) >= .4)))):
                view.quality = "partly_readable"
                s.metrics.diagnostic["partly_readable"] += 1
            else:
                s.metrics.diagnostic["unverified"] += 1
                return
        current = view.id == self.paper.review_target
        s.metrics.diagnostic["progress_" + progress] += 1
        if "uncertain" in info.values():
            count["uncertain"] += 1
        if current and info["visibility"] not in ("clear", "uncertain"):
            self.paper.visible = False
        if progress == "completed_step":
            count["detected"] += 1
            view.completed = True
            count["reviewed"] += int(view.reviewed)
        if info["problem"] == "new_worksheet":
            count["page_changes"] += 1
        if current and progress == "correction":
            count["corrections"] += 1
        # Reserve the last part of the context for direct questions and strong steps.
        initial = previous is None or previous.blank
        generous = camera and s.history.ratio < .65
        review = should_review(info, initial, camera=generous) and not view.reviewed
        if current and (progress in ("completed_step", "correction") or info.get("meaningful", 0) >= .6
                        or (camera and review and progress == "partial_work")):
            s.activity()
            s.timer.writing = view.captured
            s.timer.pen_down = info.get("activity") in ("writing", "erasing")
        if current:
            held = s.feedback.pending is not None
            review = s.feedback.observe(previous, view, info, review)
            if held and s.feedback.pending is None:
                s.metrics.diagnostic["discarded_changed_work"] += 1
        if not review:
            s.metrics.diagnostic["skipped_" + progress] += 1
            return
        if camera and progress == "partial_work" and not current:
            s.metrics.diagnostic["stale_partial"] += 1
            return
        if s.admit(view):
            s.metrics.diagnostic["queued_" + progress] += 1
            s.enqueue(view, info)
