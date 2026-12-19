"""Exercise the same tool messages and return values as the live provider."""

import json

from test_session_fixtures import INITIAL, Lesson, call, paper, reply


def write(key, block, version, kind, source):
    return call(key, "write_artifact", page_id="slopes", block_id=block,
                expected_revision=version, format=kind, source=source)


DIAGRAM = '<svg viewBox="0 0 20 20"><line x2="10" y2="10"/></svg>'
PAGE = call("page", "manage_page", page_id="slopes", title="Secant slope")


class TestTools(Lesson):
    async def ask(self, text, **kwargs):
        self.send("question", text=text, **kwargs)
        await self.drain()

    async def test_diagram_then_formula_and_bounded_repair_of_bad_edit(self):
        self.start()
        diagram = write("svg", "graph", 0, "svg", DIAGRAM)
        formula = write("formula", "slope", 0, "latex", r"\frac{y_2-y_1}{x_2-x_1}")
        self.provider.replies.extend([
            reply(PAGE, diagram, text="What does this slope show?"),
            reply(formula, formula, text="Can you connect the equation to the graph?"),
            reply(write("bad", "graph", 1, "latex", r"\frac{1")),
            reply(write("unsafe", "graph", 1, "svg", DIAGRAM.replace("line", "script"))),
            reply(call("remove", "remove_artifact", page_id="slopes",
                       block_id="graph", expected_revision=1)),
        ])
        await self.ask("Show a secant.")
        await self.ask("Show the equation.")
        await self.ask("Can the graph move?")
        revisions = self.results("pages")[-1]["pages"][0]["revisions"]
        self.assertEqual([len(rev) for rev in revisions], [1, 2])
        self.assertEqual(revisions[0][0], revisions[1][0])
        self.assertNotIn("<script", json.dumps(revisions))
        self.assertEqual(len(self.provider.requests), 4)
        self.assertEqual(self.provider.requests[-1][1]["trigger"], "repair")
        self.assertIn("unclosed", self.provider.requests[-1][0][-1]["output"])
        self.assertEqual(len(self.results("error")), 1)
        await self.ask("Remove only the graph.")
        revised = self.results("pages")[-1]["pages"][0]["revisions"]
        self.assertEqual(revised[-1], [revisions[1][1]])
        history = self.provider.requests[-1][0]
        outputs = [item["call_id"] for item in history if item.get("type") == "function_call_output"]
        self.assertEqual(outputs.count("formula"), 1)

    async def test_unbalanced_latex_returns_a_repairable_error_and_keeps_the_last_revision(self):
        self.start()
        self.provider.replies.extend([
            reply(PAGE, write("ok", "slope", 0, "latex", r"\frac{a}{b}"), text="Here is the slope."),
            reply(write("bad", "slope", 1, "latex", r"\left( \frac{a}{b")),
            reply(write("fix", "slope", 1, "latex", r"\left( \frac{a}{b} \right)"), text="Wrapped."),
        ])
        await self.ask("Show the slope.")
        await self.ask("Wrap it.")
        history, request = self.provider.requests[-1]
        self.assertEqual(request["trigger"], "repair")
        self.assertIn("unclosed", history[-1]["output"])
        revisions = self.results("pages")[-1]["pages"][0]["revisions"]
        self.assertEqual([rev[0]["source"] for rev in revisions],
                         [r"\frac{a}{b}", r"\left( \frac{a}{b} \right)"])
        self.assertFalse(self.results("error"))

    async def test_slider_joins_the_page_and_later_blocks_keep_it(self):
        self.start()
        slider = '<input type="range"><script>document.querySelector("input").oninput=()=>{}</script>'
        self.provider.replies.extend([
            reply(PAGE, write("svg", "graph", 0, "svg", DIAGRAM), write("html", "h", 0, "html", slider)),
            reply(write("limit", "limit", 0, "latex", r"\lim_{h\to 0}(2+h)=2")),
        ])
        await self.ask("Let me move the point.")
        await self.ask("What is the limit?")
        first, second = self.results("pages")[-1]["pages"][0]["revisions"][-2:]
        self.assertEqual([block["format"] for block in second], ["svg", "html", "latex"])
        self.assertEqual(first[1], second[1])
        self.assertEqual(second[1]["source"], slider)

    async def test_page_then_drawing_then_speech_in_separate_responses(self):
        self.start()
        self.provider.replies.extend([
            reply(PAGE),
            reply(write("svg", "graph", 0, "svg", DIAGRAM)),
            reply(text="What does this slope show?"),
        ])
        await self.ask("Show a secant.")
        self.assertEqual([request[1]["trigger"] for request in self.provider.requests],
                         ["direct", "continue", "continue"])
        self.assertEqual(len(self.results("pages")[-1]["pages"][0]["revisions"]), 1)
        self.assertEqual([event["text"] for event in self.results("reply")], ["What does this slope show?"])

    async def test_drawings_without_speech_stop_at_the_step_limit(self):
        self.start()
        self.provider.replies.extend(
            reply(PAGE) if n == 0 else reply(write(f"w{n}", "graph", n - 1, "svg", DIAGRAM))
            for n in range(3))
        self.provider.replies.append(reply(text="What changes as the points approach?"))
        await self.ask("Show a secant.")
        self.assertEqual(len(self.provider.requests), 4)
        self.assertEqual(self.provider.requests[-1][1]["trigger"], "answer")
        self.assertEqual(len(self.results("reply")), 1)
        self.assertFalse(self.results("error"))

    async def test_long_note_asks_the_tutor_to_shorten_it(self):
        self.start()
        self.provider.replies.extend([
            reply(call("long", "update_problem", problem_id="q1", note="word " * 51)),
            reply(call("short", "update_problem", problem_id="q1", note="Fixed the sign.")),
            reply(text="I marked the change."),
        ])
        await self.ask("Note it.")
        self.assertEqual(self.results("reply")[-1]["text"], "I marked the change.")
        history, request = self.provider.requests[-2]
        self.assertEqual(request["trigger"], "repair")
        self.assertIn("50 words", history[-1]["output"])
        self.assertEqual(self.session.tools.book.problems["q1"]["notes"], ["Fixed the sign."])

    async def test_problem_return_restores_page_and_notes_without_copying_photo(self):
        self.start()
        async def mark_answer(_):
            image = self.provider.requests[-1][1]["observation_id"]
            return reply(PAGE, call("four", "update_problem", problem_id="q4", description="Four",
                                    page_ids=["slopes"], note="Asked about slope."),
                         call("mark", "annotate_paper", observation_id=image, svg=DIAGRAM),
                         text="Look at this slope.")

        self.provider.replies.extend([
            mark_answer,
            reply(call("page7", "manage_page", page_id="limits", title="Limits"),
                  call("seven", "update_problem", problem_id="q7", page_ids=["limits"]),
                  text="Number seven is about limits."),
            reply(call("back", "update_problem", problem_id="q4"),
                  call("inspect", "inspect", kind="problem", id="q4")),
            reply(text="Which two points would you use?"),
        ])
        await self.ask("Start at number four", source="camera", image=paper(INITIAL))
        await self.ask("Now seven", source="camera", image=paper(INITIAL))
        await self.ask("Go back to four", source="camera", image=paper(INITIAL))
        self.assertEqual(self.results("pages")[-1]["active"], "slopes")
        self.assertEqual(self.results("state")[-1]["problem"], "Four")
        self.assertEqual(self.results("overlay")[-1]["svg"], "")
        history, request = self.provider.requests[-1]
        self.assertEqual(request["trigger"], "inspect")
        result = json.loads(history[-1]["output"])
        self.assertEqual(result["notes"], ["Asked about slope."])
        self.assertEqual(len(result["checkpoint_ids"]), 1)
        self.assertEqual(json.dumps(history).count("data:image"), 1)
        self.assertFalse(self.results("error"))

    async def test_speech_held_by_a_drawing_follows_it_once(self):
        self.start()
        async def speak(send):
            send("Look here.")
            return {**reply(PAGE, write("svg", "graph", 0, "svg", DIAGRAM),
                            text="Look here. This is the secant."), "unspoken": "This is the secant."}

        self.provider.replies.append(speak)
        await self.ask("Draw it.")
        order = [(e["type"], e.get("text")) for e in self.events
                 if e["type"] in ("phrase", "pages", "reply")]
        self.assertEqual([kind for kind, _ in order][-3:], ["pages", "phrase", "reply"])
        self.assertEqual([text for kind, text in order if kind == "phrase"],
                         ["Look here.", "This is the secant."])
        self.assertTrue(self.results("reply")[-1]["streamed"])

    async def test_interrupt_keeps_only_played_part_and_stops_pending_stream(self):
        self.start()
        async def speak(send):
            send("Look at the denominator.")
            return reply(text="Look at the denominator. What happens at zero?")

        self.provider.replies.extend([speak, reply(text="Let us take it slowly.")])
        await self.ask("Help?")
        self.assertTrue(self.results("reply")[-1]["streamed"])
        self.advance(1)
        self.send("playback", state="start")
        self.advance(.6)
        stops = len(self.results("stop_audio"))
        self.send("speaking", active=True)
        self.assertEqual(len(self.results("stop_audio")), stops)
        self.advance(2)
        self.send("playback", state="interrupted", heard="Look at")
        self.send("speaking", active=False)
        await self.ask("No")
        history, request = self.provider.requests[-1]
        self.assertIn("Student heard only: Look at", json.dumps(history))
        self.assertEqual(request["timing"]["since_tutor_speech"], 2)
        self.assertEqual(request["timing"]["since_reply_generated"], 3.6)
        self.assertIsNone(self.provider.requests[0][1]["timing"]["since_reply_generated"])
        self.assertEqual(request["timing"]["since_student_speech"], 0)
        self.session.close()
        metrics = self.results("metrics")[-1]["summary"]
        self.assertEqual(metrics["timing"]["tutor_speaking"], .6)
        self.assertEqual(metrics["counters"]["interruptions"], 1)
        self.assertNotIn("Look at", json.dumps(metrics))

    async def test_progress_precedes_artifact_and_final_reply_only_once(self):
        self.start()
        async def draw(history, suffix, *, on_phrase, on_tool, mode):
            on_tool('manage_page')
            on_tool('write_artifact')
            return reply(PAGE, write('svg','graph',0,'svg',DIAGRAM),text="What changed?")
        self.provider.review=draw
        await self.ask("Can you show me?")
        order=[e["type"] for e in self.events if e["type"] in ("drawing","pages","reply")]
        self.assertEqual(order,["drawing","pages","pages","reply"])
        self.assertNotIn("sketch that",json.dumps(self.session.history.items))
        self.assertFalse(self.results('reply')[-1]['streamed'])

    async def test_no_drawing_notice_for_automatic_reviews(self):
        self.start()
        async def check(history, suffix, *, on_phrase, on_tool, mode):
            on_tool("wait")
            return reply(call('silence','wait'))
        self.provider.review=check
        from test_session_fixtures import step
        self.provider.decisions.append(step())
        self.sample(INITIAL)
        await self.drain()
        self.assertFalse(self.results('drawing') + self.results('error'))

    async def test_drawing_announcement_only_on_first_visual_of_lesson(self):
        self.start()
        async def draw(history,suffix,*,on_phrase,on_tool, mode):
            on_tool("write_artifact")
            return reply(text="What does the new segment represent?")
        self.provider.review=draw
        await self.ask("Draw a graph")
        await self.ask("Add a tangent")
        self.assertEqual(len(self.results("drawing")),1)
        self.assertEqual(len(self.results("reply")),2)

    async def test_final_answer_after_an_empty_response_is_bounded(self):
        self.start()
        self.provider.replies.extend([reply(), reply(), reply(text="Unexpected replay")])
        await self.ask("Check this line")
        self.assertEqual([r["trigger"] for _,r in self.provider.requests], ["direct", "answer"])
        self.assertEqual(self.results("error")[-1]["code"], "empty_reply")
        self.assertTrue(self.results("error")[-1]["retryable"])
        self.assertEqual(json.dumps(self.session.history.items).count("Check this line"), 1)

    async def test_plain_answer_is_not_suppressed_by_a_stray_wait(self):
        self.start()
        self.provider.replies.append(reply(call("quiet", "wait"), text="Can you check the sign?"))
        await self.ask("How about now?")
        self.assertEqual(self.results("reply")[-1]["text"], "Can you check the sign?")
        self.assertIsNone(self.session.feedback.pending)
