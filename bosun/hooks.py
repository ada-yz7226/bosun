"""Lifecycle hooks around tool calls.

PreToolUse hooks may return a string to block the call (the string is sent back
to the model as the reason) or a dict to replace the arguments. PostToolUse
hooks may return a string to replace the tool output.
"""
from __future__ import annotations

from typing import Callable


class Hooks:
    def __init__(self):
        self.pre: list[Callable[[str, dict], object]] = []
        self.post: list[Callable[[str, dict, str], object]] = []

    def on_pre(self, fn):
        self.pre.append(fn)
        return fn

    def on_post(self, fn):
        self.post.append(fn)
        return fn

    def run_pre(self, tool: str, args: dict) -> tuple[dict, str | None]:
        for fn in self.pre:
            r = fn(tool, args)
            if isinstance(r, str):
                return args, r
            if isinstance(r, dict):
                args = r
        return args, None

    def run_post(self, tool: str, args: dict, output: str) -> str:
        for fn in self.post:
            r = fn(tool, args, output)
            if isinstance(r, str):
                output = r
        return output
