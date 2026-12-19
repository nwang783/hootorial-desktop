"""The Hootorial-funded image check service. Fake accounts and a fake OpenAI route."""
import asyncio
import json
import os
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx
import pytest

from engine import providers
from engine.providers import decisions
from service import app as service

IMAGE = "data:image/jpeg;base64,AAAA"
ANSWERS = [
    {"name": "visibility", "type": "choice", "choice": "clear"},
    {"name": "activity", "type": "choice", "choice": "paused"},
    {"name": "progress", "type": "choice", "choice": "completed_step"},
    {"name": "problem", "type": "choice", "choice": "same"},
    {"name": "meaningful", "type": "predicate", "probability": 0.9},
    {"name": "checkpoint", "type": "predicate", "probability": 0.8},
]
USAGE = {"input_tokens": 2000, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}}


@pytest.fixture
def desk(monkeypatch):
    seen = []

    def openai(request):
        seen.append(request)
        return httpx.Response(200, json={"answers": ANSWERS, "usage": USAGE})

    def verify(token):
        if not token.startswith("student-"):
            raise ValueError
        return token

    monkeypatch.setenv("OPENAI_API_KEY", "owner-key")
    monkeypatch.setattr(service, "transport", httpx.MockTransport(openai))
    monkeypatch.setattr(service, "verify", verify)
    monkeypatch.setattr(service, "meter", service.Meter())
    return TestClient(service.app), seen


def post(client, token="student-1", **body):
    return client.post("/v1/decisions", json={"current": IMAGE, **body},
                       headers={"Authorization": f"Bearer {token}"})


def test_signed_in_student_gets_answers_and_the_owner_key_stays_on_the_server(desk):
    client, seen = desk
    reply = post(client, previous=IMAGE)
    assert reply.status_code == 200 and "owner-key" not in reply.text
    assert decisions.parse(reply.json())["progress"] == "completed_step"
    sent = json.loads(seen[0].content)
    assert seen[0].headers["authorization"] == "Bearer owner-key"
    assert sent["model"] == "gpt-6-luna" and sent["questions"] == decisions.QUESTIONS


def test_no_account_or_bad_image_never_reaches_openai(desk):
    client, seen = desk
    assert post(client, token="guest").status_code == 401
    assert client.post("/v1/decisions", json={"current": IMAGE}).status_code == 401
    assert post(client, current="https://example.com/a.jpg").status_code == 400
    assert post(client, questions=[{"name": "x"}], input="Write an essay").status_code == 200
    assert json.loads(seen[0].content)["questions"] == decisions.QUESTIONS
    assert len(seen) == 1


def test_daily_caps_stop_one_student_and_then_everyone(desk, monkeypatch):
    client, seen = desk
    monkeypatch.setattr(service, "USER_CAP", 0.0013)  # reserve 0.001, settle at 0.0002
    assert [post(client).status_code for _ in range(3)] == [200, 200, 429]
    assert post(client, token="student-2").status_code == 200
    monkeypatch.setattr(service, "TOTAL_CAP", 0.0015)
    assert post(client, token="student-3").status_code == 429
    assert len(seen) == 3


def test_openai_failure_is_not_passed_to_the_student(desk, monkeypatch):
    client, _ = desk
    failure = httpx.MockTransport(lambda r: httpx.Response(401, json={"error": {"message": "sk-owner"}}))
    monkeypatch.setattr(service, "transport", failure)
    reply = post(client)
    assert reply.status_code == 503 and "sk-owner" not in reply.text


class Account:
    signed_in = True

    def token(self):
        return "student-1"


def test_desktop_uses_the_service_only_when_signed_in_and_without_a_local_key(desk, monkeypatch):
    client, seen = desk
    monkeypatch.setattr(providers, "_account", Account())
    with patch.dict(os.environ, {"HOOT_DECISIONS_URL": "http://127.0.0.1:8787"}, clear=True):
        assert providers.status()["decisions"] and providers.status()["hosted"]
        route = httpx.MockTransport(lambda r: httpx.Response(
            (reply := client.post(r.url.path, content=r.content, headers=dict(r.headers))).status_code,
            json=reply.json()))
        original = httpx.AsyncClient
        with patch("httpx.AsyncClient", side_effect=lambda **o: original(**{**o, "transport": o.get("transport") or route})):
            provider = providers.Provider("developer")
            provider._ready = True
            result = asyncio.run(provider.decide(None, IMAGE))
        assert result["visibility"] == "clear" and len(seen) == 1
        monkeypatch.setattr(Account, "signed_in", False)
        assert not providers.status()["decisions"]
    with patch.dict(os.environ, {"HOOT_DECISIONS_URL": "http://example.com"}, clear=True):
        assert not providers.status()["hosted"]


@pytest.mark.skipif(os.getenv("HOOT_TEST_EMULATORS") != "1", reason="Start the Firebase emulators.")
def test_real_emulator_token_is_accepted_and_a_forged_one_is_not(desk, monkeypatch):
    from engine.materials import firebase
    client, _ = desk
    monkeypatch.setenv("FIREBASE_AUTH_EMULATOR_HOST", f"127.0.0.1:{firebase.AUTH}")
    monkeypatch.setattr(service, "verify", None)
    account = firebase.sign_in("register", f"watch-{os.getpid()}@example.test", "a-test-password-1")
    assert post(client, token=account.token()).status_code == 200
    assert post(client, token=account.token()[:-6] + "forged").status_code == 401


def test_concurrent_reservations_survive_a_restart(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setattr(service, "USER_CAP", service.UNPRICED)
    path = tmp_path / "meter.sqlite3"
    first, second = service.Meter(path), service.Meter(path)

    def attempt(meter):
        try:
            return meter.reserve("student")
        except service.HTTPException as error:
            assert error.status_code == 429
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, [first, second]))
    assert results.count(None) == 1
    assert attempt(service.Meter(path)) is None


def test_bad_input_and_malformed_success_do_not_echo_content(desk, monkeypatch):
    client, seen = desk
    response = post(client, current=["private-image"])
    assert response.status_code == 400 and "private-image" not in response.text and not seen
    monkeypatch.setattr(service, "transport", httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    assert post(client).status_code == 503
