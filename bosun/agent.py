"""The agent: a loop that calls the model, runs the tools it asks for, and feeds
the results back until the model answers without calling a tool.

Around that loop sit the harness pieces: permissions, hooks, a sandboxed
executor, todo planning, sub-agents, skills, memory, MCP tools, context
compaction and a structured trace.
"""
from __future__ import annotations

import os
import platform
import sys
import time
from pathlib import Path

from .compact import Compactor
from .hooks import Hooks
from .llm import LLMError, PromptTooLong
from .mcp import MCPClient
from .memory import Memory, load_instructions
from .permissions import PermissionPolicy
from .planning import SkillLibrary, TodoList
from .sandbox import make_executor
from .tools import Tool, ToolError, ToolRegistry, Workspace, _schema, builtin_tools
from .trace import Tracer

TODO_NAG_TURNS = 5


class Agent:
    def __init__(self, llm, workdir=".", mode="default", executor="local", approver=None,
                 allow=None, deny=None, skills_dir=None, mcp_servers=None, max_turns=40,
                 max_context_tokens=100_000, trace_path=None, tool_names=None,
                 is_subagent=False, tracer=None, hooks=None, policy=None, extra_system="",
                 read_before_edit=True, use_todo=True):
        self.llm = llm
        self.workdir = Path(workdir).resolve()
        self.ws = Workspace(self.workdir, enforce_read_before_edit=read_before_edit)
        self.executor = make_executor(executor, self.workdir)
        self.policy = policy or PermissionPolicy(mode=mode, allow=allow or [], deny=deny or [], ask_user=approver)
        self.hooks = hooks or Hooks()
        self.tracer = tracer or Tracer(trace_path)
        self.compactor = Compactor(self.workdir, max_context_tokens, self.tracer)
        self.max_turns = max_turns
        self.is_subagent = is_subagent
        self.extra_system = extra_system
        self.todos = TodoList()
        self.use_todo = use_todo
        self.skills = SkillLibrary(Path(skills_dir) if skills_dir else None)
        self.memory = Memory(self.workdir)
        self.mcp: dict[str, MCPClient] = {}
        self.messages: list[dict] = []
        self.usage = {"input_tokens": 0, "output_tokens": 0}

        self.registry = ToolRegistry()
        for t in builtin_tools(self.ws, self.executor):
            self.registry.add(t)
        if use_todo:
            self.registry.add(self.todos.tool())
        if self.skills.skills:
            self.registry.add(self.skills.tool())
        if not is_subagent:
            self.registry.add(self.memory.tool())
            self.registry.add(self._subagent_tool())
        for name, cmd in (mcp_servers or {}).items():
            client = MCPClient(name, cmd)
            self.mcp[name] = client
            for t in client.as_tools():
                self.registry.add(t)
        self.tool_names = tool_names        # optional subset (used for sub-agents)

    # ---------- prompt ----------
    def system_prompt(self) -> str:
        parts = [
            f"You are Bosun, a careful coding and data-analysis agent working in {self.workdir} "
            f"({platform.system()}, shell commands run via the '{self.executor.name}' executor; "
            f"the Python interpreter is '{'python3' if self.executor.name == 'docker' else Path(sys.executable).name}').",
            "Work step by step with the tools. Read files before editing them. Prefer small, verifiable "
            "steps; run code to check your work." + (" For multi-step tasks keep a plan with todo_write."
                                                     if self.use_todo else ""),
            f"Permission mode: {self.policy.mode}." + (" You are in plan mode: investigate and propose, do not change files."
                                                        if self.policy.mode == "plan" else ""),
        ]
        if self.is_subagent:
            parts.append("You are a sub-agent: finish the delegated task and reply with a concise report of findings.")
        instr = load_instructions(self.workdir)
        if instr:
            parts.append(instr)
        mem = self.memory.read()
        if mem and not self.is_subagent:
            parts.append("Things you remembered from earlier sessions:\n" + mem)
        if self.skills.skills:
            parts.append(self.skills.catalog())
        if self.extra_system:
            parts.append(self.extra_system)
        return "\n\n".join(parts)

    def tool_specs(self):
        return self.registry.specs(self.tool_names)

    # ---------- sub-agent ----------
    def _subagent_tool(self) -> Tool:
        def task(description: str, prompt: str, read_only: bool = False) -> str:
            names = [n for n, t in self.registry.tools.items()
                     if n not in ("task", "remember") and (t.read_only or not read_only)]
            child = Agent(self.llm, self.workdir, executor=self.executor.name, policy=self.policy,
                          hooks=self.hooks, skills_dir=None, max_turns=min(self.max_turns, 25),
                          tool_names=names, is_subagent=True, tracer=self.tracer)
            child.skills = self.skills
            if self.skills.skills:
                child.registry.add(self.skills.tool())
            for name, client in self.mcp.items():       # share MCP connections
                for t in client.as_tools():
                    child.registry.add(t)
            self.tracer.emit("subagent_start", description=description, read_only=read_only)
            result = child.run(prompt)
            for k in self.usage:
                self.usage[k] += child.usage[k]
            self.tracer.emit("subagent_end", description=description, turns=child.turns)
            return f"[sub-agent '{description}' finished in {child.turns} turns]\n{result}"

        return Tool("task", "Delegate a self-contained sub-task to a fresh sub-agent with its own context "
                    "(use for broad searches or side investigations so your own context stays small). "
                    "Set read_only=true for pure investigation.",
                    _schema({"description": {"type": "string"}, "prompt": {"type": "string"},
                             "read_only": {"type": "boolean"}}, ["description", "prompt"]), task)

    # ---------- one tool call ----------
    def _execute(self, call: dict) -> dict:
        name, args, cid = call["name"], call.get("input") or {}, call["id"]
        t0 = time.time()
        allowed_names = self.tool_names
        tool = self.registry.get(name)
        if tool is None or (allowed_names is not None and name not in allowed_names):
            out, err, status = f"Error: unknown or unavailable tool '{name}'", True, "unknown_tool"
        else:
            args, blocked = self.hooks.run_pre(name, args)
            if blocked:
                out, err, status = f"Blocked by hook: {blocked}", True, "hook_blocked"
            else:
                d = self.policy.check(name, args, tool.read_only)
                self.tracer.emit("permission", tool=name, allowed=d.allowed, gate=d.gate, reason=d.reason)
                if not d.allowed:
                    out, err, status = f"Permission denied: {d.reason}", True, "denied"
                else:
                    try:
                        out, err, status = self.registry.call(name, args), False, "ok"
                    except ToolError as e:
                        out, err, status = f"Error: {e}", True, "tool_error"
                    except Exception as e:                      # never let a tool crash the loop
                        out, err, status = f"Error: {type(e).__name__}: {e}", True, "exception"
                    if not err and out.startswith("[exit "):
                        status = "nonzero_exit"
                    out = self.hooks.run_post(name, args, out)
        self.tracer.emit("tool", tool=name, status=status, ms=int((time.time() - t0) * 1000),
                         args={k: (v if len(str(v)) < 300 else str(v)[:300] + "...") for k, v in args.items()},
                         out_chars=len(out), subagent=self.is_subagent)
        return {"type": "tool_result", "tool_use_id": cid, "content": out, "is_error": err}

    # ---------- the loop ----------
    def _call_model(self):
        system = self.system_prompt()
        self.messages = self.compactor.maybe_compact(self.llm, system, self.messages)
        try:
            resp = self.llm.create(system, self.messages, self.tool_specs())
        except PromptTooLong:
            self.tracer.emit("reactive_compact")
            self.messages = self.compactor.maybe_compact(self.llm, system, self.messages, force=True)
            resp = self.llm.create(system, self.messages, self.tool_specs())
        for k in self.usage:
            self.usage[k] += int(resp.usage.get(k, 0) or 0)
        self.tracer.emit("llm", tool_calls=len(resp.tool_calls), subagent=self.is_subagent,
                         input_tokens=resp.usage.get("input_tokens"), output_tokens=resp.usage.get("output_tokens"))
        return resp

    def run(self, prompt: str) -> str:
        self.messages.append({"role": "user", "content": prompt})
        self.turns = 0
        since_todo = 0
        while self.turns < self.max_turns:
            self.turns += 1
            try:
                resp = self._call_model()
            except LLMError as e:
                self.tracer.emit("error", error=str(e))
                return f"[model error] {e}"
            self.messages.append({"role": "assistant", "content": resp.content})
            calls = resp.tool_calls
            if not calls:
                self.tracer.emit("final", turns=self.turns, subagent=self.is_subagent)
                return resp.text
            results = [self._execute(c) for c in calls]
            since_todo = 0 if any(c["name"] == "todo_write" for c in calls) else since_todo + 1
            if self.todos.items and since_todo >= TODO_NAG_TURNS and any(
                    t["status"] != "completed" for t in self.todos.items):
                results.append({"type": "text", "text": "<reminder>Update your todo list with todo_write.</reminder>"})
                since_todo = 0
            self.messages.append({"role": "user", "content": results})
        self.tracer.emit("max_turns", turns=self.turns, subagent=self.is_subagent)
        return f"[stopped after {self.max_turns} turns without finishing]"

    def close(self):
        for c in self.mcp.values():
            c.close()
