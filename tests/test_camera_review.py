"""Camera-only routing and intervention on synthetic work. No external calls."""
import asyncio

from engine.session.feedback import Phase
from engine.vision import analyze
from test_session import correction, QUESTION
from test_session_fixtures import Lesson, reply, step, call
from test_vision import frame, paper


def camera_frame(offset=None, ink=False):
    sheet = paper()
    if offset is not None:
        # A changing shadow over the margin, away from the symbols.
        sheet[150:300, 210+offset:350+offset] = 121
    if ink:
        sheet[80:82, 128:136] = 45
    return frame(sheet, "jpeg")


class TestCameraReview(Lesson):
    async def setup_camera(self, camera=True):
        self.send("start", mode="demo")
        self.send("source", source="lens", review=True, camera=camera)
        self.before = camera_frame()
        self.provider.decisions.append(step("no_meaningful_change",checkpoint=.05, meaningful=.05))
        await self.picture(self.before)
        self.assertFalse(self.provider.requests)

    async def picture(self, image):
        self.advance(3)
        self.send("sample", source="lens", image=image)
        await self.drain()

    async def test_moving_shadow_does_not_hide_a_minus_sign(self):
        await self.setup_camera()
        self.provider.decisions.extend([step(visibility="obstructed"),
                                        step("partial_work", activity="writing",checkpoint=.27, meaningful=.39)])
        self.provider.replies.append(correction())
        prior = None
        for offset in (0,30,60):
            current = camera_frame(offset, ink=offset==60)
            local = analyze(self.before,current,settling=prior)
            self.assertEqual(local["quality"], "possibly_obstructed")
            self.assertFalse(local["settled"])
            await self.picture(current)
            prior = current
        self.assertEqual(len(self.provider.images),3)  # Initial and two probes, six seconds apart.
        history,request = self.provider.requests[0]
        self.assertEqual(history[-1]["content"][-1]["image_url"],current)
        self.assertFalse(request["read_only"])
        self.assertEqual([e["text"] for e in self.results("reply")],[QUESTION])
        self.assertEqual(self.session.metrics.diagnostic["camera_obstruction_check"],2)
        self.assertFalse(self.results("error"))

    async def test_clear_partial_line_while_writing_is_reviewed_once(self):
        await self.setup_camera()
        self.provider.decisions.append(step("partial_work",activity="writing",checkpoint=.08,meaningful=.45))
        self.provider.replies.append(correction())
        for _ in range(5):
            await self.picture(camera_frame(ink=True))
        self.assertEqual(len(self.provider.requests),1)
        self.assertEqual(len(self.results("reply")),1)
        self.assertFalse(self.results("error"))

    async def test_uncertain_visibility_requires_evidence_and_does_not_enable_marking(self):
        await self.setup_camera()
        self.provider.decisions.extend([step("partial_work",visibility="uncertain",checkpoint=.01,meaningful=.02),
                                        step("partial_work",visibility="uncertain",checkpoint=.42,meaningful=.64)])
        self.provider.replies.append(correction())
        await self.picture(camera_frame(0))
        self.assertFalse(self.provider.requests)
        self.advance(3)
        await self.picture(camera_frame(60,True))
        history,request=self.provider.requests[0]
        self.assertEqual(request["frame_quality"],"partly_readable")
        self.assertFalse(request["can_annotate"])
        self.assertTrue(request["observation_id"])
        self.assertIsNone(self.session.observations.paper.current)
        self.assertEqual(self.session.observations.paper.stable.image,self.before)
        self.assertEqual(len(self.results("reply")),1)

    async def test_fixed_obstruction_is_not_retried_or_sent_to_tutor(self):
        await self.setup_camera()
        self.provider.decisions.append(step(visibility="obstructed"))
        for _ in range(8):
            await self.picture(camera_frame(0))
        self.assertEqual(len(self.provider.images),2)
        self.assertFalse(self.provider.requests or self.results("error"))

    async def test_no_camera_probe_for_other_sources(self):
        await self.setup_camera(camera=False)
        for offset in (0,40,80):
            await self.picture(camera_frame(offset))
        self.assertEqual(len(self.provider.images),1)
        self.assertFalse(self.provider.requests or self.results("error"))

    async def test_missing_consent_and_late_probe_cannot_deliver(self):
        await self.setup_camera()
        started, release = asyncio.Event(),asyncio.Event()
        async def delayed(previous,current):
            started.set()
            await release.wait()
            return step()
        self.provider.decide=delayed
        self.send("sample",source="lens",image=camera_frame(0))
        await asyncio.wait_for(started.wait(),1)
        self.send("source",source="other",camera=True,review=False)
        release.set()
        self.send("sample",source="other",image=camera_frame(60))
        await self.drain()
        self.assertFalse(self.provider.requests or self.results("error"))
        self.assertEqual(self.session.metrics.count["decisions_calls"],2)

    async def test_context_reserve_keeps_completed_steps(self):
        await self.setup_camera()
        self.session.history.tokens=int(.7*self.provider.window)
        self.provider.decisions.extend([step("partial_work",activity="writing",checkpoint=.3),
                                        step("completed_step")])
        self.provider.replies.append(reply(call("ok","wait")))
        await self.picture(camera_frame(ink=True))
        self.assertFalse(self.provider.requests)
        self.assertNotEqual(self.session.feedback.phase,Phase.REVIEWING)
        await self.picture(self.before)
        self.assertEqual(len(self.provider.requests),1)

    async def test_late_approval_cannot_restore_an_old_camera_frame(self):
        await self.setup_camera()
        started, release = asyncio.Event(),asyncio.Event()
        async def delayed(previous,current):
            started.set()
            await release.wait()
            return step()
        self.provider.decide=delayed
        self.advance(3)
        self.send("sample",source="lens",image=camera_frame(0,True))
        await asyncio.wait_for(started.wait(),1)
        # The pen moves before the classifier approves the previous view.
        self.advance(3)
        self.send("sample",source="lens",image=camera_frame(60,False))
        async with asyncio.timeout(2):
            while "sample" in self.session.queue.jobs:
                await asyncio.sleep(.001)
        release.set()
        await self.drain()
        self.assertEqual(self.session.metrics.diagnostic["verification_superseded"],1)
        self.assertFalse(self.provider.requests or self.results("reply"))
        self.assertEqual(self.session.observations.paper.stable.image,self.before)

    async def test_new_ink_breaks_a_rejected_static_shadow(self):
        await self.setup_camera()
        self.provider.decisions.extend([step(visibility="obstructed"),step()])
        self.provider.replies.append(correction())
        for _ in range(3):
            await self.picture(camera_frame(0))
        await self.picture(camera_frame(0,True))
        self.assertEqual(len(self.provider.images),3)
        self.assertEqual(len(self.provider.requests),1)
        self.assertEqual(len(self.results("reply")),1)
        self.assertFalse(self.results("error"))

    async def test_no_requests_on_blank_dark_or_invalid_camera_frames(self):
        import numpy as np
        await self.setup_camera()
        for image in [frame(np.full((400,640),240,dtype=np.uint8)),frame(np.zeros((400,640),dtype=np.uint8)),"bad"]:
            for _ in range(3):
                await self.picture(image)
        self.assertEqual(len(self.provider.images),1)
        self.assertFalse(self.provider.requests or self.results("error"))
