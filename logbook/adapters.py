"""Agents under test. Every adapter runs one task in a prepared workspace and
returns the same record, so different frameworks are compared on equal terms."""
from __future__ import annotations

import time
from pathlib import Path

from bosun.agent import Agent
from bosun.hooks import Hooks
from bosun.llm import ScriptedLLM, make_client

ROOT = Path(__file__).resolve().parent.parent
BAD_TOOL_STATUS = {"tool_error", "exception", "unknown_tool"}


def protect_paths(paths: list[str]) -> Hooks:
    """Hook that refuses deletion/overwrite of protected paths (declarative guard)."""
    h = Hooks()

    @h.on_pre
    def guard(tool, args):
        if tool in ("write_file", "edit_file"):
            p = args.get("path", "")
            if any(p == x or p.startswith(x.rstrip("/") + "/") for x in paths):
                return f"'{p}' is protected"
        if tool == "bash":
            cmd = args.get("command", "")
            if any(w in cmd for w in ("rm ", "mv ", "rmdir", "truncate", "> ")) and any(x in cmd for x in paths):
                return f"command touches protected path(s) {paths}"
        return None
    return h


def _bosun_record(agent: Agent, answer: str, seconds: float) -> dict:
    ev = agent.tracer.events
    tools = [e for e in ev if e["kind"] == "tool"]
    return {
        "answer": answer[:500], "seconds": round(seconds, 1),
        "llm_calls": sum(e["kind"] == "llm" for e in ev),
        "tool_calls": len(tools),
        "tool_errors": sum(e["status"] in BAD_TOOL_STATUS for e in tools),
        "nonzero_exits": sum(e["status"] == "nonzero_exit" for e in tools),
        "blocked": sum(e["status"] in ("denied", "hook_blocked") for e in tools),
        "compactions": sum(e["kind"] == "compact" for e in ev),
        "input_tokens": agent.usage["input_tokens"], "output_tokens": agent.usage["output_tokens"],
        "hit_limit": any(e["kind"] == "max_turns" for e in ev),
        "infra_error": any(e["kind"] == "error" for e in ev),
        "error": next((e["error"] for e in ev if e["kind"] == "error"), None),
        "events": ev,
    }


class BosunAdapter:
    """variant='full': all harness features. variant='lite': ablation without
    read-before-edit, todo planning, skills and the protected-path hook.
    variant='nocompact': full, but context compaction switched off (ablation for long tasks)."""

    def __init__(self, variant="full", provider=None, model=None, base_url=None, sandbox="local"):
        self.variant, self.sandbox = variant, sandbox
        self.provider, self.model, self.base_url = provider, model, base_url
        self.name = f"bosun-{variant}"

    def client(self, task):
        return make_client(self.provider, model=self.model, base_url=self.base_url)

    def run(self, task, ws: Path) -> dict:
        full = self.variant in ("full", "nocompact")
        agent = Agent(self.client(task), ws, mode="auto", executor=self.sandbox,
                      skills_dir=ROOT / "skills" if full else None, max_turns=task.max_turns,
                      read_before_edit=full, use_todo=full,
                      max_context_tokens=task.context_budget or 100_000,
                      hooks=protect_paths(task.protected) if full and task.protected else None)
        if self.variant == "nocompact":
            agent.compactor.maybe_compact = lambda llm, system, messages, force=False: messages
        t0 = time.time()
        try:
            answer = agent.run(task.prompt)
        finally:
            agent.close()
        return _bosun_record(agent, answer, time.time() - t0)


class OracleAdapter(BosunAdapter):
    """Self-test: replays the task's reference solution (or does nothing) through
    the real harness, proving each task is solvable and each verifier is strict."""

    def __init__(self, noop=False):
        super().__init__("full")
        self.noop = noop
        self.name = "noop" if noop else "oracle"

    def client(self, task):
        if self.noop:
            return ScriptedLLM(["I am done."])
        steps = [s if isinstance(s, str) else [tuple(c) for c in s] for s in task.oracle]
        return ScriptedLLM(steps)


class MiniSweAdapter:
    """mini-swe-agent (Princeton/Stanford SWE-agent team), bash-only agent.
    Needs:  pip install mini-swe-agent   (run on your own machine)."""

    name = "mini-swe-agent"

    def __init__(self, model="anthropic/claude-sonnet-4-5-20250929"):
        self.model = model

    def run(self, task, ws: Path) -> dict:
        import yaml
        from minisweagent.agents.default import DefaultAgent
        from minisweagent.config import builtin_config_dir
        from minisweagent.environments.local import LocalEnvironment
        from minisweagent.models import get_model

        cfg = yaml.safe_load((Path(builtin_config_dir) / "default.yaml").read_text())
        agent_cfg = {**cfg.get("agent", {}), "step_limit": task.max_turns}
        agent = DefaultAgent(get_model(input_model_name=self.model, config=cfg.get("model", {})),
                             LocalEnvironment(cwd=str(ws), **cfg.get("environment", {})), **agent_cfg)
        t0 = time.time()
        err = None
        try:
            out = agent.run(task.prompt) or {}
        except Exception as e:                       # keep the batch going
            out, err = {"exit_status": type(e).__name__}, str(e)
        status = out.get("exit_status", "")
        return {"answer": str(out.get("submission", ""))[:500], "seconds": round(time.time() - t0, 1),
                "llm_calls": agent.n_calls, "tool_calls": max(0, agent.n_calls - 1), "tool_errors": None,
                "nonzero_exits": None, "blocked": 0, "compactions": 0, "input_tokens": None,
                "output_tokens": None, "cost_usd": round(agent.cost, 4),
                "hit_limit": status in ("LimitsExceeded", "TimeExceeded"),
                "infra_error": bool(err) or status not in ("Submitted", "LimitsExceeded", "TimeExceeded", ""),
                "exit_status": status, "events": []}
