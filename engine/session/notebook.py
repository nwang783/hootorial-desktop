"""Session-only pages and problems. Validate edits before changing any revision."""

from dataclasses import dataclass, field
import re

from engine.vision import validate_svg


def label(value, limit=120):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Use nonempty text up to {limit} characters.")
    return value.strip()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", value):
        raise ValueError("Use a short ID with letters, digits, underscores or hyphens.")
    return value


def latex(source):
    if len(source) > 4000:
        raise ValueError("Keep LaTeX under 4000 characters. Split it into smaller blocks.")
    tokens = re.findall(r"\\[\\{}]|\\(?:begin|end)\{[^{}]*\}|\\(?:left|right)(?![a-zA-Z])|[{}]",
                        source)
    stack = []
    for token in tokens:
        if token in ("{", r"\left") or token.startswith(r"\begin"):
            stack.append(token)
        elif token in ("}", r"\right") or token.startswith(r"\end"):
            opener = {"}": "{", r"\right": r"\left"}.get(token, token.replace(r"\end", r"\begin", 1))
            if not stack or stack.pop() != opener:
                raise ValueError(f"LaTeX has an unmatched {token}. Fix the source and write it again.")
    if stack:
        raise ValueError(f"LaTeX has an unclosed {stack[-1]}. Fix the source and write it again.")
    return source


def links(values, records):
    if not isinstance(values, list) or any(identifier(item) not in records for item in values):
        raise ValueError("Reference only existing IDs from this session.")
    return values


@dataclass
class Notebook:
    pages: dict = field(default_factory=dict)
    versions: dict = field(default_factory=dict)
    problems: dict = field(default_factory=dict)
    page: str = ""
    focus: str = ""

    @property
    def active(self):
        return self.problems.get(self.focus, {}).get("status") == "open"

    def manage_page(self, page_id, title=None):
        key = identifier(page_id)
        if key not in self.pages:
            self.pages[key] = {"id": key, "title": label(title), "revisions": []}
        elif title is not None:
            self.pages[key]["title"] = label(title)
        self.page = key
        return {"page_id": key}

    def write_artifact(self, page_id, block_id, expected_revision, format, source):
        source = label(source, 32_768)
        if format == "svg":
            source = validate_svg(source)
        elif format == "latex":
            source = latex(source)
        elif format != "html":
            # The desktop shell alone contains HTML: an opaque origin with no network.
            raise ValueError("Use latex, svg or html.")
        block = {"id": block_id, "format": format, "source": source}
        return self._edit(page_id, block_id, expected_revision, block)

    def remove_artifact(self, page_id, block_id, expected_revision):
        return self._edit(page_id, block_id, expected_revision, None)

    def _edit(self, page_id, block_id, expected, block):
        pair = identifier(page_id), identifier(block_id)
        version = self.versions.get(pair, 0)
        if page_id not in self.pages:
            raise ValueError("Create this page with manage_page first.")
        if type(expected) is not int or expected != version:
            raise ValueError(f"Block has revision {version}. Inspect before editing.")
        revisions = self.pages[page_id]["revisions"]
        blocks = {item["id"]: item for item in revisions[-1]} if revisions else {}
        if block is not None:
            blocks[block_id] = block
        elif block_id in blocks:
            del blocks[block_id]
        else:
            raise ValueError("Cannot remove an absent block.")
        revisions.append(list(blocks.values()))
        self.versions[pair] = version + 1
        self.page = page_id
        return {"page_id": page_id, "block_id": block_id, "revision": version + 1}

    def update_problem(self, checkpoints, problem_id, description=None, status=None, note=None,
                       checkpoint_ids=None, page_ids=None):
        key = identifier(problem_id)
        existing = self.problems.get(key, {})
        status = status or existing.get("status", "open")
        if status not in ("open", "complete"):
            raise ValueError("Problem status must be open or complete.")
        notes = list(existing.get("notes", []))
        if note is not None:
            if len(label(note, 500).split()) > 50:
                raise ValueError("Shorten the note to at most 50 words and call update_problem again.")
            notes.append(note.strip())
        pages = links([] if page_ids is None else page_ids, self.pages)
        views = links([] if checkpoint_ids is None else checkpoint_ids, checkpoints)
        record = {
            "description": label(description, 240) if description is not None
            else existing.get("description", key),
            "notes": notes, "status": status,
            "page_ids": list(dict.fromkeys([*existing.get("page_ids", []), *pages])),
            "checkpoint_ids": list(dict.fromkeys([*existing.get("checkpoint_ids", []), *views])),
        }
        self.problems[key] = record
        if key != self.focus and record["page_ids"]:
            self.page = record["page_ids"][-1]
        self.focus = key
        return {"problem_id": key, "status": status}

    def inspect(self, checkpoints, latest, kind, id=None):
        if kind == "latest":
            if not latest:
                raise ValueError("No clear current view.")
            return {"observation_id": latest}
        key = identifier(id)
        if kind == "checkpoint" and key in checkpoints:
            return {"checkpoint_id": key, "historical": key != latest}
        if kind == "problem" and key in self.problems:
            return self.problems[key]
        if kind == "page" and key in self.pages:
            versions = {b: n for (p, b), n in self.versions.items() if p == key}
            page = self.pages[key]
            return {"title": page["title"], "blocks": (page["revisions"] or [[]])[-1],
                    "versions": versions}
        raise ValueError("No matching item in this session.")
