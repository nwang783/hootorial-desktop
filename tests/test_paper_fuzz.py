"""Seeded, offline interaction races against the real session and image filter.

HOOT_FUZZ_SEEDS=1000 .venv/bin/python -m pytest -q tests/test_paper_fuzz.py
"""
import asyncio
import json
import os
import random

from engine.providers import ProviderError
from engine.session import Session
from engine.session.feedback import Phase
from test_session_fixtures import call, paper, reply, step


QUESTION = "What do you get when you subtract ten from both sides?"
PROBLEM = "3x + 10 = 34"
BAD = paper(PROBLEM, "3x = 14")
GOOD = paper(PROBLEM, "3x = 24")
JITTER = paper(PROBLEM, "3x = 14", ".")
BLANK = paper()


async def scenario(seed):
    rng = random.Random(seed)
    release, started = asyncio.Event(), asyncio.Event()
    events = []
    now = 0
    actions = []
    scenario_types = ("still", "same", "corrected", "blank", "noise", "speaking", "typed",
                      "paused", "switch", "end", "idle", "blocked", "corrupt", "late_same",
                      "provider_error", "timeout", "repeat", "stop", "new_page", "unclear")
    case = scenario_types[seed % len(scenario_types)]
    expected = case in ("still", "same", "late_same", "noise", "timeout", "repeat")
    malformed = rng.randrange(5) == 0
    playing = rng.choice([True, False])

    class Tutor:
        window, model = 500000, "demo"

        async def decide(self, previous, image):
            if image == BAD:
                if case == "timeout":
                    raise TimeoutError()
                return step(activity=rng.choice(["paused", "writing"]))
            if image == JITTER:
                if case == "repeat":
                    return step()
                if case == "late_same":
                    await release.wait()
                for _ in range(rng.randrange(4)):
                    await asyncio.sleep(0)
                return step("no_meaningful_change", checkpoint=.95, meaningful=.02)
            if case == "new_page":
                return step("completed_step", problem="new_worksheet")
            if case == "unclear":
                return step("partial_work", activity="writing")
            return step("correction", visibility="obstructed" if case == "blocked" else "clear")

        async def review(self, history, suffix, **kwargs):
            req = json.loads(suffix)
            if req["reply_required"]:
                return reply(text="Direct response.")
            # The GOOD frame may be routed as partial work during camera writing.
            if req["evidence"].get("progress") in ("correction","partial_work") or req["evidence"].get("problem") == "new_worksheet":
                return reply(call("quiet", "wait"))
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                # A transport may already have completed when cancelled.
                if rng.choice([True, False]):
                    raise
            if case == "provider_error":
                raise ProviderError("unavailable")
            if malformed and req["trigger"] != "draw_correction":
                return reply(call("bad-"+req["checkpoint_id"], "correct_step", problem=PROBLEM, steps=[],
                                  line="3x = 14", question=QUESTION))
            return reply(call("hint-"+req["checkpoint_id"], "correct_step", problem=PROBLEM, steps=[],
                              line="3x = [[14]]", question=QUESTION))

    session = Session(emit=events.append, provider=Tutor(), clock=lambda: now)

    def send(kind, **fields):
        actions.append(kind)
        session.handle(dict(type=kind, **fields))

    def sample(image):
        send("sample", source="camera", image=image)

    async def drain():
        while session.queue.jobs:
            await asyncio.wait(list(session.queue.jobs.values()))
            await asyncio.sleep(0)

    try:
        send("start", mode="demo")
        send("source", source="camera", review=True, camera=(seed // len(scenario_types)) % 2 == 0)
        session.timer.feedback = now
        sample(BAD)
        await started.wait()
        now += rng.uniform(.1, 5)
        if playing:
            send("playback", state="start")
        if case in ("noise", "speaking"):
            send("speaking", active=True)
        if case in ("same", "late_same", "repeat"):
            sample(JITTER)
        if case in ("corrected", "blocked", "unclear", "new_page"):
            sample(GOOD)
        if case == "blank":
            sample(BLANK)
        if case == "corrupt":
            sample("bad")
        if case == "still":
            for _ in range(rng.randrange(4)):
                sample(BAD)
        if case == "typed":
            send("question", text="Tell me more.", questionId=1)
        if case == "stop":
            send("source", source="", review=False)
            sample(BAD)
        if case == "switch":
            send("source", source="window", review=True)
            sample(BAD)  # Late callback from the old camera.
        if case == "paused":
            send("pause")
            send("resume")
        if case == "end":
            session.close()
        if case == "idle":
            now += 121
            session.tick()
        for _ in range(rng.randrange(6)):
            await asyncio.sleep(0)
        release.set()
        await drain()
        if playing:
            send("playback", state="end")
        if case in ("noise", "speaking"):
            assert not any(e["type"] == "pages" for e in events)
            send("speaking", active=False, cancelled=case == "noise")
            if case == "speaking":
                send("question", text="My turn", questionId=2)
        await drain()
        for _ in range(3):
            session.tick()
        await drain()
        assert [e["code"] for e in events if e["type"] == "error"] == (
            ["unavailable"] if case == "provider_error" else [])
        if case == "provider_error":
            assert session.feedback.phase == Phase.IDLE
        outputs = [e["type"] for e in events if e["type"] == "pages" or
                   (e["type"] == "reply" and e["text"] == QUESTION)]
        assert outputs == (["pages", "reply"] if expected else [])
        assert len([e for e in events if e.get("text") == "Direct response."]) == int(case in ("typed", "speaking"))
        if expected:
            assert session.feedback.phase in (Phase.DELIVERED, Phase.SILENT)
            assert session.feedback.pending is None
        assert not session.queue.jobs
    except Exception as exc:
        raise AssertionError(f"seed={seed}, case={case}, playing={playing}, actions={actions}") from exc
    finally:
        release.set()
        session.close()


def test_paper_interleavings():
    async def run():
        for seed in range(int(os.getenv("HOOT_FUZZ_SEEDS", "84"))):
            await asyncio.wait_for(scenario(seed), 3)
    asyncio.run(run())
