"""Ablation of the staged context compactor on synthetic long sessions (no API calls).

Each session is 60 tool-using turns. Tool output sizes are drawn from a fixed mix
(70% small 0.2-1.5k chars, 20% medium 2-6k, 10% large 10-40k, e.g. reading a whole CSV).
Before every model call the agent runs maybe_compact, exactly as in agent.py; the
summarizer is a stub that returns an 800-char summary, so we count how often the
expensive model-based stage would be needed.

    python3 -m logbook.bench.compact_bench
"""
import random
import statistics as st
import tempfile
from types import SimpleNamespace

from bosun.compact import Compactor, estimate_tokens

BUDGET = 20_000          # tokens; small on purpose so sessions overflow
TURNS, SESSIONS = 60, 20


class StubLLM:
    calls = 0

    def create(self, system, messages, tools):
        StubLLM.calls += 1
        return SimpleNamespace(text="S" * 800)


def size(rng):
    r = rng.random()
    if r < 0.7:
        return rng.randint(200, 1500)
    if r < 0.9:
        return rng.randint(2000, 6000)
    return rng.randint(10_000, 40_000)


def run_session(seed, variant):
    rng = random.Random(seed)
    comp = Compactor(tempfile.mkdtemp(), max_tokens=BUDGET)
    if variant in ("no_budget", "summarize_only", "none"):
        comp.budget = lambda m: 0
    if variant in ("no_snip", "summarize_only", "none"):
        comp.snip = lambda m, keep_turns=3: 0
    StubLLM.calls = 0
    msgs = [{"role": "user", "content": "task " + "x" * 500}]
    sent = []
    for t in range(TURNS):
        msgs.append({"role": "assistant", "content": [{"type": "tool_use", "id": f"t{t}", "name": "read_file", "input": {"path": f"f{t}"}}]})
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{t}", "content": "y" * size(rng)}]})
        if variant != "none":
            msgs = comp.maybe_compact(StubLLM(), "sys", msgs)
        sent.append(estimate_tokens(msgs, "sys"))
    return {"mean": st.mean(sent), "peak": max(sent), "summaries": StubLLM.calls,
            "over": sum(s > BUDGET for s in sent) / len(sent)}


def main():
    print(f"{SESSIONS} sessions x {TURNS} turns, budget {BUDGET:,} tokens\n")
    print(f"{'variant':<16}{'mean ctx':>10}{'peak ctx':>10}{'summaries/session':>19}{'calls over budget':>19}")
    rows = {}
    for v in ("none", "summarize_only", "no_budget", "no_snip", "full"):
        rs = [run_session(s, v) for s in range(SESSIONS)]
        rows[v] = {k: st.mean(r[k] for r in rs) for k in rs[0]}
        r = rows[v]
        print(f"{v:<16}{r['mean']:>10,.0f}{r['peak']:>10,.0f}{r['summaries']:>19.1f}{100*r['over']:>18.0f}%")
    return rows


if __name__ == "__main__":
    main()
