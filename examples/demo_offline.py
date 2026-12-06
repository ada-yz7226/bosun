"""Walk through the harness without an API key: a scripted model drives a real
run (real tools, real MCP server, real sub-agent, real permission checks) and
the trace is printed at the end.

    python examples/demo_offline.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bosun.agent import Agent            # noqa: E402
from bosun.llm import ScriptedLLM        # noqa: E402

script = ScriptedLLM([
    [("todo_write", {"todos": [{"content": "get 2024 LA figures", "status": "in_progress"},
                               {"content": "write summary", "status": "pending"}]})],
    [("mcp__port__year_summary", {"year": 2024})],
    [("bash", {"command": "sudo cat /etc/shadow"})],                      # blocked by the deny list
    [("task", {"description": "check data file", "prompt": "count rows", "read_only": True})],
    [("read_file", {"path": "data.csv"})],                             # sub-agent (read-only: no bash)
    "data.csv has the expected rows",                                     # sub-agent's answer
    [("write_file", {"path": "summary.md", "content": "# LA 2024\nEmpty exports dominate.\n"})],
    "Summary written to summary.md",
])

with tempfile.TemporaryDirectory() as d:
    Path(d, "data.csv").write_text("a,b\n1,2\n")
    agent = Agent(script, d, mode="auto", skills_dir=ROOT / "skills",
                  mcp_servers={"port": [sys.executable, str(ROOT / "examples" / "mcp_port_server.py")]})
    try:
        print("FINAL:", agent.run("Summarise LA port empties in 2024"))
    finally:
        agent.close()
    print("\nTRACE")
    for e in agent.tracer.events:
        print(" ", json.dumps({k: v for k, v in e.items() if k != "t"}, ensure_ascii=False)[:150])
