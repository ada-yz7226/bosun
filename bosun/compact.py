"""Staged context compaction, from cheapest to most lossy.

  1. budget     - any single tool result over RESULT_LIMIT chars is saved to disk
                  and replaced by its head plus a file pointer
  2. snip       - tool results older than the last KEEP_TURNS turns are saved to disk
                  and replaced by a one-line stub (the model can re-read the file)
  3. summarize  - if still over the token budget, the older history is summarized by
                  the model and replaced with that summary; recent turns stay verbatim

Every step writes the original text to <workspace>/.bosun/archive, so nothing is lost.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

RESULT_LIMIT = 8_000
KEEP_TURNS = 3
SUMMARY_PROMPT = (
    "Summarize the conversation so far for your own future use. Keep: the user's goal and "
    "constraints, decisions made, files created or changed (with paths), commands that matter, "
    "open problems, and the next step. Be concise but specific. Do not call tools.")


def estimate_tokens(messages: list[dict], system: str = "") -> int:
    return (len(system) + len(json.dumps(messages, ensure_ascii=False, default=str))) // 4


class Compactor:
    def __init__(self, workdir: Path, max_tokens: int = 100_000, tracer=None):
        self.archive = Path(workdir) / ".bosun" / "archive"
        self.max_tokens = max_tokens
        self.tracer = tracer

    def _save(self, text: str) -> str:
        self.archive.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha1(text.encode()).hexdigest()[:12] + ".txt"
        p = self.archive / name
        if not p.exists():
            p.write_text(text)
        return str(p)

    @staticmethod
    def _results(messages):
        for m in messages:
            if m["role"] == "user" and isinstance(m["content"], list):
                for b in m["content"]:
                    if b.get("type") == "tool_result":
                        yield m, b

    def budget(self, messages) -> int:
        n = 0
        for _, b in self._results(messages):
            c = str(b.get("content", ""))
            if len(c) > RESULT_LIMIT and not c.startswith("[archived"):
                path = self._save(c)
                b["content"] = f"[archived {len(c)} chars to {path}; first part below]\n{c[:2000]}"
                n += 1
        return n

    def snip(self, messages, keep_turns=KEEP_TURNS) -> int:
        assistant_idx = [i for i, m in enumerate(messages) if m["role"] == "assistant"]
        if len(assistant_idx) <= keep_turns:
            return 0
        cutoff = assistant_idx[-keep_turns]
        n = 0
        for m, b in self._results(messages[:cutoff]):
            c = str(b.get("content", ""))
            if len(c) > 300 and not c.startswith("[snipped"):
                path = self._save(c)
                b["content"] = f"[snipped old tool output, {len(c)} chars, saved to {path}]"
                n += 1
        return n

    def summarize(self, llm, system, messages, keep_turns=KEEP_TURNS) -> list[dict]:
        assistant_idx = [i for i, m in enumerate(messages) if m["role"] == "assistant"]
        if len(assistant_idx) < 2:
            return messages
        cut = assistant_idx[-min(keep_turns, len(assistant_idx) - 1)]   # tail starts at an assistant turn
        head, tail = messages[:cut], messages[cut:]
        transcript = self._save(json.dumps(head, ensure_ascii=False, default=str))
        resp = llm.create(system, head + [{"role": "user", "content": SUMMARY_PROMPT}], [])
        summary = {"role": "user", "content": f"[Earlier conversation summarized; full transcript at {transcript}]\n{resp.text}"}
        return [summary] + tail

    def maybe_compact(self, llm, system, messages, force=False) -> list[dict]:
        before = estimate_tokens(messages, system)
        steps = {"budget": self.budget(messages)}
        if force or estimate_tokens(messages, system) > self.max_tokens * 0.7:
            steps["snip"] = self.snip(messages)
        if force or estimate_tokens(messages, system) > self.max_tokens:
            messages = self.summarize(llm, system, messages)
            steps["summarize"] = 1
        after = estimate_tokens(messages, system)
        if self.tracer and (after < before):
            self.tracer.emit("compact", before=before, after=after, **steps)
        return messages
