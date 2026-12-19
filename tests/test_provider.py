"""Synthetic Responses SSE and Decisions fixtures. No network or real credentials."""

import asyncio
import json
import os
import time
import unittest
from unittest.mock import patch

import httpx

from engine import providers
from engine.providers import Provider, ProviderError, plan
from engine.providers.usage import DECISIONS, TUTORS, usage


def sse(*events):
    data = "".join(f"data: {json.dumps(event)}\r\n\r\n" for event in events)
    return httpx.Response(200, text=data, headers={"content-type": "text/event-stream"})


def completed(*items):
    return {"type": "response.completed", "response": {
        "status": "completed", "usage": USAGE, "output": list(items)}}


def delta(text):
    return {"type": "response.output_text.delta", "delta": text}


USAGE = {"input_tokens": 1000, "output_tokens": 40,
         "input_tokens_details": {"cached_tokens": 600, "cache_write_tokens": 300}}
CALL = {"type": "function_call", "namespace": "hoot", "call_id": "call_one",
        "name": "wait", "arguments": '{}'}
PREVIOUS = "data:image/jpeg;base64,QUFB"
CURRENT = "data:image/jpeg;base64,QkJC"
ANSWERS = [{"name": key, "type": "choice", "choice": value} for key, value in
           [("problem", "same"), ("progress", "completed_step"),
            ("activity", "paused"), ("visibility", "clear")]] + [
    {"name": "checkpoint", "type": "predicate", "probability": .05},
    {"name": "meaningful", "type": "predicate", "probability": .80}]


class TestLive(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "OPENAI_API_KEY": "developer", "HOOT_DECISIONS_KEY": "vision",
            "HOOT_ENABLE_PLAN": "1", "HOOT_TUTOR_MODEL": TUTORS[0],
        }, clear=True))
        self.requests, self.responses = [], []
        self.enterContext(patch("httpx.AsyncClient", side_effect=self.client))
        plan.forget()
        self.addCleanup(plan.forget)

    def client(self, original=httpx.AsyncClient, **options):
        return original(transport=httpx.MockTransport(self.handle), **options)

    def handle(self, request):
        self.requests.append(request)
        if request.url.path == "/v1/models":
            self.assertEqual(request.method, "GET")
            return httpx.Response(200, json={
                "data": [{"id": TUTORS[0]}],
                "models": [{"slug": TUTORS[0], "visibility": "list", "context_window": 500000}],
            })
        return self.responses.pop(0)

    async def setup_live(self, mode="developer"):
        if mode == "plan":
            plan._active.update(label="Student", access="student", expires=time.monotonic() + 900)
        provider = Provider(mode)
        await provider.setup()
        return provider

    async def test_status_and_preflight_do_not_spend(self):
        os.environ.clear()
        self.assertFalse(providers.status()["developer"])
        self.assertFalse(providers.status()["connected"])
        with self.assertRaises(ProviderError):
            await Provider("developer").setup()
        with self.assertRaises(ProviderError):
            await Provider("plan").setup()
        with self.assertRaises(ProviderError):
            await Provider("developer").review([], "direct")
        self.assertEqual(self.requests, [])

    async def test_wrong_model_and_unavailable_model(self):
        os.environ["HOOT_TUTOR_MODEL"] = "unverified"
        with self.assertRaises(ProviderError):
            await self.setup_live()
        self.assertEqual(self.requests, [])
        os.environ["HOOT_TUTOR_MODEL"] = TUTORS[1]
        with self.assertRaises(ProviderError):
            await self.setup_live()
        self.assertEqual(len(self.requests), 1)

    async def test_session_key_and_payload_limits_before_transport(self):
        from engine.providers.transport import enforce_size
        os.environ.clear()
        self.assertFalse(providers.status()["developer"])
        os.environ["OPENAI_API_KEY"] = "process-only"
        self.assertTrue(providers.status()["developer"])
        provider = await self.setup_live()
        self.assertEqual(self.requests[0].headers["Authorization"], "Bearer process-only")
        parts = [{"type": "input_image", "image_url": CURRENT}] * 1501
        with self.assertRaises(ProviderError) as failure:
            await provider.review([{"role": "user", "content": parts}], "direct")
        self.assertEqual(failure.exception.code, "context")
        self.assertEqual(len(self.requests), 1)
        with self.assertRaises(ProviderError):
            await enforce_size(httpx.Request("POST", "https://example.invalid",
                                            headers={"Content-Length": "512000001"}))

    async def test_reject_out_of_scope_input(self):
        for invalid in ({"role": "system", "content": "no"},
                        {"role": "user", "content": [{"type": "input_audio"}]},
                        {"role": "user", "content": [{"type": "input_image",
                                                     "image_url": "https://example.invalid"}]}):
            provider = await self.setup_live()
            with self.assertRaises(ProviderError):
                await provider.review([invalid], "direct")
        self.assertTrue(all(r.method == "GET" for r in self.requests))

    async def test_decisions_preserves_images_and_uses_developer_key_even_for_plan(self):
        provider = await self.setup_live("plan")
        self.responses.append(httpx.Response(200, json={"answers": ANSWERS, "usage": USAGE}))
        info = await provider.decide(PREVIOUS, CURRENT)
        self.assertEqual(info["progress"], "completed_step")
        self.assertEqual(info["checkpoint"], .05)
        self.assertAlmostEqual(info["usage"]["estimated_usd"], (10 + 6 + 37.5) / 1e6)
        request = self.requests[-1]
        self.assertEqual(request.headers["Authorization"], "Bearer vision")
        self.assertEqual(str(request.url), "https://api.openai.com/v1/decisions")
        body = json.loads(request.content)
        self.assertEqual(body["model"], DECISIONS)
        self.assertEqual([part["image_url"] for part in body["input"][0]["content"]
                          if part["type"] == "input_image"], [PREVIOUS, CURRENT])
        self.assertEqual(len(body["questions"]), 6)

    async def test_decisions_invalid_predictions_never_become_positive_or_negative_evidence(self):
        provider = await self.setup_live()
        for answer in ({"type": "refusal", "name": "meaningful"},
                       {"type": "predicate", "name": "meaningful", "probability": 1.1},
                       ANSWERS[0]):
            self.responses.append(httpx.Response(200, json={"answers": ANSWERS[:-1] + [answer]}))
            with self.assertRaises(ProviderError):
                await provider.decide(None, CURRENT)
        self.responses.append(sse(delta("Yes."), completed()))
        self.assertEqual((await provider.review([], "direct"))["text"], "Yes.")

    async def test_developer_stream_phrases_and_history(self):
        provider = await self.setup_live()
        self.responses.append(sse(delta("Take one"), delta(" step. Wh"), delta("at changed?"),
                                  completed()))
        history = [{"role": "user", "content": [{"type": "input_image", "image_url": CURRENT,
                                                 "detail": "high"}]}, CALL,
                   {"type": "function_call_output", "call_id": "call_one", "output": "{}"}]
        heard = []
        result = await provider.review(history, "latest", on_phrase=heard.append)
        self.assertEqual(result["text"], "Take one step. What changed?")
        self.assertEqual(heard, ["Take one step.", "What changed?"])
        self.assertIn("first_token_ms", result["usage"])
        self.assertAlmostEqual(result["usage"]["estimated_usd"], (800 + 240 + 3000 + 1600) / 1e6)
        req = self.requests[-1]
        self.assertEqual(req.headers["Authorization"], "Bearer developer")
        body = json.loads(req.content)
        self.assertEqual(body["input"][1:-1], history)
        self.assertEqual(body["input"][-1], {"role": "user", "content": "latest"})
        self.assertEqual(body["input"][0]["role"], "developer")
        self.assertEqual(body["max_output_tokens"], 8192)

    async def test_phrases_after_a_call_are_held_until_completion(self):
        provider = await self.setup_live()
        self.responses.append(sse(delta("Look here. Th"),
                                  {"type": "response.output_item.added", "item": CALL},
                                  delta("is is it. Now?"), completed(CALL)))
        heard = []
        result = await provider.review([], "direct", on_phrase=heard.append)
        self.assertEqual(heard, ["Look here."])
        self.assertEqual(result["unspoken"], "This is it. Now?")

    async def test_plan_stream_and_review_actions(self):
        provider = await self.setup_live("plan")
        self.assertEqual(provider.window, 500000)
        item = {"type": "reasoning", "id": "rs_x", "encrypted_content": "opaque", "summary": []}
        self.responses.append(sse({"type": "response.output_item.done", "item": CALL},
                                  {"type": "response.function_call_arguments.delta",
                                   "delta": '{"private": "never speak."}'},
                                  completed(item, CALL, CALL)))
        heard = []
        result = await provider.review([], "review", on_phrase=heard.append)
        self.assertEqual(result["reasoning"], [item])
        self.assertEqual(heard, [])
        self.assertEqual(result["calls"], [{"id": "call_one", "name": "wait",
                                            "args": {}}])
        self.assertNotIn("estimated_usd", result["usage"])
        req = self.requests[-1]
        self.assertEqual(str(req.url), "https://api.openai.com/v1/responses")
        self.assertEqual(req.headers["Authorization"], "Bearer student")
        body = json.loads(req.content)
        self.assertEqual(set(body), {"model", "reasoning", "stream", "store", "include", "tools", "input"})
        self.assertEqual(body["include"], ["reasoning.encrypted_content"])
        self.assertEqual(body["model"], "gpt-6.3-astra")
        self.assertEqual(body["reasoning"], {"effort":"low"})
        self.assertTrue(body["stream"])
        self.assertFalse(body["store"])
        namespace, = body["tools"]
        self.assertEqual(namespace["type"], "namespace")
        self.assertEqual(namespace["name"], "hoot")
        self.assertEqual({tool["name"] for tool in namespace["tools"]}, {
            "wait", "update_problem", "correct_step"})
        for tool in namespace["tools"]:
            props = tool["parameters"]
            self.assertEqual(list(props["properties"]), props["required"])
            self.assertFalse(props["additionalProperties"])

    async def test_plan_limit_after_start_halts_requests(self):
        provider = await self.setup_live("plan")
        self.responses.append(sse({"type": "response.failed", "response": {"error": {
            "code": "subscription_sharing_usage_limit_exceeded", "message": "private details"}}}))
        for _ in range(2):
            with self.assertRaises(ProviderError) as error:
                await provider.review([], "direct")
            self.assertEqual(error.exception.code, "limit")
            self.assertNotIn("private", str(error.exception))
        with self.assertRaises(ProviderError):
            await provider.decide(None, CURRENT)
        self.assertEqual(len(self.requests), 2)

    async def test_plan_revoked_and_old_providers_cannot_use_new_account(self):
        provider = await self.setup_live("plan")
        self.responses.append(httpx.Response(401, json={"detail": "secret"}))
        with self.assertRaises(ProviderError) as error:
            await provider.review([], "direct")
        self.assertEqual(error.exception.code, "auth")
        self.assertFalse(providers.status()["connected"])
        next_user = await self.setup_live("plan")
        plan.forget()
        await self.setup_live("plan")
        with self.assertRaises(ProviderError):
            await next_user.review([], "direct")
        self.assertEqual(len(self.requests), 4)

    async def test_cancel_during_stream_does_not_commit(self):
        opened, closed = asyncio.Event(), asyncio.Event()

        class Pending(httpx.AsyncByteStream):
            async def __aiter__(self):
                opened.set()
                yield b'data: {"type":"response.output_text.delta","delta":"Wait"}\n\n'
                await asyncio.Event().wait()

            async def aclose(self):
                closed.set()

        provider = await self.setup_live()
        self.responses.append(httpx.Response(200, stream=Pending()))
        heard = []
        task = asyncio.create_task(provider.review([], "direct", on_phrase=heard.append))
        await asyncio.wait_for(opened.wait(), 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(closed.is_set())
        self.assertFalse(heard)

    async def test_incomplete_response_never_runs_tools_or_speaks_source(self):
        provider = await self.setup_live()
        heard = []
        for terminal in ({"type": "response.incomplete"}, {"type": "comment"}):
            self.responses.append(sse(delta("<svg>secret. </svg>"),
                                      {"type": "response.output_item.done", "item": CALL}, terminal))
            with self.assertRaises(ProviderError) as error:
                await provider.review([], "review", on_phrase=heard.append)
            self.assertEqual(error.exception.code, "interrupted")
        self.assertFalse(heard)

    def test_unreported_usage_and_long_context(self):
        self.assertEqual(usage(None, DECISIONS), {})
        self.assertEqual(usage({"input_tokens": 2}, TUTORS[0]), {"input_tokens": 2})
        long = usage({**USAGE, "input_tokens": 300000}, "gpt-6.2-sol")
        self.assertAlmostEqual(long["estimated_usd"], (299100 * 4 + 120 + 1500 + 600) / 1e6)

    async def test_network_and_server_errors_preserve_reason_without_payloads(self):
        provider = await self.setup_live("plan")
        self.responses.extend([httpx.Response(503, json={"error":{"message":"private text"}}),
                               sse({"type":"response.failed","response":{"error":{
                                   "code":"server_error","message":"private text"}}})])
        for reason in ("503", "during the reply"):
            with self.assertRaises(ProviderError) as caught:
                await provider.review([], "direct")
            self.assertIn(reason, str(caught.exception))
            self.assertNotIn("private text", str(caught.exception))
        for exc, reason in [(httpx.ConnectError("private text"), "connect to"),
                            (httpx.ReadError("private text"), "connection closed")]:
            with patch.object(self, "handle", side_effect=exc):
                with self.assertRaises(ProviderError) as caught:
                    await provider.review([], "direct")
                self.assertIn(reason, str(caught.exception))
                self.assertNotIn("private text", str(caught.exception))

    async def test_override_model_and_effort_without_switching_billing(self):
        self.assertEqual(Provider("plan").effort, "low")
        with self.assertRaises(ProviderError):
            await Provider("plan", effort="bogus").setup()
        provider = Provider("developer", model="gpt-6.2-sol", effort="medium")
        self.responses.append(sse(completed()))
        provider._ready = True
        await provider.review([], "direct")
        body = json.loads(self.requests[-1].content)
        self.assertEqual(body["reasoning"], {"effort":"medium"})
        self.assertEqual(body["model"], "gpt-6.2-sol")
        self.assertAlmostEqual(usage({**USAGE,"input_tokens":300000},"gpt-6.3-astra")["estimated_usd"],
                               (299100*16+600*.80+300*20+40*60)/1e6)

    async def test_fast_mode_is_explicit_and_usage_uses_the_returned_tier(self):
        for mode in ("developer", "plan"):
            provider = await self.setup_live(mode)
            self.responses.append(sse(completed()))
            normal = await provider.review([], "normal")
            self.assertEqual(json.loads(self.requests[-1].content).get("service_tier","default"), "default")
            fast = Provider(mode,speed="fast")
            await fast.setup()
            for tier in ("fast","priority","default"):
                event = completed()
                event["response"]["service_tier"] = tier
                self.responses.append(sse(event))
                result = await fast.review([], "fast")
                self.assertEqual(json.loads(self.requests[-1].content)["service_tier"], "priority" if mode == "plan" else "fast")
                if mode == "plan":
                    self.assertNotIn("estimated_usd",result["usage"])
                else:
                    self.assertAlmostEqual(result["usage"]["estimated_usd"],
                                           normal["usage"]["estimated_usd"]*(1 if tier=="default" else 2))
        with self.assertRaises(ProviderError):
            Provider("plan",speed="invalid")

    async def test_drawing_progress_uses_tool_start_before_arguments(self):
        provider = await self.setup_live('plan')
        call = {**CALL, 'name':'write_artifact', 'arguments':'{}'}
        self.responses.append(sse(
            {"type":"response.output_item.added","item":call},
            {"type":"response.function_call_arguments.delta","delta":"private arguments"},
            {"type":"response.output_item.added","item":call},
            delta("Here it is. "),completed(call)))
        events=[]
        result=await provider.review([], 'direct', on_phrase=events.append, on_tool=events.append)
        self.assertEqual(events,["write_artifact"])
        self.assertEqual(result["text"],"Here it is.")
        self.assertEqual(result["unspoken"],"Here it is.")

    async def test_no_advertised_fast_tier_prevents_inference(self):
        plan._active.update(label="Student",access="student",expires=time.monotonic()+900)
        def catalog(req):
            self.assertEqual(req.method,"GET")
            return httpx.Response(200,json={"models":[{"slug":TUTORS[0],"visibility":"list","service_tiers":[]}]})
        with patch.object(self, "handle", catalog):
            with self.assertRaisesRegex(ProviderError,"Choose Standard"):
                await Provider("plan",speed="fast").setup()

    async def test_markdown_after_spoken_prefix_is_held_instead_of_dropped(self):
        provider = await self.setup_live()
        self.responses.append(sse(delta("Imagine a combination lock. "),
                                  delta("- *"), delta("*Checking:** Try a code.\n"),
                                  delta("- **Solving:** Find a code.\n\nWhy?"), completed()))
        heard = []
        result = await provider.review([], "direct", on_phrase=heard.append)
        self.assertEqual(heard, ["Imagine a combination lock."])
        self.assertEqual(result["unspoken"], "- **Checking:** Try a code.\n- **Solving:** Find a code.\n\nWhy?")
        self.assertEqual(result["text"], heard[0]+" "+result["unspoken"])

    async def test_spoken_wait_and_streamed_tool_names(self):
        from engine.providers.tools import NAMES
        from engine.session.review import TOOL_LABELS
        self.assertEqual(set(TOOL_LABELS), NAMES-{"wait"})
        provider=await self.setup_live("plan")
        first={**CALL,"name":"inspect"}
        second={**CALL,"name":"manage_page","call_id":"second"}
        self.responses.append(sse(
            {"type":"response.output_item.added","item":first},
            {"type":"response.output_item.done","item":first},
            {"type":"response.output_item.added","item":{**first,"namespace":"unknown","call_id":"bad"}},
            {"type":"response.function_call_arguments.delta","delta":"private content"},
            {"type":"response.output_item.added","item":second},completed(first,second)))
        progress=[]
        await provider.review([], "voice", mode="spoken",on_tool=progress.append)
        self.assertEqual(progress,["inspect","manage_page"])
        body=json.loads(self.requests[-1].content)
        self.assertIn("wait",{a["name"] for a in body["tools"][0]["tools"]})
        self.assertIn("can_wait",body["input"][0]["content"])

    async def test_direct_question_has_no_wait_and_final_pass_has_no_tools(self):
        provider = await self.setup_live("plan")
        self.responses.extend([sse(delta("A hint."), completed()) for _ in range(2)])
        await provider.review([], "direct", mode="direct")
        actions = json.loads(self.requests[-1].content)["tools"][0]["tools"]
        self.assertNotIn("wait", {a["name"] for a in actions})
        self.assertIn("take_screenshot", {a["name"] for a in actions})
        await provider.review([], "answer", mode="answer")
        body = json.loads(self.requests[-1].content)
        self.assertEqual(body["tools"], [])
        self.assertIn("Respond now", body["input"][0]["content"])

    async def test_study_tools_and_frozen_preferences_in_live_request(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from engine.materials.guest import Guest
        from engine.study import Study
        with TemporaryDirectory() as root:
            student=Guest(Path(root))
            student.add(dict(id="a",type="class",name="Algebra",course=""),None)
            service=Study(Path(root)/"study.sqlite3")
            provider=await self.setup_live("plan")
            service.memory.save_rule(student.owner,"","Use short hints.")
            service.memory.save_rule(student.owner,"a","Start with graphs.")
            service.memory.save_rule(student.owner,"b","Other subject.")
            provider.study=service.lesson(student,"Algebra")
            bodies=[]
            for _ in range(2):
                self.responses.append(sse(delta("A hint."), completed()))
                await provider.review([],"direct",mode="direct")
                bodies.append(json.loads(self.requests[-1].content))
                if len(bodies)==1:
                    provider.study.remember("class","Use number lines.","Start with graphs.")
            assert bodies[0]["input"][0] == bodies[1]["input"][0]
            prompt=bodies[0]["input"][0]["content"]
            assert "Start with graphs." in prompt and "Use short hints." in prompt
            assert "Other subject." not in prompt and "Use number lines." not in prompt
            assert {"keyword_search","vector_search","search_topics","record_topic","remember_preference"} <= {
                t["name"] for t in bodies[0]["tools"][0]["tools"]}
            for tool in bodies[0]["tools"][0]["tools"]:
                if tool["name"] in ("keyword_search","vector_search","search_topics"):
                    assert list(tool["parameters"]["properties"])==["query","offset"]
            assert "Use number lines." in service.lesson(student,"Algebra").preferences
