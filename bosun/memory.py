"""Long-lived knowledge.

* Project instructions: BOSUN.md files from the workspace up to the filesystem root
  (outer files first, inner files override), with '@include path' support.
* Memory: facts the agent chooses to remember across sessions, stored in
  <workspace>/.bosun/memory.md and injected into the system prompt.
* Sessions: the message history saved as JSON so a run can be resumed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .tools import Tool, _schema

INSTRUCTION_FILE = "BOSUN.md"


def _expand_includes(path: Path, seen: set) -> str:
    if path in seen:
        return f"(skipped recursive include of {path.name})"
    seen.add(path)
    out = []
    for line in path.read_text(errors="replace").splitlines():
        m = re.match(r"\s*@include\s+(\S+)", line)
        if m:
            target = (path.parent / m.group(1)).resolve()
            out.append(_expand_includes(target, seen) if target.is_file() else f"(missing include {m.group(1)})")
        else:
            out.append(line)
    return "\n".join(out)


def load_instructions(workdir: Path, stop_at: Path | None = None) -> str:
    dirs = []
    d = Path(workdir).resolve()
    while True:
        dirs.append(d)
        if d.parent == d or (stop_at and d == Path(stop_at).resolve()):
            break
        d = d.parent
    parts = []
    for d in reversed(dirs):                 # outer first, so inner rules come last and win
        f = d / INSTRUCTION_FILE
        if f.is_file():
            parts.append(f"## Instructions from {f}\n{_expand_includes(f.resolve(), set())}")
    return "\n\n".join(parts)


class Memory:
    def __init__(self, workdir: Path):
        self.path = Path(workdir) / ".bosun" / "memory.md"

    def read(self) -> str:
        return self.path.read_text() if self.path.exists() else ""

    def remember(self, fact: str) -> str:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self.read().splitlines()
        if f"- {fact}" in existing:
            return "already remembered"
        with self.path.open("a") as f:
            f.write(f"- {fact}\n")
        return f"remembered: {fact}"

    def tool(self) -> Tool:
        return Tool("remember", "Save a durable fact about the user or project for future sessions "
                    "(preferences, conventions, decisions). Not for temporary task state.",
                    _schema({"fact": {"type": "string"}}, ["fact"]), lambda fact: self.remember(fact))


def save_session(path: Path, messages: list[dict], meta: dict | None = None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"meta": meta or {}, "messages": messages}, ensure_ascii=False, indent=1, default=str))


def load_session(path: Path) -> tuple[list[dict], dict]:
    data = json.loads(Path(path).read_text())
    return data["messages"], data.get("meta", {})
