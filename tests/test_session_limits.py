"""Consent, material privacy and limits on both sides of the provider boundary."""

import asyncio
import json

from engine.materials.metrics import valid
from engine.providers import ProviderError
from test_session_fixtures import INITIAL, Lesson, reply, step


def file(key, tokens):
    return {"id": key, "name": key + ".md", "images": [], "text": key * 4, "tokens": tokens}


class TestLimits(Lesson):
    async def test_preflight_rejects_optional_file_and_preserves_read_only_history(self):
        self.provider.window = 200_000
        first, second, too_big = file("a", 100_000), file("b", 50_000), file("c", 20_000)
        self.start(materials=[first])
        self.assertGreaterEqual(self.results("state")[-1]["usage"], .5)
        self.send("materials", materials=[first, second])
        self.assertGreaterEqual(self.results("state")[-1]["usage"], .75)
        self.send("materials", materials=[first, second, too_big])
        self.assertEqual(self.results("error")[-1]["code"], "oversize")
        self.send("materials", materials=[second])
        self.assertEqual(self.results("error")[-1]["code"], "restart_required")
        self.assertEqual(self.results("materials_accepted")[-1]["ids"], ["a", "b"])
        self.provider.replies.append(reply(text="Check the axis."))
        self.send("question", text="What does the graph show?")
        await self.drain()
        history = json.dumps(self.provider.requests[0][0])
        self.assertEqual(history.count("a.md"), 1)
        self.assertEqual(history.count("b.md"), 1)
        self.assertNotIn("c.md", history)
        # A large pasted exercise crosses the limit in one action.
        self.send("question", text="Here is my work. " * 4000)
        await self.drain()
        self.assertEqual(self.results("state")[-1]["status"], "limited")
        self.advance(3600)
        self.send("resume")
        self.sample(INITIAL)
        self.send("question", text="Still there?")
        await self.drain()
        self.assertFalse(self.results("end"))
        self.assertFalse(self.provider.images)
        self.assertEqual(len(self.provider.requests), 1)

    async def test_usage_jump_keeps_admitted_answer_and_counts_only_reported_usage(self):
        self.provider.window = 200_000
        self.start()
        self.provider.replies.append(reply(text="Look at the sign.", input_tokens=175_000,
                                           cached_tokens=100_000, output_tokens=5,
                                           private_text="do not report this"))
        self.send("question", text="Do I need a minus sign?")
        await self.drain()
        self.assertEqual(self.results("state")[-1]["status"], "limited")
        self.assertEqual(self.results("reply")[0]["text"], "Look at the sign.")
        self.session.close()
        summary = self.results("metrics")[-1]["summary"]
        self.assertTrue(valid(summary))
        self.assertEqual(summary["usage"]["tutor_input_tokens"], 175_000)
        self.assertEqual(summary["usage"]["tutor_cached_tokens"], 100_000)
        self.assertNotIn("tutor_estimated_usd", summary["usage"])
        self.assertNotIn("private_text", json.dumps(summary))

    async def test_plan_requires_explicit_consent_and_stops_after_revocation(self):
        self.start(mode="plan", planConsent=False)
        self.assertFalse(self.session.started)
        self.start(mode="plan", planConsent=True)
        async def revoked(_):
            raise ProviderError("auth")

        self.provider.decisions.append(step())
        self.provider.replies.append(revoked)
        self.sample(INITIAL)
        await self.drain()
        self.assertFalse(self.results("state")[-1]["watching"])
        self.assertEqual(self.results("error")[-1]["code"], "auth")
        self.sample(INITIAL, "x + 2 = 7")
        self.advance(80)
        await self.drain()
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(len(self.provider.images), 1)

    async def test_limit_during_answer_finishes_it_without_another_request(self):
        self.provider.window = 200_000
        self.start(materials=[file("reference", 166_000)])
        started, finish = asyncio.Event(), asyncio.Event()

        async def delayed(_):
            started.set()
            await finish.wait()
            return reply(text="Start by checking the units.")

        self.provider.decisions.append(step())
        self.provider.replies.append(delayed)
        self.send("question", text="Where do I start?")
        await asyncio.wait_for(started.wait(), 2)
        self.sample(INITIAL)
        async with asyncio.timeout(2):
            while self.results("state")[-1]["status"] != "limited":
                await asyncio.sleep(.001)
        finish.set()
        await self.drain()
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(self.results("reply")[-1]["text"], "Start by checking the units.")
        self.assertEqual(self.results("state")[-1]["status"], "limited")
