"""Local chats can cross session boundaries. Device pixels and provider state cannot."""
import base64
import json
from uuid import uuid4

import pymupdf

from engine.materials import Library, firebase
from engine.session import Session
from test_session_fixtures import Recorded


def account(uid):
    return firebase.Account(dict(localId=uid, email=uid+'@example.test',
                                 idToken='temporary-test-token', refreshToken='temporary-test-refresh'))


def test_explicit_save_restart_delete_and_account_isolation(tmp_path):
    library = Library(tmp_path)
    library.activate(account('first'))
    key = str(uuid4())
    body = dict(mode='plan', model='gpt-6.3-astra', effort='low',
                entries=[dict(who='You',text='Help with slope'),dict(who='Hoot',text='What changes?')],
                files=[dict(id='file',first=1,last=2,text='secret text',images=['secret image'])],
                active='slope', pages=[dict(id='slope',title='Slope',revisions=[
                    [dict(id='x',format='latex',source='x')],
                    [dict(id='x',format='latex',source='2x')]])],
                source='secret source', audio='secret audio', token='secret token')
    fields = dict(account='first@example.test', id=key)
    for title in ('Old','Slope'):
        reply=library.handle(dict(op='save_chat',title=title,course='Algebra',chat=body,**fields))
        assert 'error' not in reply
    assert (tmp_path/'chats.sqlite3').stat().st_mode & 0o777 == 0o600
    library = Library(tmp_path)
    row,=library.handle(dict(op='list_chats',**fields))['result']['chats']
    assert row.pop('updated') > 0
    assert row == dict(id=key,title='Slope',course='Algebra')
    saved=library.handle(dict(op='get_chat',**fields))['result']
    assert 'secret' not in json.dumps(saved)
    assert saved['files']==[dict(id='file', first=1,last=2)]

    events=[]
    session=Session(emit=events.append,provider=Recorded())
    session.handle(dict(type='start',mode='plan',planConsent=True,savedChat=saved))
    assert session.started and not session.watching and not session.observations.paper.source
    assert 'Help with slope' in json.dumps(session.history.items)
    assert next(e for e in events if e['type']=='restored')['entries']==body['entries']
    assert session.tools.book.write_artifact('slope','x',2,'latex','3x')['revision']==3
    session.close()

    library.activate(account('second'))
    assert 'error' in library.handle(dict(op='get_chat',**fields))
    assert 'error' in library.handle(dict(op='get_chat',account='second@example.test',id=key))
    library.handle(dict(op='delete_chat',account='second@example.test',id=key))
    library.activate(account('first'))
    assert library.handle(dict(op='get_chat',**fields))['result']==saved
    library.handle(dict(op='delete_chat',**fields))
    assert library.handle(dict(op='list_chats',**fields))['result']['chats']==[]


def test_shared_pdf_page_is_temporary(tmp_path):
    library=Library(tmp_path)
    library.activate(account('first'))
    with pymupdf.open() as doc:
        for text in ('Page one', 'Page two'):
            doc.new_page().insert_text((60,80),text)
        raw=base64.b64encode(doc.tobytes()).decode()
    def page(n):
        return library.handle(dict(account='first@example.test',op='share_page',data=raw,page=n))
    first,second=page(1)['result'],page(2)['result']
    assert first['total']==second['total']==2
    assert first['image']!=second['image']
    assert second['image'].startswith('data:image/jpeg;base64,')
    assert 'error' in page(3)
    assert list(tmp_path.iterdir())==[tmp_path/'account.json']


def test_rename_chat_and_class_are_owner_scoped_and_do_not_change_recency(tmp_path):
    library = Library(tmp_path)
    key = str(uuid4())
    body = dict(mode="plan", entries=[{"who":"You","text":"First message"}], pages=[], active="", files=[])
    for uid in ("a", "b"):
        library.chats.handle(uid, dict(op="save_chat", id=key, title="Original", course="Calc", chat=body))
    library.activate(account("a"))
    def change(title):
        return library.handle(dict(op="rename_chat", id=key, account="a@example.test", name=title))
    def latest(uid):
        return library.chats.handle(uid, dict(op="list_chats"))["chats"][0]
    stamp = latest("a")["updated"]
    for invalid in ("  ", "z"*101, "line\nbreak"):
        assert "error" in change(invalid)
    assert change("  Factoring  ")["result"]["title"] == "Factoring"
    with library.chats.reassign("a","Calc","Calculus"):
        pass
    assert latest("a") == dict(id=key, course="Calculus", title="Factoring", updated=stamp)
    assert latest("b")["course"] == "Calc" and latest("b")["title"] == "Original"
    try:
        with library.chats.reassign("a","Calculus",""):
            raise firebase.EmulatorError("failed")
    except firebase.EmulatorError:
        pass
    assert latest("a")["course"] == "Calculus"
    assert library.chats.handle("a",dict(op="get_chat",id=key))["entries"] == body["entries"]


def test_attachment_card_restores_without_copying_file_or_becoming_a_question(tmp_path):
    library = Library(tmp_path)
    file_id, chat_id = str(uuid4()), str(uuid4())
    card = dict(id=file_id, name="Lecture.pptx", pages=12, size=900)
    entry = dict(who="File", file=dict(card, data="private image", text="private file contents"))
    body = dict(mode="demo", entries=[entry], pages=[], active="", files=[dict(id=file_id)])
    library.chats.handle("owner",dict(op="save_chat",id=chat_id,title=card["name"],course="Math",chat=body))
    saved = library.chats.handle("owner",dict(op="get_chat",id=chat_id))
    assert saved["entries"] == [dict(who="File",file=card)]
    assert "private" not in json.dumps(saved)
    events=[]
    session=Session(emit=events.append,provider=Recorded())
    material=dict(id=file_id,name=card["name"],text="A triangle",images=[],tokens=40)
    session.handle(dict(type="start",mode="demo",savedChat=saved,materials=[material]))
    assert json.dumps(session.history.items).count("Lecture.pptx")==1
    assert next(e for e in events if e["type"]=="restored")["entries"]==saved["entries"]
    assert not session.queue.turn
    session.close()
