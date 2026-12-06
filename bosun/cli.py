"""Interactive command line.

  python -m bosun --provider anthropic --model claude-sonnet-4-5 --mode default
  python -m bosun --provider openai --model deepseek-chat --base-url https://api.deepseek.com/v1

Slash commands: /mode <m>  /todo  /tools  /compact  /memory  /usage  /save [file]  /exit
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

from .agent import Agent
from .llm import make_client
from .memory import load_session, save_session
from .permissions import MODES


def ask(tool: str, args: dict) -> bool:
    shown = args.get("command") or args.get("path") or json.dumps(args)[:200]
    try:
        a = input(f"\n\033[33m[approve?] {tool}: {shown}  [y/N] \033[0m").strip().lower()
    except EOFError:
        return False
    return a in ("y", "yes")


def main(argv=None):
    p = argparse.ArgumentParser(prog="bosun")
    p.add_argument("--provider", default=None, help="anthropic | openai (any OpenAI-compatible API)")
    p.add_argument("--model", default=None)
    p.add_argument("--base-url", default=None)
    p.add_argument("--mode", default="default", choices=MODES)
    p.add_argument("--sandbox", default="local", choices=["local", "docker"])
    p.add_argument("--workdir", default=".")
    p.add_argument("--skills", default=str(Path(__file__).resolve().parent.parent / "skills"))
    p.add_argument("--mcp", action="append", default=[], help="name='command args', repeatable")
    p.add_argument("--trace", default=None, help="write a JSONL trace here")
    p.add_argument("--resume", default=None, help="session file to resume")
    p.add_argument("-p", "--prompt", default=None, help="run one prompt non-interactively and exit")
    a = p.parse_args(argv)

    llm = make_client(a.provider, model=a.model, base_url=a.base_url)
    servers = {}
    for spec in a.mcp:
        name, cmd = spec.split("=", 1)
        servers[name] = shlex.split(cmd)
    agent = Agent(llm, a.workdir, mode=a.mode, executor=a.sandbox, approver=ask, skills_dir=a.skills,
                  mcp_servers=servers, trace_path=a.trace)
    if a.resume:
        agent.messages, _ = load_session(a.resume)
    try:
        if a.prompt:
            print(agent.run(a.prompt))
            return
        print(f"Bosun ({agent.policy.mode} mode, {agent.executor.name} sandbox, "
              f"{len(agent.registry.tools)} tools). /exit to quit.")
        while True:
            try:
                line = input("\033[36mbosun> \033[0m").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                continue
            if line.startswith("/"):
                cmd, *rest = line[1:].split()
                if cmd in ("exit", "quit", "q"):
                    break
                elif cmd == "mode" and rest and rest[0] in MODES:
                    agent.policy.mode = rest[0]; print(f"mode -> {rest[0]}")
                elif cmd == "todo":
                    print(agent.todos.render())
                elif cmd == "tools":
                    print("\n".join(agent.registry.tools))
                elif cmd == "compact":
                    agent.messages = agent.compactor.maybe_compact(agent.llm, agent.system_prompt(), agent.messages, force=True)
                    print("compacted")
                elif cmd == "memory":
                    print(agent.memory.read() or "(empty)")
                elif cmd == "usage":
                    print(agent.usage)
                elif cmd == "save":
                    path = rest[0] if rest else str(Path(a.workdir) / ".bosun" / "session.json")
                    save_session(path, agent.messages, {"mode": agent.policy.mode}); print(f"saved {path}")
                else:
                    print(__doc__)
                continue
            print(agent.run(line))
    finally:
        agent.close()


if __name__ == "__main__":
    main(sys.argv[1:])
