"""Template lifetime, access boundaries and feedback through the real lesson loop."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from engine.materials.convert import InvalidMaterial
from engine.materials.guest import Guest
from engine.providers.demo import DEMO_QUIZ, DEMO_ACTIVITIES, DemoTutor
from engine.providers.tools import lesson_tools
from engine.session import Session
from engine.study import Study
from engine.study.artifacts import Artifacts, MAX_SOURCE, submission
from engine.study.memory import Memory
from test_session_fixtures import Lesson, call, reply


def quiz(**changes):
    return dict(dict(title="Rectangle",description="Geometry warm-up",kind="quiz",html=DEMO_QUIZ,
                     listener="submit"),**changes)


def test_artifact_isolation_and_search(tmp_path):
    path = tmp_path/"study.sqlite3"
    store = Artifacts(Memory(path),"A","Math")
    first = store.create(**quiz())
    assert store.create(**quiz()) == first
    again = Artifacts(Memory(path),"A","Math")
    assert again.get(first["id"]) == first
    assert "html" not in again.search("square units")["artifacts"][0]
    for other in (Artifacts(Memory(path),"B","Math"),Artifacts(Memory(path),"A","Art")):
        assert other.search()["artifacts"] == []
        with pytest.raises(InvalidMaterial):
            other.get(first["id"])
        other.delete(first["id"])
    assert again.get(first["id"]) == first
    for i in range(8):
        store.create(**quiz(kind="animation",listener="discuss",html=f"<svg><text>{i}</text></svg>"))
    assert store.search("animation")["next_offset"]==6
    assert len(store.search("animation",6)["artifacts"])==2
    store.delete(first["id"])
    with pytest.raises(InvalidMaterial):
        again.get(first["id"])
    Memory(path).clear_class("A","Math")
    assert not store.search()["artifacts"]


def test_artifact_limits_and_untrusted_answers(tmp_path):
    store=Artifacts(Memory(tmp_path/"db"),"s","course")
    for data in (quiz(html="no inputs"), quiz(listener="none"),quiz(kind="unknown"),
                 quiz(html=DEMO_QUIZ+"é"*(MAX_SOURCE//2))):
        with pytest.raises(InvalidMaterial):
            store.create(**data)
    item=store.create(**quiz())
    for values in ([],[["a","x"*501]],[["x","1"]]*25, [["ok",{}]], "a"):
        with pytest.raises(InvalidMaterial):
            submission(item,dict(id=item["id"],answers=values))
    with pytest.raises(InvalidMaterial):
        submission(item,dict(id="another",answers=[["area","12"]]))


class TestArtifactLesson(Lesson):
    def setUp(self):
        super().setUp()
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=Guest(Path(temp.name))
        self.store.add(dict(id="course",type="class",name="Math",course=""),None)
        self.library=Study(Path(temp.name)/"db")
        self.scope=self.library.lesson(self.store,"Math")
        self.provider.study=self.scope

    async def test_create_find_load_submit(self):
        actions={t["name"] for t in lesson_tools("direct",self.scope)[0]["tools"]}
        assert {"create_artifact","load_artifact","search_artifacts"}<=actions
        for tools in (lesson_tools("automatic",self.scope),
                      lesson_tools("direct",self.library.lesson(self.store,""))):
            assert not any("create_artifact"==a["name"] for a in tools[0]["tools"])
        self.start()
        self.provider.replies.extend([reply(call("create","create_artifact",**quiz())),reply(text="Try it.")])
        self.send("question",text="Quiz me")
        await self.drain()
        item=self.results("artifact")[-1]["item"]
        self.provider.replies.extend([reply(call("search","search_artifacts",query="rectangle",offset=None)),
                                      reply(call("open","load_artifact",id=item["id"])),reply(text="Opened.")])
        self.send("question",text="Find that quiz")
        await self.drain()
        assert len(self.results("artifact"))==2
        assert self.results("artifact")[-1]["item"]==item
        assert json.loads(self.provider.requests[-2][0][-1]["output"])["artifacts"][0]["id"] == item["id"]
        assert json.loads(self.provider.requests[-1][0][-1]["output"])["html"]==DEMO_QUIZ
        self.provider.replies.append(reply(text="Correct."))
        self.send("question",text="Rectangle",questionId=3,submission={"id":item["id"],"answers":[["area","12"]]})
        await self.drain()
        request=self.provider.requests[-1][1]
        assert request["activity_submission"]["answers"]==[["area","12"]]
        assert not request["capture_available"]
        assert self.results("reply")[-1]["text"]=="Correct."
        assert self.scope.artifacts.get(item["id"])==item
        assert not self.results("error")

    async def test_start_reuse_and_no_unrequested_turn(self):
        item=self.scope.artifacts.create(**quiz())
        self.send("start",mode="demo",course="Math",artifactId=item["id"])
        assert self.session.started and self.results("artifact")[0]["item"]==item
        assert not self.provider.requests
        self.send("question",text="Injected",questionId=9,submission={"id":"stale","answers":[["wrong","1"]]})
        assert self.results("error")[-1]["questionId"]==9
        assert not self.provider.requests
        self.provider.replies.append(reply(text="Yes."))
        self.send("question",text="My answer",submission={"id":item["id"],"answers":[["area","12"]]})
        await self.drain()
        assert "area in square units" in json.dumps(self.provider.requests[0][0])
        self.scope.artifacts.delete(item["id"])
        fresh=Session(emit=self.events.append,provider=self.provider)
        fresh.handle(dict(type="start",mode="demo",artifactId=item["id"]))
        assert not fresh.started
        fresh.handle(dict(type="start",mode="demo",savedChat={"entries":[],"pages":[],"active":"","artifactId":item["id"]}))
        assert fresh.started and not fresh.tools.artifact
        fresh.close()


@pytest.mark.asyncio
async def test_all_demo_kinds_use_persistent_templates(tmp_path):
    student=Guest(tmp_path)
    student.add(dict(id="a",name="Math",type="class",course=""),None)
    tutor=DemoTutor(student)
    tutor.study=Study(tmp_path/"db").lesson(student,"Math")
    for kind in DEMO_ACTIVITIES:
        result=await tutor.review([],json.dumps(dict(trigger="direct",question="Make a "+kind,capture_available=False)))
        artifact=tutor.study.artifacts.create(**result["calls"][0]["args"])
        assert artifact["kind"] == kind
    assert len(tutor.study.artifacts.search()["artifacts"])==4
