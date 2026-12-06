"""TodoWrite (a visible plan the model keeps updated) and on-demand skills."""
from __future__ import annotations

import re
from pathlib import Path

from .tools import Tool, ToolError, _schema

STATUSES = ("pending", "in_progress", "completed")


class TodoList:
    def __init__(self):
        self.items: list[dict] = []

    def update(self, todos: list) -> str:
        clean = []
        for i, t in enumerate(todos):
            if not isinstance(t, dict) or not t.get("content"):
                raise ToolError(f"todo {i} needs a 'content' field")
            st = t.get("status", "pending")
            if st not in STATUSES:
                raise ToolError(f"todo {i}: status must be one of {STATUSES}")
            clean.append({"content": str(t["content"]), "status": st})
        if sum(t["status"] == "in_progress" for t in clean) > 1:
            raise ToolError("only one todo may be in_progress at a time")
        self.items = clean
        return self.render()

    def render(self) -> str:
        mark = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}
        return "\n".join(f"{mark[t['status']]} {t['content']}" for t in self.items) or "(no todos)"

    def tool(self) -> Tool:
        item = {"type": "object", "properties": {"content": {"type": "string"},
                                                 "status": {"type": "string", "enum": list(STATUSES)}}}
        return Tool("todo_write", "Replace the task plan. Keep exactly one item in_progress while working; "
                    "mark items completed as soon as they are done.",
                    _schema({"todos": {"type": "array", "items": item}}, ["todos"]),
                    lambda todos: self.update(todos), read_only=True)


class SkillLibrary:
    """skills/<name>/SKILL.md with a front-matter 'description'. Only the catalog goes
    into the system prompt; the full text is loaded when the model asks for it."""

    def __init__(self, root: Path | None):
        self.skills: dict[str, dict] = {}
        if root and Path(root).is_dir():
            for f in sorted(Path(root).glob("*/SKILL.md")):
                text = f.read_text()
                meta = {}
                m = re.match(r"---\n(.*?)\n---\n", text, re.S)
                if m:
                    for line in m.group(1).splitlines():
                        if ":" in line:
                            k, v = line.split(":", 1)
                            meta[k.strip()] = v.strip()
                    text = text[m.end():]
                name = meta.get("name", f.parent.name)
                self.skills[name] = {"description": meta.get("description", ""), "body": text, "dir": f.parent}

    def catalog(self) -> str:
        if not self.skills:
            return ""
        lines = [f"- {n}: {s['description']}" for n, s in self.skills.items()]
        return "Skills available (call load_skill to read one before using it):\n" + "\n".join(lines)

    def load(self, name: str) -> str:
        s = self.skills.get(name)
        if not s:
            raise ToolError(f"no skill '{name}'. Available: {', '.join(self.skills) or 'none'}")
        return f"# Skill: {name}\n(files in {s['dir']})\n\n{s['body']}"

    def tool(self) -> Tool:
        return Tool("load_skill", "Load the full instructions of a skill from the catalog.",
                    _schema({"name": {"type": "string"}}, ["name"]), lambda name: self.load(name), read_only=True)
