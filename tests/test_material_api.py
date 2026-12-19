"""Authenticated end-to-end checks on the disposable Firebase test suite."""
import json
import os
from pathlib import Path
import statistics
import time
from uuid import uuid4

import httpx
import pymupdf
import pytest

from engine.materials import firebase as fb, api
from engine.materials.convert import InvalidMaterial

pytestmark=pytest.mark.skipif(os.getenv("HOOT_TEST_EMULATORS")!="1",reason="Run scripts/dev.sh --check")


def student():
    return fb.sign_in("register", f"{uuid4()}@example.test",uuid4().hex)


def test_material_authorization_and_cleanup():
    a,b=student(),student()
    course=a.add({"name":"Math"},None)["id"]
    file={"name":"proofs.txt","course":course}
    raw=b"induction base case"
    key=a.add(file,raw)["id"]
    assert a.add(file,raw)["id"]==key
    assert a.add(dict(file,name="second copy.txt"),raw)["id"]==key
    assert len(a.items())==2
    search=api.Search()
    for action in (lambda:b.read(key),lambda:b.delete({"id":key}),lambda:b.add(file,raw),
                   lambda:search.search(b,course,"induction"),lambda:search.status(b,course),
                   lambda:b.edit_class({"id":course},"Hijack",[])):
        with pytest.raises(InvalidMaterial):
            action()
    assert not b.items()
    assert a.read(key)==raw
    with httpx.Client(base_url=api.endpoint(),trust_env=False) as http:
        assert http.get("/v1/materials").status_code==401
        assert http.get("/v1/materials",headers={"Authorization":"Bearer invalid"}).status_code==401
        headers={"Authorization":"Bearer "+a.token()}
        assert http.post(f"/v1/classes/{course}/search",headers=headers,
                         json={"query":"test","owner":b.owner}).status_code==400
        for name in ("bad.pdf","bad.png","../bad.txt","bad.exe"):
            assert http.post("/v1/materials/upload",headers={**headers,"X-Filename":name,
                            "Content-Type":"application/octet-stream"},content=raw).status_code==400
    for _ in range(150):
        result,_=search.search(a,course,"induction")
        if result["hits"]: break
        time.sleep(.05)
    assert result["hits"][0]["file"]==key
    a.delete({"id":key})
    assert key not in search.status(a,course)
    assert not search.search(a,course,"induction")[0]["hits"]


@pytest.mark.skipif(not os.getenv("HOOT_TEST_EMBEDDINGS"),reason="Requires installed weights")
def test_search_timings():
    owner=student()
    course=owner.add({"name":"Test class"},None)["id"]
    search=api.Search()
    with pymupdf.open() as doc:
        p=doc.new_page(width=480,height=300)
        p.insert_text((25,130),"Derivative and slope",fontsize=33)
        p=doc.new_page(width=480,height=300)
        p.draw_circle((220,135),105,color=(0,0,1),fill=(0,0,1))
        raw=doc.tobytes()
    item=owner.add({"name":"slides.pdf","course":course},raw)
    for _ in range(400):
        state=search.status(owner,course).get(item["id"])
        if state in ("failed","ready","keyword_only"):break
        time.sleep(.2)
    assert state=="ready"
    timings={}
    for name,vector,preview in (("keyword",False,False),("vector",True,False),("vector_preview",True,True)):
        times=[]
        for n in range(12):
            start=time.perf_counter()
            result,image=search.search(owner,course,"blue circle" if vector else "slope",vector=vector,preview=preview)
            elapsed=(time.perf_counter()-start)*1000
            assert result["hits"][0]["page"]==(2 if vector else 1)
            if n:times.append(elapsed)
        timings[name]=dict(median=round(statistics.median(times),1),max=round(max(times),1),
                           size=len(json.dumps(result))+len(image or ""))
    owner.delete(item)
    assert not search.search(owner,course,"blue disk",vector=True)[0]["hits"]
    Path("build/search-timing.json").write_text(json.dumps(timings))


@pytest.mark.parametrize("name,page,term", [("Lecture.PPTX",2,"Pythagoras"),("Notes.docx",1,"Quadratic")])
def test_office_class_material(tmp_path,name,page,term):
    import base64
    from engine.materials import Library
    from office_samples import sample

    library = Library(tmp_path)
    owner = student()
    library.activate(owner)

    def request(op, **fields):
        response = library.handle(dict(op=op,account=owner.email,**fields))
        assert "result" in response, response.get("error")
        return response["result"]

    course = request("class",name="Geometry")["id"]
    raw = sample(name.split(".")[-1].lower())
    entry = request("upload",course=course,name=name,data=base64.b64encode(raw).decode())
    key = entry["id"]
    assert entry["pages"] == page and owner.read(key)==raw
    assert owner.add({"name":name,"course":course},raw)["id"] == key
    assert owner.read(key,preview=True).startswith(b"%PDF-")
    with pytest.raises(InvalidMaterial):
        student().read(key,preview=True)
    image = request("read_page",id=key,page=page,reader="test")["image"]
    excerpt = request("prepare",id=key,first=page,last=page)
    assert excerpt["name"] == name and term in excerpt["text"] and excerpt["images"] == [image]
    assert "Geometry" not in excerpt["text"]
    lesson = library.lesson_study("Geometry")
    for _ in range(160):
        result,preview = lesson.search("keyword_search",term)
        if result["hits"]:
            break
        time.sleep(.05)
    hit = result["hits"][0]
    assert (hit["file"],hit["name"],hit["page"]) == (key,name,page)
    assert preview.startswith("data:image/jpeg;base64,")
    if os.getenv("HOOT_TEST_EMBEDDINGS"):
        for _ in range(400):
            state = request("index_status",course=course).get(key)
            if state in ("ready","failed","keyword_only"):
                break
            time.sleep(.2)
        assert state == "ready"
        result,preview = lesson.search("vector_search",term)
        assert any(h["page"] == page for h in result["hits"]) and preview
    request("delete",id=key)
    assert not lesson.search("keyword_search",term)[0]["hits"]
    with pytest.raises(InvalidMaterial):
        owner.read(key,preview=True)
