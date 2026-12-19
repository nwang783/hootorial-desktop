"""Own the lifetime of the account, speech pipeline, and one active lesson."""

import asyncio
import os

from . import providers
from .materials import Library, firebase
from .session import Session
from .settings import LOCAL_DEV, load_settings
from .providers import oauth, plan
from .providers.demo import DemoTutor
from .speech import Voice

IDENTITY = {"login", "register", "google", "logout"}


class OfflineDesk:
    """Only the session clock is used offline. No transport or credentials."""
    model = "offline"
    window = 1_050_000


class Application:
    def __init__(self, emit, library=None):
        self.emit = emit
        self.settings_warning = None if LOCAL_DEV else load_settings()
        self.library = library or Library()
        self._select_account()
        self.voice = Voice(emit)
        self.session = None
        self._background = set()
        self._reports = set()
        self._setup = None
        self._library_lock = asyncio.Lock()
        self._timer = asyncio.create_task(self._tick())

    async def _tick(self):
        while True:
            await asyncio.sleep(.5)
            if self.session:
                self.session.tick()

    def _spawn(self, coroutine, *, report=False):
        pending = self._reports if report else self._background
        task = asyncio.create_task(coroutine)
        pending.add(task)

        def finish(done):
            pending.discard(done)
            if not done.cancelled() and done.exception() and not report:
                self.emit({"type": "error", "message": "The local service could not complete the request."})

        task.add_done_callback(finish)
        return task

    def _select_account(self):
        providers.forget()
        providers.use_account(self.library)
        if not LOCAL_DEV and self.library.personal:
            providers.restore(self.library.owner)

    def _access(self):
        if LOCAL_DEV:
            return dict(demo=True, developer=False, plan=False, connected=False, account="",
                        hosted=True, decisions=self.library.signed_in, model="demo", window=DemoTutor.window)
        info = providers.status()
        info["google"] = oauth.google_enabled()
        info["plan"] = info["plan"] and (not self.library.signed_in or self.library.personal)
        return info

    def _status(self):
        self.emit({"type": "providers", **self._access(), "warning": self.settings_warning})

    def _effect(self, event):
        if event["type"] == "metrics":
            if (self.session and event["summary"]["mode"] == "plan"
                    and os.getenv("HOOT_DECISIONS_URL") == "http://127.0.0.1:8787"):
                path = self.library.chats.path.with_name("last-session-counts.json")
                self.session.metrics.save_diagnostics(path)
            if event["summary"]["mode"] != "local":
                self._spawn(self.library.report(event["summary"]), report=True)
        else:
            if event["type"] == "end":
                self.session = None
                self.voice.reset()
            self.emit(event)

    def _end(self):
        if self._setup and not self._setup.done():
            self._setup.cancel()
        if self.session:
            self.session.close()
            self.session = None
        self.voice.reset()

    async def _library(self, event):
        async with self._library_lock:
            changing = event.get("op") in IDENTITY
            if changing and (self.session or self._busy()):
                self.emit({"type": "library", "requestId": event["requestId"],
                           "error": "Finish the current session before changing accounts."})
                return
            owner = self.library.owner
            result = await asyncio.to_thread(self.library.handle, event)
            if owner != self.library.owner:
                self._select_account()
                self._status()
            self.emit(result)

    def _busy(self):
        return self._setup is not None and not self._setup.done()

    async def _configure(self, event):
        kind = event["type"]
        try:
            if LOCAL_DEV and kind != "start":
                raise ValueError
            if kind in ("chatgpt", "google_login"):
                if self.library.signed_in:
                    raise ValueError
                async with self._library_lock:
                    if kind == "chatgpt":
                        account = await plan.sign_in(None, new_account=event.get("newAccount") is True)
                    else:
                        subject = await oauth.google_identity()
                        account = await asyncio.to_thread(firebase.external_account, subject, "google")
                    result = self.library.activate(account)
                    if kind == "google_login":
                        self._select_account()
                    self.emit({"type": "signed_in", **result})
            elif kind == "connect":
                if not self.library.personal:
                    raise ValueError
                await providers.connect(owner=self.library.owner)
            elif kind == "disconnect":
                await providers.disconnect()
            elif kind == "key":
                value = event.get("value", "").strip()
                if not (value.isascii() and value.isprintable() and 8 < len(value) <= 1024):
                    raise ValueError
                # Only the child process retains an interactively supplied key.
                os.environ["OPENAI_API_KEY"] = value
            elif kind == "start":
                await self._start(event)
        except firebase.EmulatorError as error:
            self.emit({"type": "error", "message": str(error)})
        except providers.ProviderError as error:
            self.emit({"type": "error", "message": str(error), "code": error.code})
        except (TypeError, ValueError, KeyError):
            self.emit({"type": "error", "message": "Check the selected service and permissions."})
        finally:
            self._status()

    async def _start(self, event):
        mode = event.get("mode")
        event.pop("savedChat", None)
        if event.get("chatId"):
            if not self.library.signed_in:
                raise ValueError
            loaded = await asyncio.to_thread(self.library.chats.handle, self.library.owner,
                                             {"op":"get_chat", "id":event["chatId"]})
            if loaded["mode"] != mode:
                raise ValueError
            event["savedChat"] = loaded
        if mode == "local":
            lesson = Session(emit=self._effect, provider=OfflineDesk())
            lesson.handle({"type": "start", "mode": "local", "savedChat":event.get("savedChat")})
            if not lesson.started:
                return
            self.session = lesson
            self.emit({"type": "started", "mode": mode})
            return
        if not self.library.signed_in:
            raise ValueError
        if event.get("watching") and not (event.get("consent") is True and self._access()["decisions"]):
            raise ValueError
        if LOCAL_DEV:
            if mode != "demo":
                raise ValueError
            provider = DemoTutor(self.library)
        else:
            if mode not in ("plan", "developer") or event.get("online") is not True:
                raise ValueError
            if mode == "plan" and (not self.library.personal or event.get("planConsent") is not True):
                raise ValueError
            provider = providers.Provider(mode, model=event.get("model"), effort=event.get("effort"),
                                          speed=event.get("speed", "standard"))
            await provider.setup()
        provider.study = await asyncio.to_thread(self.library.lesson_study, event.get("course"))
        lesson = Session(emit=self._effect, provider=provider)
        lesson.handle(event)
        if lesson.started:
            self.session = lesson
            self.emit({"type": "started", "mode": mode})

    async def receive(self, event):
        kind = event["type"]
        if kind == "hello":
            self._status()
        elif kind == "library":
            self._spawn(self._library(event))
        elif kind.startswith("voice."):
            await self.voice.handle(event)
        elif kind == "end":
            self._end()
        elif kind in ("start", "chatgpt", "google_login", "connect", "disconnect", "key"):
            if self.session or self._busy() or self._library_lock.locked():
                self.emit({"type": "error", "message": "Finish the current action before continuing."})
                self._status()
                return
            self._setup = self._spawn(self._configure(event))
        elif self.session:
            if isinstance(self.session.provider, OfflineDesk) and kind not in (
                "activity", "pause", "resume", "speaking", "playback", "source"
            ):
                return
            if kind in ("source", "pause"):
                self.voice.reset()
            if kind == "source" and "review" in event:
                event = {**event, "review": bool(event.get("source") and event["review"] is True
                                                 and self._access()["decisions"])}
            if kind == "watch" and event.get("watching") and not self._access()["decisions"]:
                self.emit({"type": "error", "message": "Sign in to your class account to use Watching."})
                return
            self.session.handle(event)

    async def shutdown(self):
        self._end()
        self._timer.cancel()
        self.voice.close()
        self.library.close()
        for task in self._background:
            task.cancel()
        await asyncio.gather(self._timer, *self._background, return_exceptions=True)
        if self._reports:
            await asyncio.wait(self._reports, timeout=1.0)
        providers.forget()
