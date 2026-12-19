"""Exercise the development profile, real Firebase rules and loopback service."""
import asyncio
import os
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest

from engine import application, providers
from engine.materials import Library, firebase
from engine.providers.demo import PORT
from engine.settings import LOCAL_DEV
from test_session_fixtures import INITIAL, paper


@pytest.mark.asyncio
async def test_shared_profile_cannot_restore_or_connect_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(application, "LOCAL_DEV", False)
    monkeypatch.setattr(application, "load_settings", lambda: None)
    monkeypatch.setenv("HOOT_ENABLE_PLAN", "1")
    account = Mock(owner="shared", email=firebase.GOOGLE_TEST_EMAIL)
    monkeypatch.setattr(firebase, "sign_in", lambda *_: account)
    library = Library(tmp_path)
    library.handle({"op": "google"})
    restore = Mock()
    monkeypatch.setattr(providers, "restore", restore)
    monkeypatch.setattr(providers, "connect", Mock(side_effect=AssertionError))
    events = []
    app = application.Application(events.append, library)
    try:
        await app._configure({"type": "connect"})
        assert events[0]["type"] == "error" and not events[-1]["plan"]
        restore.assert_not_called()
        with pytest.raises(ValueError):
            await app._start(dict(mode="plan", planConsent=True, online=True))
    finally:
        await app.shutdown()


@pytest.mark.asyncio
async def test_demo_ignores_credentials_and_refuses_live_calls(tmp_path, monkeypatch):
    monkeypatch.setattr(application, "LOCAL_DEV", True)
    monkeypatch.setattr(application, "load_settings", Mock(side_effect=AssertionError))
    monkeypatch.setenv("OPENAI_API_KEY", "must-not-be-used")
    monkeypatch.setenv("HOOT_ENABLE_PLAN", "1")
    library = Library(tmp_path)
    events = []
    app = application.Application(events.append, library)
    try:
        with pytest.raises(ValueError):
            await app._start({"mode": "demo"})
        account = Mock(owner="personal", email="personal@example.test")
        monkeypatch.setattr(firebase, "sign_in", lambda *_: account)
        library.handle({"op": "login"})
        for kind in ("connect", "key", "disconnect"):
            await app._configure({"type": kind, "value": "bogus-test-key"})
            assert events[-2]["type"] == "error" and events[-1]["demo"]
            assert not events[-1]["developer"] and not events[-1]["plan"]
        for mode in ("plan", "developer"):
            with pytest.raises(ValueError):
                await app._start(dict(mode=mode, planConsent=True, online=True))
        with pytest.raises(ValueError):
            await app._start(dict(type="start", mode="demo", watching=True))
    finally:
        await app.shutdown()


@pytest.mark.skipif(not LOCAL_DEV or os.getenv("HOOT_TEST_EMULATORS") != "1", reason="scripts/dev.sh --check")
@pytest.mark.asyncio
async def test_demo_service_and_session(tmp_path):
    image = paper(INITIAL)
    url = f"http://127.0.0.1:{PORT}/v1/decisions"
    library = Library(tmp_path)
    events = []
    app = application.Application(events.append, library)
    try:
        await app._library(dict(op="register", email=f"{uuid4()}@example.test",
                                password=uuid4().hex, requestId="demo"))
        assert library.signed_in and events[-2]["decisions"]
        async with httpx.AsyncClient(trust_env=False) as client:
            assert (await client.post(url, json={"current": image})).status_code == 401
        await app._start(dict(type="start", mode="demo", watching=True, consent=True))
        s = app.session
        assert (await s.provider.decide(image, image))["progress"] == "no_meaningful_change"
        await app.receive(dict(type="source", source="photo"))
        await app.receive(dict(type="sample", source="photo", image=image))
        async with asyncio.timeout(5):
            while s.queue.jobs:
                await asyncio.sleep(.01)
        assert s.metrics.count["reviewed"] == s.metrics.count["silent"] == 1
        assert await library.report(s.metrics.summary(s.history.ratio))
        await app.receive(dict(type="watch", watching=False))
        await app.receive(dict(type="sample", source="photo", image=paper("x=5")))
        assert s.metrics.count["decisions_calls"] == 1
        await app.receive(dict(type="question", text="A hint?"))
        async with asyncio.timeout(3):
            while s.queue.jobs:
                await asyncio.sleep(.01)
        assert any(e["type"] == "pages" for e in events)
        assert any(e["type"] == "reply" for e in events)
    finally:
        await app.shutdown()
