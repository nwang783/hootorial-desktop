"""Local class data. Only the trusted account and selected class bind tutor tools."""
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..validation import InvalidMaterial
from ..materials.api import Search
from .memory import Memory
from .artifacts import Artifacts, MAX_ARTIFACTS

ACTIONS = {"get_artifact", "delete_artifact", "preferences", "save_preference", "delete_preference", "class_info", "save_topic",
           "delete_topic", "search_class", "retry_index", "index_status"}
SEARCHES = {"keyword_search", "vector_search", "search_topics", "search_artifacts"}


class StudyAccount(Protocol):
    @property
    def owner(self) -> str: ...


@dataclass(frozen=True)
class LessonStudy:
    memory: Memory
    index: Search
    account: StudyAccount
    course: str
    preferences: str

    @property
    def artifacts(self):
        return Artifacts(self.memory,self.account.owner,self.course)

    def search(self, tool, query, offset=0):
        if not self.course:
            raise InvalidMaterial("No class is selected.")
        if tool == "search_artifacts":
            return self.artifacts.search(query,offset), None
        if tool == "search_topics":
            return self.memory.topics(self.account.owner,self.course,query,offset,10), None
        return self.index.search(self.account,self.course,query,offset,vector=tool=="vector_search",preview=True)

    def record(self, topic, outcome, evidence=""):
        if outcome not in ("correct","mistake"):
            raise InvalidMaterial("Use correct or mistake.")
        return self.memory.topic(self.account.owner,self.course,topic,action=outcome,evidence=evidence)

    def remember(self, scope, rule, replaces=None):
        if scope not in ("global","class") or (scope == "class" and not self.course):
            raise InvalidMaterial("Choose a valid preference scope.")
        course = self.course if scope == "class" else ""
        owner = self.account.owner
        key = None
        if replaces:
            key = next((r["id"] for r in self.memory.rules(owner)
                        if r["course"] == course and r["rule"] == replaces), None)
            if not key:
                raise InvalidMaterial("The previous rule was not found in this scope.")
        self.memory.save_rule(owner, course, rule, key)
        return {"saved":True, "effective":"next session"}


class Study:
    def __init__(self, path, *, index=None):
        self.memory = Memory(path)
        self.index = index or Search()

    def lesson(self, store, name):
        course = ""
        if name:
            items = store.items()
            course = next((i["id"] for i in items if i["type"] == "class" and i["name"] == name), "")
        return LessonStudy(self.memory,self.index,store,course,self.memory.preferences(store.owner,course))

    def handle(self, store, event):
        op, owner = event["op"], store.owner
        course, key = event.get("course",""), event.get("id")
        if op == "delete_preference":
            self.memory.delete_rule(owner,key)
            return {}
        if op == "index_status":
            return self.index.status(store,str(UUID(course)))
        if op == "search_class":
            return self.index.search(store,str(UUID(course)),event["query"],event.get("offset",0),
                                     vector=event.get("vector") is True)[0]
        items = store.items()
        classes = [i for i in items if i["type"] == "class"]
        if op == "preferences":
            return {"rules":self.memory.rules(owner),"classes":classes}
        if course and not any(i["id"] == course for i in classes):
            raise InvalidMaterial("This class is no longer available.")
        if op == "save_preference":
            return self.memory.save_rule(owner,course,event["rule"],key)
        if not course:
            raise InvalidMaterial("Choose a class first.")
        artifacts = Artifacts(self.memory,owner,course)
        if op == "get_artifact":
            return artifacts.get(key)
        if op == "delete_artifact":
            artifacts.delete(key)
            return {}
        if op == "save_topic":
            return self.memory.topic(owner,course,event["name"],action="rename" if key else "add",key=key)
        if op == "delete_topic":
            self.memory.delete_topic(owner,course,key)
            return {}
        if op == "retry_index":
            file = next((i for i in items if i["course"]==course and i["id"]==key),None)
            if not file:
                raise InvalidMaterial("This file is no longer available.")
            self.index.retry(store,course,file["id"])
            return {}
        return {"artifacts":artifacts.search(size=MAX_ARTIFACTS)["artifacts"],
                "files":[i for i in items if i["course"]==course],
                "status":self.index.status(store,course), **self.memory.topics(owner,course)}
