"""Execute model calls once. Keep call/result pairs, including validation errors."""

from dataclasses import dataclass
import json
import sqlite3
from ..study import SEARCHES
from ..material_cost import MAX_IMAGES, IMAGE_TOKENS
from .history import message, estimate

from engine.vision import validate_svg
from .notebook import Notebook
from .feedback import Correction

PAGE_TOOLS = {"manage_page", "write_artifact", "remove_artifact"}
VISIBLE = PAGE_TOOLS | {"annotate_paper"}


@dataclass
class Effects:
    visible: bool = False
    correction: Correction | None = None
    follow_up: str = ""
    silent: bool = False


class Tools:
    def __init__(self, history, metrics, emit, study=None):
        self.study = study
        self.artifact = None
        self.book = Notebook()
        self.history = history
        self.count = metrics.count
        self.emit = emit
        self.calls = set()
        self.marked = ""

    def clear(self):
        if self.marked:
            self.emit({"type": "overlay", "svg": "", "source": self.marked})
            self.marked = ""

    def pages(self):
        pages = list(self.book.pages.values())
        self.emit({"type": "pages", "pages": pages, "active": self.book.page})

    def open_artifact(self, item):
        self.artifact = item
        self.emit({"type":"artifact", "item":item})

    def show_correction(self, correction):
        if self.study and self.study.course and correction.topic:
            try:
                self.study.record(correction.topic, "mistake")
            except (ValueError, sqlite3.Error, OSError):
                self.emit({"type":"error","message":"Could not save this review topic."})
        book = self.book
        page, block = "hoot-check", "step"
        version = book.versions.get((page, block), 0)
        book.manage_page(page, "Check this step")
        book.write_artifact(page, block, version, "svg", correction.svg)
        self.count["pages"] = len(book.pages)
        self.count["revisions"] += 1
        self.pages()

    def _paper(self, view, current, observation_id, svg):
        if view is None or not current or view.id != current or current != observation_id:
            raise ValueError("Marks require the current clear observation ID.")
        svg = validate_svg(svg, annotation=True) if svg != "" else ""
        self.emit({"type": "overlay", "svg": svg, "source": view.source})
        self.marked = view.source if svg else ""
        self.count["annotations"] += bool(svg)
        return {"observation_id": current}

    def _apply(self, name, args, effects, view, current):
        book = self.book
        if name == "wait":
            effects.silent = True
            return {"silent": True}
        if name == "correct_step":
            if effects.correction:
                raise ValueError("Give only one correction.")
            effects.correction = Correction.build(**args)
            return {"prepared": True}
        if name == "inspect":
            result = book.inspect(self.history.checkpoints, current, **args)
            effects.follow_up = "inspect"
            return result
        if name == "update_problem":
            old_focus, old_page = book.focus, book.page
            revisiting = args.get("problem_id") in book.problems
            if view and not args.get("checkpoint_ids"):
                args = {**args, "checkpoint_ids": [view.id]}
            result = book.update_problem(self.history.checkpoints, **args)
            if old_focus != book.focus:
                self.clear()
                self.count["revisits"] += int(revisiting)
            if old_page != book.page:
                self.pages()
            return result
        if name == "annotate_paper":
            result = self._paper(view, current, **args)
        elif name in PAGE_TOOLS:
            result = getattr(book, name)(**args)
            self.count["pages"] = len(book.pages)
            self.count["revisions"] += int(name != "manage_page")
            self.pages()
        else:
            raise ValueError("Use a supported tool.")
        effects.visible = True
        return result

    def commit(self, reply, view, current, *, stale, allow_visuals, snapshot=None, scored=None, direct=False):
        effects = Effects()
        if scored is None:
            scored = set()
        preview = None
        order = snapshot[0] if snapshot else None
        calls = [call for call in reply.get("calls", []) if call["id"] not in self.calls]
        if calls:
            for item in reply.get("reasoning", []):
                self.history.add(item, order=order)
        for call in calls:
            key, name, args = call["id"], call["name"], call["args"]
            if key in self.calls:
                continue
            self.calls.add(key)
            self.history.add({"type": "function_call", "call_id": key, "name": name,
                              "arguments": json.dumps(args), "namespace": "hoot"}, order=order)
            if name == "take_screenshot":
                if snapshot:
                    effects.follow_up = "snapshot"
                    result = snapshot[1]
                else:
                    result = {"error": "No refresh available. Answer using the available context."}
            elif stale or (name in VISIBLE and not allow_visuals):
                result = {"skipped": "Work changed or feedback is not due."}
                self.count["suppressed"] += int(name in VISIBLE)
            elif name in SEARCHES:
                result, image = reply.get("results",{}).get(key, ({"error":"Search unavailable."},None))
                if self.history.full(estimate(json.dumps(result,ensure_ascii=False)) + 500):
                    result = {"error":"No space for more results."}
                elif image and self.history.images < MAX_IMAGES and not self.history.full(IMAGE_TOKENS+2000):
                    top = result["hits"][0]
                    preview = message(f'Class reference: {top["name"]}, page {top["page"]}.', [image])
                effects.follow_up = "search"
            else:
                try:
                    if name in ("create_artifact", "load_artifact") and direct and self.study and self.study.course:
                        library = self.study.artifacts
                        if name == "create_artifact":
                            item = library.create(**args)
                            result = {k:item[k] for k in ("id","title","kind","listener")}
                        else:
                            item = library.get(args["id"])
                            if self.history.full(estimate(json.dumps(item,ensure_ascii=False))+500):
                                raise ValueError("Start a fresh session to open this artifact.")
                            result = item
                        self.open_artifact(item)
                        effects.visible = True
                    elif name == "remember_preference" and self.study and direct:
                        result = self.study.remember(**args)
                    elif name == "record_topic" and self.study and self.study.course:
                        topic = args["topic"].strip().casefold()
                        if not direct and (not view or view.id != current):
                            result = {"skipped":"Work changed."}
                        elif topic in scored:
                            result = {"skipped":"Already recorded."}
                        else:
                            result = self.study.record(**args)
                            scored.add(topic)
                    else:
                        result = self._apply(name, args, effects, view, current)
                except (sqlite3.Error, OSError):
                    result = {"error":"Local memory is unavailable."}
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    error = str(exc) if isinstance(exc, ValueError) else "Check tool arguments."
                    result = {"error": error}
                    effects.follow_up = "repair"
            self.history.add({"type": "function_call_output", "call_id": key,
                              "output": json.dumps(result, ensure_ascii=False)}, order=order)
        if preview:
            self.history.add(preview, cost=IMAGE_TOKENS + estimate(preview["content"][0]["text"]))
            self.history.images += 1
        return effects
