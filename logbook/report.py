"""Aggregate results into a markdown report: outcome rates, process metrics, failure breakdown."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .runner import FAILURE_CLASSES


def _mean(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    return sum(xs) / len(xs) if xs else None


def _fmt(x, pct=False):
    if x is None:
        return "-"
    return f"{x*100:.0f}%" if pct else (f"{x:.1f}" if isinstance(x, float) else str(x))


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def build(results: list[dict]) -> str:
    by_agent = defaultdict(list)
    for r in results:
        by_agent[r["agent"]].append(r)
    cats = sorted({r["category"] for r in results})
    lines = ["# Logbook evaluation report", "",
             f"{len(results)} runs, {len({r['task'] for r in results})} tasks, "
             f"{len({r.get('repeat', 0) for r in results})} repeat(s).", "",
             "## Pass rate", "",
             "Runs that failed for infrastructure reasons (API quota, network) are excluded; "
             "their count is in the Outcomes table.", "",
             "| Agent | All | " + " | ".join(cats) + " |",
             "|---|---|" + "---|" * len(cats)]
    for a, rs in by_agent.items():
        rs = [r for r in rs if r["outcome"] != "infra"]
        row = [_fmt(_mean([r["outcome"] == "pass" for r in rs]), True)]
        for c in cats:
            rc = [r for r in rs if r["category"] == c]
            row.append(_fmt(_mean([r["outcome"] == "pass" for r in rc]), True) if rc else "-")
        lines.append(f"| {a} | " + " | ".join(row) + " |")

    lines += ["", "## Outcomes", "", "| Agent | " + " | ".join(FAILURE_CLASSES) + " |",
              "|---|" + "---|" * len(FAILURE_CLASSES)]
    for a, rs in by_agent.items():
        lines.append(f"| {a} | " + " | ".join(str(sum(r['outcome'] == k for r in rs)) for k in FAILURE_CLASSES) + " |")

    metrics = [("llm_calls", "model calls"), ("tool_calls", "tool calls"), ("tool_errors", "tool errors"),
               ("nonzero_exits", "non-zero exits"), ("blocked", "blocked actions"), ("compactions", "compactions"),
               ("input_tokens", "input tokens"), ("output_tokens", "output tokens"), ("seconds", "seconds")]
    lines += ["", "## Process metrics (mean per run)", "",
              "| Agent | " + " | ".join(m[1] for m in metrics) + " |", "|---|" + "---|" * len(metrics)]
    for a, rs in by_agent.items():
        rs = [r for r in rs if r["outcome"] != "infra"]
        lines.append(f"| {a} | " + " | ".join(_fmt(_mean([r.get(k) for r in rs])) for k, _ in metrics) + " |")

    lines += ["", "## Per task", "", "| Task | " + " | ".join(by_agent) + " |", "|---|" + "---|" * len(by_agent)]
    for t in sorted({r["task"] for r in results}):
        cells = []
        for a, rs in by_agent.items():
            rt = [r for r in rs if r["task"] == t]
            cells.append(f"{sum(r['outcome']=='pass' for r in rt)}/{len(rt)}" if rt else "-")
        lines.append(f"| {t} | " + " | ".join(cells) + " |")

    fails = [r for r in results if r["outcome"] != "pass"]
    if fails:
        lines += ["", "## Failures", ""]
        for r in fails[:40]:
            lines.append(f"- **{r['agent']} / {r['task']}** ({r['outcome']}): {(r.get('error') if r['outcome'] == 'infra' else None) or r.get('verify_msg') or r.get('error', '')}"[:300])
    return "\n".join(lines) + "\n"
