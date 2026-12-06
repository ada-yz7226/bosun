"""Tool registry and the built-in tools.

Every tool declares a JSON schema; arguments are validated before the handler
runs, so a malformed call from the model becomes a clear error message instead
of a crash. Tools also declare whether they are read-only, which the permission
layer and the plan mode use.
"""
from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
         "object": dict, "array": list}


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    handler: Callable[..., str]
    read_only: bool = False

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.schema}


class ToolError(Exception):
    pass


def validate(schema: dict, args: dict) -> None:
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")
    props = schema.get("properties", {})
    for req in schema.get("required", []):
        if req not in args:
            raise ToolError(f"missing required argument '{req}'")
    for k, v in args.items():
        if k not in props:
            raise ToolError(f"unknown argument '{k}' (allowed: {', '.join(props)})")
        t = props[k].get("type")
        if t and not isinstance(v, TYPES[t]) or (t == "integer" and isinstance(v, bool)):
            raise ToolError(f"argument '{k}' should be {t}, got {type(v).__name__}")
        if "enum" in props[k] and v not in props[k]["enum"]:
            raise ToolError(f"argument '{k}' must be one of {props[k]['enum']}")


class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def add(self, tool: Tool):
        if tool.name in self.tools:
            raise ValueError(f"duplicate tool {tool.name}")
        self.tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self.tools.get(name)

    def specs(self, names=None) -> list[dict]:
        return [t.spec() for n, t in self.tools.items() if names is None or n in names]

    def call(self, name: str, args: dict) -> str:
        tool = self.tools.get(name)
        if tool is None:
            raise ToolError(f"unknown tool '{name}'. Available: {', '.join(self.tools)}")
        validate(tool.schema, args)
        return tool.handler(**args)


def _schema(props: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": required}


@dataclass
class Workspace:
    """Files the agent may touch, and which ones it has read (read-before-edit)."""
    root: Path
    read_files: dict[str, float] = field(default_factory=dict)   # path -> mtime when read
    enforce_read_before_edit: bool = True

    def resolve(self, path: str) -> Path:
        p = (self.root / path).resolve()
        if not p.is_relative_to(self.root.resolve()):
            raise ToolError(f"path '{path}' is outside the workspace")
        return p

    def mark_read(self, p: Path):
        self.read_files[str(p)] = p.stat().st_mtime

    def check_fresh_read(self, p: Path):
        """Edits require a read of the current version, so the model never edits blind."""
        if not p.exists() or not self.enforce_read_before_edit:
            return
        seen = self.read_files.get(str(p))
        if seen is None:
            raise ToolError(f"read '{p.name}' with read_file before editing it")
        if p.stat().st_mtime > seen + 1e-6:
            raise ToolError(f"'{p.name}' changed since it was last read; read it again before editing")


def builtin_tools(ws: Workspace, executor) -> list[Tool]:
    def bash(command: str, timeout: int = 120) -> str:
        code, out = executor.run(command, timeout=min(timeout, 600))
        return out if code == 0 else f"[exit {code}]\n{out}"

    def read_file(path: str, offset: int = 1, limit: int = 400) -> str:
        p = ws.resolve(path)
        if not p.is_file():
            raise ToolError(f"no such file: {path}")
        lines = p.read_text(errors="replace").splitlines()
        ws.mark_read(p)
        chunk = lines[offset - 1: offset - 1 + limit]
        body = "\n".join(f"{i:>5}\t{l}" for i, l in enumerate(chunk, start=offset))
        more = f"\n...({len(lines) - (offset - 1 + limit)} more lines)" if len(lines) > offset - 1 + limit else ""
        return (body or "(empty file)") + more

    def write_file(path: str, content: str) -> str:
        p = ws.resolve(path)
        ws.check_fresh_read(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        ws.mark_read(p)
        return f"wrote {len(content)} chars to {path}"

    def edit_file(path: str, old_text: str, new_text: str) -> str:
        p = ws.resolve(path)
        if not p.is_file():
            raise ToolError(f"no such file: {path}")
        ws.check_fresh_read(p)
        text = p.read_text()
        n = text.count(old_text)
        if n == 0:
            raise ToolError("old_text not found; read the file again and copy the text exactly")
        if n > 1:
            raise ToolError(f"old_text occurs {n} times; include more context so it is unique")
        p.write_text(text.replace(old_text, new_text, 1))
        ws.mark_read(p)
        return f"edited {path}"

    def glob(pattern: str) -> str:
        root = ws.root.resolve()
        hits = sorted(str(p.relative_to(root)) for p in root.glob(pattern) if ".git" not in p.parts)
        return "\n".join(hits[:500]) or "(no matches)"

    def grep(pattern: str, path: str = ".", include: str = "*") -> str:
        rx = re.compile(pattern)
        base = ws.resolve(path)
        out = []
        files = [base] if base.is_file() else [p for p in base.rglob("*") if p.is_file()]
        for f in files:
            if ".git" in f.parts or not fnmatch.fnmatch(f.name, include):
                continue
            try:
                for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if rx.search(line):
                        out.append(f"{f.relative_to(ws.root.resolve())}:{i}: {line[:200]}")
            except OSError:
                continue
            if len(out) >= 300:
                break
        return "\n".join(out) or "(no matches)"

    S = {"type": "string"}
    I = {"type": "integer"}
    return [
        Tool("bash", "Run a shell command in the workspace. Returns combined stdout/stderr.",
             _schema({"command": S, "timeout": I}, ["command"]), bash),
        Tool("read_file", "Read a text file with line numbers. Required before editing a file.",
             _schema({"path": S, "offset": I, "limit": I}, ["path"]), read_file, read_only=True),
        Tool("write_file", "Create or overwrite a file (existing files must be read first).",
             _schema({"path": S, "content": S}, ["path", "content"]), write_file),
        Tool("edit_file", "Replace one exact, unique occurrence of old_text with new_text.",
             _schema({"path": S, "old_text": S, "new_text": S}, ["path", "old_text", "new_text"]), edit_file),
        Tool("glob", "List files matching a glob pattern, e.g. '**/*.py'.",
             _schema({"pattern": S}, ["pattern"]), glob, read_only=True),
        Tool("grep", "Search file contents with a regular expression.",
             _schema({"pattern": S, "path": S, "include": S}, ["pattern"]), grep, read_only=True),
    ]
