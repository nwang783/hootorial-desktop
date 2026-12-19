"""Run the session from camera input to visible and silent feedback."""

import asyncio
import json
from pathlib import Path

from engine.materials.metrics import valid
from test_session_fixtures import INITIAL, MISTAKE, OPEN, WAIT, Lesson, call, paper, reply, step


QUESTION = "Which terms does the three multiply?"


def correction(key="check"):
    return reply(call(key, "correct_step", problem=INITIAL, steps=[], line="3x + [[2]] = 21",
                      question=QUESTION))


class TestObservation(Lesson):
    async def test_corrected_work_and_duplicate_samples_stay_quiet(self):
        self.start()
        self.provider.decisions.extend([step("partial_work", problem="possible_new_problem"),
                                        step(), step("correction")])
        self.provider.replies.extend([reply(OPEN), reply(WAIT),
                                      reply(call("fix", "update_problem", problem_id="distribution",
                                                 note="Corrected the constant."))])
        self.sample()
        self.sample(INITIAL)
        for _ in range(10):
            self.sample(INITIAL)
        await self.drain()
        self.advance(3)
        self.sample(INITIAL, MISTAKE)
        await self.drain()
        self.advance(9)
        self.sample(INITIAL, "3x + 6 = 21")
        await self.drain()
        self.advance(5)
        await self.drain()
        self.assertFalse(self.results("error") + self.results("reply") + self.results("overlay"))
        self.assertEqual(len(self.provider.images), 3)
        self.assertEqual(len(self.provider.requests), 3)
        self.session.close()
        summary = self.results("metrics")[-1]["summary"]
        self.assertTrue(valid(summary))
        self.assertEqual(summary["counters"]["corrections"], 1)
        self.assertEqual(summary["counters"]["reviewed"], 1)
        self.assertNotIn("constant", json.dumps(summary))
        self.assertNotIn(INITIAL, json.dumps(summary))
        self.assertIsNone(self.session.history)

    async def test_first_review_corrects_even_during_writing_and_cooldown(self):
        self.start()
        self.session.timer.feedback = self.now
        self.provider.decisions.extend([step(activity="writing"), step()])
        self.provider.replies.extend([correction(), correction("again")])
        self.sample(INITIAL, MISTAKE)
        await self.drain()
        self.assertEqual(self.now, 0)
        self.assertEqual([r["trigger"] for _, r in self.provider.requests], ["review"])
        self.assertEqual([e["text"] for e in self.results("reply")], [QUESTION])
        self.sample(INITIAL, MISTAKE, "3x = 19")
        await self.drain()
        self.advance(20)
        await self.drain()
        visible = [e for e in self.events if e["type"] in ("pages", "reply")]
        self.assertEqual([e["type"] for e in visible], ["pages", "reply"])
        svg = visible[0]["pages"][0]["revisions"][-1][0]["source"]
        self.assertIn(INITIAL, svg)
        self.assertIn(MISTAKE, svg)
        self.assertIn("<ellipse", svg)
        self.assertNotIn("3x + 6", svg)
        self.assertEqual(self.session.metrics.diagnostic["duplicate_correction"], 1)
        self.assertFalse(self.results("error"))

    async def test_repair_without_delay(self):
        self.start()
        self.provider.decisions.append(step())
        self.provider.replies.extend([reply(text="Wrong constant."), correction()])
        self.sample(INITIAL, MISTAKE)
        await self.drain()
        self.assertEqual([r["trigger"] for _,r in self.provider.requests], ["review", "draw_correction"])
        self.assertEqual([e["text"] for e in self.results("reply")], [QUESTION])
        self.assertFalse(self.results("phrase"))
        self.assertNotIn("Wrong constant", json.dumps(self.session.history.items))

    async def test_unillustrated_correction_is_suppressed_without_a_loop(self):
        self.start()
        self.provider.decisions.append(step())
        self.provider.replies.extend([reply(text="Check it."), reply(text="Check again.")])
        self.sample(INITIAL, MISTAKE)
        await self.drain()
        self.advance(20)
        await self.drain()
        self.assertEqual(len(self.provider.requests),2)
        self.assertFalse(self.results("reply") + self.results("pages") + self.results("error"))

    async def test_correction_during_drawing_cancels_the_sketch_and_question(self):
        self.start()
        started, release = asyncio.Event(), asyncio.Event()

        async def slow_drawing(_):
            started.set()
            await release.wait()
            return correction()

        self.provider.decisions.extend([step(), step("correction")])
        self.provider.replies.extend([slow_drawing, reply(WAIT)])
        self.sample(INITIAL, MISTAKE)
        await asyncio.wait_for(started.wait(), 2)
        self.sample(INITIAL, "3x + 6 = 21")
        release.set()
        await self.drain()
        self.assertFalse(self.results("pages") + self.results("reply") + self.results("error"))

    async def test_new_camera_frame_does_not_invalidate_same_step(self):
        self.start()
        started, release = asyncio.Event(), asyncio.Event()

        async def checking(*args):
            started.set()
            await release.wait()
            return step("no_meaningful_change", checkpoint=.96, meaningful=.01)

        async def while_checking(_):
            self.provider.decide = checking
            self.sample(INITIAL, MISTAKE, ".")
            await started.wait()
            return correction()

        self.provider.decisions.append(step())
        self.provider.replies.append(while_checking)
        self.sample(INITIAL, MISTAKE)
        async with asyncio.timeout(3):
            await started.wait()
            while self.session.queue.turn:
                await asyncio.sleep(.001)
        self.assertFalse(self.results("reply") + self.results("pages"))
        release.set()
        await self.drain()
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual([e["text"] for e in self.results("reply")], [QUESTION])
        self.assertFalse(self.results("error"))

    async def test_idle_limits_and_explicit_resume(self):
        self.start()
        self.provider.decisions.append(step())
        self.provider.replies.extend([reply(OPEN), reply(text="Would a hint help?")])
        self.sample(INITIAL)
        await self.drain()
        for delta in (40, 22, 58, 35):
            self.advance(delta)
            await self.drain()
        self.assertEqual(len(self.results("reply")), 1)
        self.assertEqual(self.results("state")[-1]["status"], "suspended")
        self.sample(INITIAL)
        await self.drain()
        self.assertEqual(len(self.provider.images), 1)
        self.advance(145)
        self.assertEqual(self.results("state")[-1]["status"], "paused")
        self.sample(INITIAL, MISTAKE)
        self.send("activity")
        self.advance(540)
        self.assertEqual(self.results("state")[-1]["status"], "warning")
        self.send("resume")
        self.assertEqual(self.results("state")[-1]["status"], "ready")
        self.advance(840)
        self.advance(60)
        self.assertEqual(self.results("end")[-1]["reason"], "timeout")
        self.assertEqual(len(self.provider.requests), 2)

    async def test_direct_question_cancels_late_review_of_same_paper(self):
        self.start()
        started, finish = asyncio.Event(), asyncio.Event()

        async def late(_):
            started.set()
            try:
                await finish.wait()
            except asyncio.CancelledError:
                await finish.wait()
            return reply(call("old", "manage_page", page_id="old", title="Old"), text="Stale!")

        self.provider.decisions.append(step())
        self.provider.replies.extend([late, reply(text="Yes.")])
        self.sample(INITIAL)
        await asyncio.wait_for(started.wait(), 2)
        self.send("question", source="camera", image=paper(INITIAL), text="Is this right?")
        await self.drain()
        finish.set()
        await asyncio.sleep(0)
        self.assertEqual([x["text"] for x in self.results("reply")], ["Yes."])
        self.assertFalse(self.results("pages"))
        self.assertEqual(len(self.provider.requests), 2)
        history, request = self.provider.requests[-1]
        self.assertEqual(request["trigger"], "direct")
        self.assertEqual(json.dumps(history).count("data:image"), 1)
        self.assertEqual(self.session.metrics.count["reviewed"], 1)

    async def test_on_request_requires_fresh_capture_and_consent(self):
        self.start(consent=False)
        self.sample(INITIAL)
        self.advance(60)
        self.assertFalse(self.provider.images)
        self.provider.replies.extend([reply(text="Tell me about the first line."), reply(text="Yes.")])
        self.send("question", source="camera", image=paper(INITIAL), text="Help?")
        await self.drain()
        self.advance(5)
        self.send("question", source="camera", image="bad frame", text="Still there?")
        await self.drain()
        request = self.provider.requests[-1][1]
        self.assertEqual(request["last_clear_age"], 5)
        self.assertIsNone(request["observation_id"])
        self.assertFalse(self.provider.images)
        self.send("pause")
        self.send("question", text="Paused")
        self.send("resume")
        self.sample(INITIAL)
        self.advance(50)
        await self.drain()
        self.assertEqual(len(self.provider.requests), 2)
        self.assertFalse(self.provider.images)


class TestSharing(Lesson):
    async def test_watch_follows_deliberate_sharing_only(self):
        self.send("start", mode="demo")
        self.assertFalse(self.session.automatic)
        self.send("source",source="photo",review=True)
        self.assertTrue(self.session.automatic)
        self.send("source",source="",review=False)
        self.assertFalse(self.session.automatic)
        self.send("source",source="camera",review=True)
        self.assertTrue(self.session.automatic)
        self.send("pause")
        self.send("resume")
        self.assertFalse(self.session.automatic)
        self.send("source",source="window",review=False)
        self.assertFalse(self.session.automatic)


class TestDeskView(Lesson):
    @staticmethod
    def camera(line, shift=0, seed=0):
        """Synthetic 1536×1152 page with soft ink, JPEG noise and camera jitter."""
        import numpy as np
        import pymupdf
        from test_vision import frame
        with pymupdf.open() as doc:
            sheet = doc.new_page(width=1536, height=1152)
            sheet.insert_text((380, 260), "3x + 10 = 34", fontsize=58)
            sheet.insert_text((380, 375), line, fontsize=58)
            gray = np.frombuffer(sheet.get_pixmap(colorspace=pymupdf.csGRAY).samples,
                                 dtype=np.uint8).reshape(1152, 1536)
        gray = 220 - (255 - gray) * (160 / 255)
        for axis in (0, 1):
            padded = [(0, 0), (0, 0)]
            padded[axis] = (2, 2)
            gray = np.lib.stride_tricks.sliding_window_view(
                np.pad(gray, padded, mode="edge"), 5, axis=axis).mean(axis=-1)
        gray = np.roll(gray, shift, axis=1)
        gray += np.random.default_rng(seed).normal(0, 2, gray.shape)
        return frame(gray.astype(np.uint8), "jpeg")

    async def test_mistake_on_soft_desk_view_reaches_a_single_visual_correction(self):
        self.start()
        self.provider.decisions.append(step("partial_work", activity="paused", checkpoint=.46, meaningful=.55))
        self.provider.replies.append(reply(call("check", "correct_step", problem="3x + 10 = 34",
            steps=[], line="3x = [[14]]", question="What is thirty-four minus ten?")))
        for n in range(7):
            self.advance(3)
            self.send("sample", source="camera", image=self.camera("3x = 14", n % 3, n))
            await self.drain()
        self.assertEqual(len(self.provider.images), 1)
        self.assertEqual([r["trigger"] for _,r in self.provider.requests], ["review"])
        self.assertIn("3x = 14", self.results("pages")[-1]["pages"][0]["revisions"][0][0]["source"])
        self.assertEqual([r["text"] for r in self.results("reply")], ["What is thirty-four minus ten?"])
        self.assertFalse(self.results("error"))

    async def test_unverified_correction_blocks_old_hint(self):
        self.start()
        self.provider.decisions.extend([step(), step("correction")])
        self.provider.replies.extend([reply(WAIT),reply(call("ok","wait"))])
        for n, answer in enumerate(["14", "14", "24", "24", "24", "24"]):
            self.advance(3)
            self.send("sample", source="camera", image=self.camera("3x = "+answer, n%2, n))
            await self.drain()
        self.assertEqual(len(self.provider.images), 2)
        self.assertEqual(self.session.metrics.count["corrections"], 1)
        self.assertFalse(self.results("pages") + self.results("reply") + self.results("error"))

    async def test_diagnostics_keep_only_local_counts(self):
        import tempfile
        self.start()
        self.provider.replies.extend([reply(), reply(text="Private example.")])
        self.send("question", text="A private question")
        await self.drain()
        metrics = self.session.metrics
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "counts.json"
            metrics.save_diagnostics(path)
            report = json.loads(path.read_text())
            self.assertEqual(report["counts"], {"direct_without_text_empty":1, "answer_only":1,
                                                "direct_reply":1})
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertNotIn("private", path.read_text().lower())
            self.assertNotIn("answer_only", json.dumps(metrics.summary(0)))
