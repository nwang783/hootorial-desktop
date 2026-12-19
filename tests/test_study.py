"""Exercise retrieval, memory and tutor behavior without touching real accounts."""
import json
import os
import time
from uuid import uuid4

import numpy as np
import pymupdf
import pytest

from engine.materials.convert import InvalidMaterial
from engine.materials.guest import Guest
from engine.providers.tools import lesson_tools
from engine.study import Study
from engine.database import Database
from service.search.index import Index
from engine.study.memory import TOPICS
from test_session_fixtures import INITIAL, MISTAKE, Lesson, call, reply, step


def fake_encode(text, image=None, *, query=False):
    vector = np.zeros(768, dtype=np.float32)
    vector[int("rail" in text or "train" in text)] = 1
    return vector


def add(store, name, data=b"", *, course="a", pages=0):
    entry = {"id":str(uuid4()) if data else course, "course":course if data else "",
             "name":name, "pages":pages, "type":"file" if data else "class", "created":1}
    store.add(entry,data or None)
    return entry


def finish(index):
    limit = time.monotonic()+120
    while index.pending and time.monotonic()<limit:
        time.sleep(.01)
    assert not index.pending


@pytest.fixture
def study(tmp_path):
    store = Guest(tmp_path)
    store.owner = "first"
    add(store,"Algebra")
    add(store,"Physics",course="b")
    service = Study(tmp_path/"study.sqlite3",index=Index(Database(tmp_path/"search.sqlite3")))
    service.index.embed = fake_encode
    yield service,store
    service.index.close()


def test_class_scoping_paging_and_deletion(study):
    service,store = study
    files = [add(store, f"lesson{i}.md", b"algebra "*100) for i in range(5)]
    train = add(store,"journey.txt",b"train")
    add(store,"private.txt",b"algebra private train",course="b")
    scope = service.lesson(store,"Algebra")
    service.index.sync(store,store.items())
    finish(service.index)
    first,_ = scope.search("keyword_search","alge")
    second,_ = scope.search("keyword_search","alge",3)
    hits = first["hits"] + second["hits"]
    assert first["next_offset"] == 3 and second["next_offset"] is None
    assert {h["file"] for h in hits} == {f["id"] for f in files}
    assert max(len(h["excerpt"]) for h in hits) == 420
    result,_ = scope.search("vector_search","railway")
    assert result["hits"][0]["file"] == train["id"]
    assert not scope.search("keyword_search","private")[0]["hits"]
    other = Guest(store.path.parent)
    other.owner = "second"
    assert not service.index.search(other,"a","algebra")[0]["hits"]
    with pytest.raises(InvalidMaterial):
        service.lesson(store,"").search("keyword_search","algebra")
    with pytest.raises(InvalidMaterial):
        scope.search("keyword_search","algebra",-1)
    store.delete(train)
    service.index.sync(store,store.items())
    assert not scope.search("keyword_search","train")[0]["hits"]
    service.index.remove(store.owner,"a")
    assert not scope.search("keyword_search","algebra")[0]["hits"]


def test_topic_progress_replay_reset_and_caps(study):
    service,store = study
    scope = service.lesson(store,"Algebra")
    name="Subtracting constants"
    assert scope.record(name,"mistake")["status"]=="added"
    assert scope.record(name,"correct","x+1=3, x=2")["status"]=="one_correct"
    assert scope.record(name,"correct","x + 1 = 3, x = 2")["status"]=="already_counted"
    assert scope.record(name,"mistake")["status"]=="reset"
    scope.record(name,"correct","x+2=5, x=3")
    assert scope.record(name,"correct","x+4=8, x=4")["status"]=="mastered"
    assert not scope.search("search_topics","")[0]["topics"]
    for n in range(TOPICS):
        scope.record(f"Skill {n}","mistake")
    with pytest.raises(InvalidMaterial):
        scope.record("Another","mistake")
    result,_=scope.search("search_topics","skill")
    assert len(result["topics"]) == result["next_offset"] == 10
    assert not service.lesson(store,"Physics").search("search_topics","")[0]["topics"]
    key=result["topics"][0]["id"]
    service.memory.topic(store.owner,"a","New topic",action="rename",key=key)
    service.memory.delete_topic(store.owner,"a",key)
    assert not scope.search("search_topics","New topic")[0]["topics"]


def test_preferences_freeze_limits_and_scopes(study):
    service,store = study
    scope = service.lesson(store,"Algebra")
    scope.remember("global","Short answers.")
    scope.remember("class","Draw graphs.")
    assert not scope.preferences
    algebra = service.lesson(store,"Algebra")
    algebra.remember("class","Use diagrams.","Draw graphs.")
    assert "Draw graphs" in algebra.preferences and "Use diagrams" not in algebra.preferences
    assert "Use diagrams" in service.lesson(store,"Algebra").preferences
    physics = service.lesson(store,"Physics")
    assert "Short answers" in physics.preferences and "Use diagrams" not in physics.preferences
    assert not service.memory.preferences("other","a")
    for n in range(6):
        scope.remember("class",str(n)+"x"*179)
    with pytest.raises(InvalidMaterial):
        scope.remember("class","y"*120)
    assert "remember_preference" in {a["name"] for a in lesson_tools("direct",physics)[0]["tools"]}
    assert "vector_search" not in {a["name"] for a in lesson_tools("direct",service.lesson(store,""))[0]["tools"]}


class TestStudyTurn(Lesson):
    def setUp(self):
        import tempfile
        from pathlib import Path
        super().setUp()
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store=Guest(Path(temp.name))
        add(self.store,"Algebra")
        self.service=Study(Path(temp.name)/"study.sqlite3",index=Index(Database(Path(temp.name)/"search.sqlite3")))
        self.addCleanup(self.service.index.close)
        self.service.index.embed=fake_encode

    async def test_search_two_pages_and_recall_next_session(self):
        with pymupdf.open() as doc:
            for n in range(6):
                doc.new_page().insert_text((80,80),f"algebra lesson {n}")
            add(self.store,"deck.pdf",doc.tobytes(),pages=6)
        scope=self.provider.study=self.service.lesson(self.store,"Algebra")
        scope.index.sync(self.store,self.store.items())
        finish(scope.index)
        self.start()
        self.provider.replies.extend([
            reply(call("find","keyword_search",query="algebra")),
            reply(call("more","keyword_search",query="algebra",offset=3)),
            reply(call("pref","remember_preference",scope="global",rule="Use hints.",replaces=None)),
            reply(text="Try page three."),
        ])
        self.send("question",text="Find the exercise")
        await self.drain()
        history, req=self.provider.requests[-1]
        outputs=[json.loads(row["output"]) for row in history if row.get("type")=="function_call_output"]
        assert outputs[0]["next_offset"]==3 and outputs[1]["next_offset"] is None
        assert {hit["page"] for group in outputs[:2] for hit in group["hits"]} == set(range(1,7))
        assert self.session.history.images==2
        assert json.dumps(history).count("data:image/jpeg")==2
        assert req["trigger"]=="answer"
        assert [e["text"] for e in self.results("reply")]==["Try page three."]
        assert "Use hints" not in scope.preferences
        assert "Use hints" in self.service.lesson(self.store,"Algebra").preferences
        assert not self.results("error")

    async def test_review_adds_topic_and_duplicate_success_in_one_turn_counts_once(self):
        scope=self.provider.study=self.service.lesson(self.store,"Algebra")
        self.start()
        self.provider.decisions.append(step())
        self.provider.replies.append(reply(call("error","correct_step",problem=INITIAL,line="3x + [[2]] = 21",
            question="Which terms does three multiply?",steps=[],topic="Distribution")))
        self.sample(INITIAL,MISTAKE)
        await self.drain()
        assert scope.search("search_topics","")[0]["topics"][0]["name"]=="Distribution"
        def success(key):
            return call(key,"record_topic",topic="Distribution",outcome="correct",evidence=key)
        self.provider.replies.extend([reply(success("a"),success("b"),text="Yes."),reply(success("c"),text="Correct.")])
        self.send("question",text="3x + 6 = 21?")
        await self.drain()
        assert scope.search("search_topics","")[0]["topics"][0]["correct"]==1
        self.send("question",text="4(x+1)=4x+4?")
        await self.drain()
        assert scope.search("search_topics","")[0]["topics"]==[]
        assert not self.results("error")


@pytest.mark.skipif(os.getenv("HOOT_TEST_EMBEDDINGS") != "1", reason="Requires installed EmbeddingGemma 2")
def test_real_offline_multimodal_search(study):
    from service.search.encoder import encode
    service,store=study
    service.index.embed=encode
    with pymupdf.open() as doc:
        page=doc.new_page(width=480,height=300)
        page.insert_text((25,130),"Derivative and slope",fontsize=33)
        png=page.get_pixmap().tobytes("png")
        page=doc.new_page(width=480,height=300)
        page.draw_circle((220,135),105,color=(0,0,1),fill=(0,0,1))
        pdf=doc.tobytes()
    add(store,"slides.pdf",pdf,pages=2)
    add(store,"scan.png",png)
    add(store,"notes.txt",b"Trains take passengers from London to Paris.")
    scope=service.lesson(store,"Algebra")
    service.index.sync(store,store.items())
    finish(service.index)
    assert set(service.index.status(store.owner,"a").values())=={"ready"}
    hit=scope.search("vector_search","blue disk")[0]["hits"][0]
    assert (hit["name"],hit["page"])==("slides.pdf",2)
    assert scope.search("vector_search","railroad transportation")[0]["hits"][0]["name"]=="notes.txt"
    assert "scan.png" in [h["name"] for h in scope.search("keyword_search","derivative")[0]["hits"]]


def test_interrupted_index_resumes_and_deletion_cannot_restore_a_file(study):
    from threading import Event
    service,store=study
    entry=add(store,"sample.txt",b"Repeated text. "*160)
    calls=[]
    def fail_once(text, image):
        calls.append(text)
        if len(calls)==2:
            raise RuntimeError
        return fake_encode(text,image)
    service.index.embed=fail_once
    scope=service.lesson(store,"Algebra")
    service.index.sync(store,store.items())
    finish(service.index)
    assert service.index.status(store.owner,"a")[entry["id"]]=="keyword_only"
    assert scope.search("keyword_search","text")[0]["hits"]
    service.index.schedule(store,entry,retry=True)
    service.index.sync(store,store.items())
    finish(service.index)
    assert len(calls)==4
    assert service.index.status(store.owner,"a")[entry["id"]]=="ready"
    started,release=Event(),Event()
    def delayed(text,image):
        started.set()
        release.wait(5)
        return fake_encode(text,image)
    service.index.embed=delayed
    temp=add(store,"new.txt",b"deletion test")
    service.index.schedule(store,temp)
    assert started.wait(5)
    service.index.remove(store.owner,"a",temp["id"])
    release.set()
    service.index.worker.submit(lambda:None).result(timeout=5)
    assert not scope.search("keyword_search","deletion")[0]["hits"]


def test_backend_restart_reuses_completed_vectors_and_purges_orphans(tmp_path):
    store=Guest(tmp_path)
    add(store,"Math")
    entry=add(store,"notes.txt",b"train")
    path=tmp_path/"persistent.sqlite3"
    first=Index(Database(path),fake_encode)
    first.sync(store,store.items())
    finish(first)
    first.close()
    calls=[]
    def count(text,image=None,*,query=False):
        calls.append(query)
        return fake_encode(text,image,query=query)
    second=Index(Database(path),count)
    try:
        second.sync(store,store.items())
        finish(second)
        assert not calls
        matches,_=second.search(store,"a","rail",vector=True)
        assert matches["hits"][0]["file"]==entry["id"]
        assert calls==[True]
        store.delete(entry)
        second.sync(store,store.items())
        assert not second.status(store.owner,"a")
        assert not second.search(store,"a","rail",vector=True)[0]["hits"]
    finally:
        second.close()
