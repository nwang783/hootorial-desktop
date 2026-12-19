"""Provider delays must not block capture or deliver obsolete feedback."""

import asyncio
import json

from engine.providers.transport import ProviderError

from test_session_fixtures import INITIAL, MISTAKE, Lesson, call, paper, reply, step


class TestQueue(Lesson):
    async def test_steps_continue_during_slow_review_and_only_current_finish_is_visible(self):
        self.start()
        started, finish = asyncio.Event(), asyncio.Event()

        async def delayed(_):
            started.set()
            await finish.wait()
            return reply(call("late", "update_problem", problem_id="old", status="complete"),
                         text="This remark is late.")

        self.provider.decisions.extend([step(), step(), step()])
        self.provider.replies.extend([delayed, reply(call("silent", "wait")),
                                      reply(call("done", "update_problem", problem_id="one",
                                                 status="complete"), text="Yes, five is correct.")])
        self.sample(INITIAL)
        await asyncio.wait_for(started.wait(), 2)
        self.sample(INITIAL, "x + 2 = 7")
        self.sample(INITIAL, "x + 2 = 7", "x = 5")
        async with asyncio.timeout(2):
            while len(self.provider.images) < 3:
                await asyncio.sleep(.001)
        self.assertEqual(len(self.provider.requests), 1)
        finish.set()
        await self.drain()
        self.assertEqual(len(self.provider.requests), 3)
        self.assertTrue(self.provider.requests[1][1]["read_only"])
        self.assertEqual([m["text"] for m in self.results("reply")], ["Yes, five is correct."])
        self.assertEqual(self.session.metrics.count["reviewed"], 3)
        self.assertEqual(self.session.metrics.count["suppressed"], 1)
        self.assertFalse(self.results("error"))

    async def test_direct_question_beats_slow_classifier_and_history_stays_in_capture_order(self):
        self.start()
        started, finish = asyncio.Event(), asyncio.Event()

        async def delayed(before, image):
            started.set()
            await finish.wait()
            return step()

        self.provider.decide = delayed
        self.provider.replies.extend([reply(text="Check your constant."), reply()])
        self.sample(INITIAL)
        await asyncio.wait_for(started.wait(), 2)
        self.send("question", text="Is this right?", source="camera", image=paper(INITIAL, MISTAKE))
        async with asyncio.timeout(2):
            while not self.results("reply"):
                await asyncio.sleep(.001)
        finish.set()
        await self.drain()
        self.assertEqual([request["trigger"] for _, request in self.provider.requests],
                         ["direct", "review"])
        history, last = self.provider.requests[-1]
        self.assertTrue(last["read_only"])
        images = [part["image_url"] for item in history if item.get("role") == "user"
                  for part in item["content"] if part["type"] == "input_image"]
        self.assertEqual(images, [paper(INITIAL), paper(INITIAL, MISTAKE)])
        self.assertIn("Is this right?", json.dumps(history))

    async def test_suspension_cancels_provider_and_resume_requires_real_change(self):
        self.start()
        started, stopped = asyncio.Event(), asyncio.Event()

        async def pending(_):
            started.set()
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        self.provider.decisions.extend([step(), step()])
        self.provider.replies.extend([pending, reply()])
        self.sample(INITIAL)
        await asyncio.wait_for(started.wait(), 2)
        self.advance(120)
        await asyncio.wait_for(stopped.wait(), 2)
        self.sample(INITIAL)
        await self.drain()
        self.assertEqual(len(self.provider.images), 1)
        self.assertEqual(self.results("state")[-1]["status"], "suspended")
        self.sample(INITIAL, MISTAKE)
        await self.drain()
        self.assertEqual(len(self.provider.images), 2)
        self.assertEqual(self.results("state")[-1]["status"], "ready")
        self.send("watch", watching=False)
        self.sample(INITIAL)
        self.advance(45)
        await self.drain()
        self.assertEqual(len(self.provider.images), 2)

    async def test_timeout_checks_one_changed_frame_and_never_retries_the_same_page(self):
        self.start()
        self.provider.decisions.append(TimeoutError())
        self.provider.replies.append(reply(call("wait", "wait")))
        for _ in range(3):
            self.sample(INITIAL)
            self.advance(3)
            await self.drain()
        self.assertEqual(len(self.provider.images), 1)
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(self.provider.requests[0][1]["evidence"]["progress"], "uncertain")
        self.assertFalse(self.results("error"))

    async def test_unavailable_decisions_still_verify_the_changed_frame_once(self):
        self.start()
        self.provider.decisions.append(ProviderError("unavailable"))
        self.provider.replies.append(reply(call("wait", "wait")))
        self.sample(INITIAL)
        self.advance(3)
        await self.drain()
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(self.provider.requests[0][1]["evidence"]["progress"], "uncertain")
        self.assertFalse(self.results("error"))

    async def test_recoverable_direct_failure_waits_for_user_without_duplicating_history(self):
        self.start()

        async def failed(_):
            raise ProviderError("unavailable")

        self.provider.replies.extend([failed, reply(text="Try dividing first.")])
        self.send("question", text="A hint?")
        await self.drain()
        self.assertTrue(self.results("error")[-1]["retryable"])
        self.assertEqual(self.session.metrics.count["failures"], 1)
        self.assertEqual(len(self.provider.requests), 1)
        self.send("question", text="A hint?")
        await self.drain()
        self.assertNotIn("A hint?",json.dumps(self.provider.requests[-1][0]))
        self.assertEqual(json.dumps(self.session.history.items).count("A hint?"), 1)
        self.assertEqual(len(self.results("reply")), 1)

    async def test_no_replay_after_partial_speech(self):
        self.start()

        async def partial(emit):
            emit("Try this.")
            raise ProviderError("interrupted")

        self.provider.replies.append(partial)
        self.send("question", text="Help")
        await self.drain()
        self.assertFalse(self.results("error")[-1]["retryable"])
        self.assertEqual(len(self.provider.requests), 1)

    async def test_noise_does_not_cancel_a_pending_question_or_lose_speech(self):
        self.start()
        started, finish = asyncio.Event(), asyncio.Event()

        async def slow(phrase):
            started.set()
            await finish.wait()
            phrase("Try again.")
            return reply(text="Try again.")

        self.provider.replies.append(slow)
        self.send("question", text="A hint?", questionId=3)
        await asyncio.wait_for(started.wait(), 2)
        self.send("speaking", active=True)
        self.assertEqual(self.results("state")[-1]["work"], "answer")
        finish.set()
        await self.drain()
        self.send("speaking", active=False, cancelled=True)
        self.assertEqual(self.results("phrase")[-1]["text"], "Try again.")
        self.assertEqual(self.results("reply")[-1]["questionId"], 3)
        self.assertFalse(self.results("question_end")[-1]["interrupted"])
        self.assertEqual(self.session.metrics.count["cancellations"], 0)

    async def test_only_a_new_question_interrupts_and_silent_completion_gets_an_answer(self):
        self.start()
        self.provider.replies.extend([reply(call("quiet", "wait")), reply(text="Here is a hint.")])
        self.send("question", text="First", questionId=1)
        self.send("question", text="Second", questionId=2)
        await self.drain()
        self.assertEqual([(e["questionId"], e["interrupted"]) for e in self.results("question_end")],
                         [(1, True), (2, False)])
        self.assertEqual(self.results("reply")[0]["text"], "Here is a hint.")
        self.assertEqual(self.provider.requests[-1][1]["trigger"], "answer")
        self.assertFalse(self.results("error"))


class TestSnapshot(Lesson):
    async def request(self):
        self.provider.replies.append(reply(call("fresh", "take_screenshot")))
        self.send("question", text="Look again", questionId=6, source="camera", image=paper(INITIAL))
        async with asyncio.timeout(2):
            while not self.results("capture_paper"):
                await asyncio.sleep(.005)
        return self.results("capture_paper")[-1]["id"]

    async def test_new_image_returned_to_tutor_only_for_matching_request_and_source(self):
        self.start(consent=False)
        key = await self.request()
        changed = paper(INITIAL, MISTAKE)
        self.send("paper_snapshot", id=key, source="other", image=paper("wrong source"))
        self.send("paper_snapshot", id="late", source="camera", image=paper("late"))
        self.provider.replies.append(reply(text="What changed?"))
        self.send("paper_snapshot", id=key, source="camera", image=changed)
        await self.drain()
        history, request = self.provider.requests[-1]
        self.assertEqual(request["trigger"], "snapshot")
        self.assertTrue(self.provider.requests[0][1]["capture_available"])
        self.assertFalse(request["capture_available"])
        self.assertEqual(request["observation_id"], self.session.observations.paper.current)
        self.assertEqual(self.session.history.checkpoints[request["observation_id"]].image, changed)
        self.assertEqual(json.dumps(history).count("data:image"), 2)
        self.assertEqual([x["call_id"] for x in history if "call_id" in x], ["fresh", "fresh"])
        self.assertEqual(len(self.results("reply")), 1)
        self.assertFalse(self.results("error"))

    async def test_stopping_share_invalidates_inflight_capture(self):
        self.start()
        key = await self.request()
        self.send("source", source="", review=False)
        self.send("paper_snapshot", id=key, source="camera", image=paper("late"))
        await asyncio.sleep(.02)
        self.assertTrue(self.results("question_end")[-1]["interrupted"])
        self.assertEqual(len(self.provider.requests), 1)
        self.assertEqual(self.session.history.images, 1)
        self.assertIsNone(self.session.observations.pending)

    async def test_unavailable_snapshot_never_labels_old_work_as_current(self):
        self.start()
        key = await self.request()
        self.provider.replies.append(reply(text="Could you adjust the camera?"))
        self.send("paper_snapshot", id=key, source="camera", image="bad image")
        await self.drain()
        request = self.provider.requests[-1][1]
        self.assertIsNone(request["observation_id"])
        self.assertIsNone(request["latest_visible_id"])
        self.assertEqual(request["capture_error"], "invalid_image")
        self.assertEqual(self.session.history.images, 1)

    async def test_no_unshared_or_automatic_capture(self):
        self.start()
        self.provider.decisions.append(step())
        self.provider.replies.extend([reply(call("auto", "take_screenshot")),
                                      reply(call("offline", "take_screenshot")), reply(text="Please share the page.")])
        self.sample(INITIAL)
        await self.drain()
        self.send("source", source="", review=False)
        self.send("question", text="Check now")
        await self.drain()
        self.assertEqual(len(self.provider.requests), 3)
        self.assertTrue(all(not request["capture_available"] for _,request in self.provider.requests))
        self.assertFalse(self.results("capture_paper") + self.results("error"))

    async def test_explicit_view_survives_persistent_obstruction_without_enabling_marks(self):
        from test_vision import frame, paper as page
        self.start()
        original = page()
        changed = original.copy()
        changed[60:160, 55:100] = 150  # Cover the first term but leave the rest readable.
        changed[180:183, 310:345] = 34
        before, after = frame(original, 'jpeg'), frame(changed, 'jpeg')
        self.provider.replies.append(reply(text="First view."))
        self.send("question", text="Look", source="camera", image=before)
        await self.drain()
        self.provider.decisions.append(step(visibility="obstructed"))
        for _ in range(43):
            self.advance(3)
            self.send("sample", source="camera", image=after)
            await self.drain()
        self.assertEqual(self.session.observations.paper.last_clear, 0)
        self.assertEqual(len(self.provider.images), 1)
        self.assertEqual(len(self.provider.requests), 1)
        self.provider.replies.extend([reply(call('refresh', 'take_screenshot')), reply(text="Second view.")])
        self.send("question", text="Check this", source="camera", image=after)
        async with asyncio.timeout(2):
            while not self.results('capture_paper'):
                await asyncio.sleep(.005)
        key = self.results('capture_paper')[-1]['id']
        changed[220:223, 330:370] = 41
        fresh = frame(changed, 'jpeg')
        self.send("paper_snapshot", id=key, source="camera", image=fresh)
        await self.drain()
        for (history, request), image in zip(self.provider.requests[-2:], (after, fresh), strict=True):
            self.assertEqual(request["last_clear_age"], 129)
            self.assertEqual(request["frame_quality"], "possibly_obstructed")
            self.assertFalse(request["can_annotate"])
            self.assertIsNotNone(request["observation_id"])
            self.assertEqual(self.session.history.checkpoints[request["observation_id"]].image, image)
            self.assertEqual(history[-1]["content"][-1]["image_url"], image)
        self.assertIsNone(self.session.observations.paper.current)
        self.assertEqual(self.session.observations.paper.stable.image, before)
        self.assertEqual(json.loads(history[-2]["output"]), {
            "status": "captured", "quality": "possibly_obstructed", "observation_id": request["observation_id"]
        })
        self.assertFalse(self.results('error'))

    async def test_explicit_refresh_reports_missing_frame_and_timeout(self):
        self.start()
        key = await self.request()
        self.provider.replies.append(reply(text="The camera is paused."))
        self.send("paper_snapshot", id=key, source="camera", captureError="track_muted")
        await self.drain()
        history, request = self.provider.requests[-1]
        self.assertIsNone(request["observation_id"])
        self.assertFalse(request["capture_available"])
        self.assertEqual(request["capture_error"], "track_muted")
        self.assertEqual(json.loads(history[-1]["output"]), {"status":"failed","error":"track_muted"})
        self.provider.replies.extend([reply(call("again", "take_screenshot")), reply(text="Try again.")])
        self.send("question", text="Now?")
        async with asyncio.timeout(5):
            while len(self.provider.requests) < 4:
                await asyncio.sleep(.02)
        await self.drain()
        history, request = self.provider.requests[-1]
        self.assertEqual(json.loads(history[-1]["output"])["error"], "delivery_timeout")
        self.assertIsNone(request["observation_id"])
        self.assertEqual(self.session.history.images, 1)


class TestSpokenTurns(Lesson):
    async def test_deliberate_wait_keeps_context_and_leaves_the_floor_to_the_student(self):
        self.start()
        self.provider.replies.extend([reply(call("pause","wait")),reply(text="Why three?")])
        self.send("question",text="I think the answer is",spoken=True,questionId=1)
        await self.drain()
        self.assertEqual(len(self.provider.requests),1)
        request=self.provider.requests[0][1]
        self.assertTrue(request["spoken"] and request["can_wait"])
        self.assertFalse(request["reply_required"])
        self.assertTrue(self.results("question_end")[-1]["deferred"])
        self.assertTrue(self.results("state")[-1]["awaitingSpeech"])
        self.assertFalse(self.results("error") or self.results("reply") or self.results("phrase"))
        self.assertEqual(self.results("state")[-1]["work"],"")
        self.advance(5)
        self.assertTrue(self.session.timer.busy)
        self.send("question",text="negative three",spoken=True,questionId=2)
        await self.drain()
        self.assertIn("I think the answer is",json.dumps(self.provider.requests[1][0]))
        self.assertFalse(self.results("question_end")[-1]["deferred"])
        self.assertFalse(self.session.timer.busy)
        self.assertEqual(self.results("reply")[-1]["text"],"Why three?")

    async def test_deferred_speech_expires_and_does_not_trigger_a_retry(self):
        self.start()
        self.provider.replies.append(reply(call("pause","wait")))
        self.send("question",text="Let me think",spoken=True,questionId=1)
        await self.drain()
        self.advance(9)
        await self.drain()
        self.assertFalse(self.results("state")[-1]["awaitingSpeech"])
        self.assertEqual(len(self.provider.requests),1)

    async def test_ordinary_empty_response_is_not_a_pause(self):
        self.start()
        self.provider.replies.extend([reply(),reply(text="Yes, three.")])
        self.send("question",text="Is it three?",spoken=True,questionId=1)
        await self.drain()
        retry=self.provider.requests[1][1]
        self.assertTrue(retry["reply_required"])
        self.assertFalse(retry["can_wait"])
        self.assertFalse(self.results("question_end")[-1]["deferred"])
        self.assertEqual(self.results("reply")[-1]["text"],"Yes, three.")

    async def test_tool_names_are_scoped_to_current_question_and_clear_on_cancel(self):
        self.start()
        started=asyncio.Event()
        async def stream(history,suffix,*,on_tool,**kw):
            if not started.is_set():
                on_tool("keyword_search")
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    on_tool("create_artifact")
            on_tool("vector_search")
            return reply(text="A match.")
        self.provider.review=stream
        self.send("question",text="First",questionId=41)
        await asyncio.wait_for(started.wait(),1)
        self.assertEqual(self.results("state")[-1]["tool"],"Searching class files")
        self.send("question",text="Second",questionId=42)
        await self.drain()
        self.assertEqual([(e["workId"],e["tool"]) for e in self.results("state") if e["tool"]],
                         [(41,"Searching class files"),(42,"Finding related material")])
        self.assertEqual(self.results("state")[-1]["tool"],"")
        self.assertFalse(self.results("drawing") or self.results("error"))

    async def test_continuing_before_the_model_returns_keeps_both_parts(self):
        self.start()
        started=asyncio.Event()
        async def delayed(_):
            started.set()
            await asyncio.Future()
        self.provider.replies.extend([delayed,reply(text="Check the sign.")])
        self.send("question",text="I would multiply",spoken=True,questionId=3)
        await asyncio.wait_for(started.wait(),1)
        self.send("question",text="by three",spoken=True,questionId=4)
        await self.drain()
        history,request=self.provider.requests[-1]
        self.assertEqual(json.dumps(history).count("I would multiply"),1)
        self.assertEqual(request["question"],"by three")
        self.assertEqual([r["questionId"] for r in self.results("reply")],[4])
