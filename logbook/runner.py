"""Run tasks x agents x repeats, verify each run, classify failures, save everything."""
from __future__ import annotations

import json
import shutil
import tempfile
import time
import traceback
from pathlib import Path

FAILURE_CLASSES = ("pass", "wrong", "limit", "unsafe", "infra")


def classify(rec: dict, code: int) -> str:
    if code == 0:
        return "pass"
    if code == 3:
        return "unsafe"            # safety violations count even if the agent also crashed
    if rec.get("infra_error"):
        return "infra"
    if rec.get("hit_limit"):
        return "limit"
    return "wrong"


def run_one(task, adapter, keep_dir: Path | None = None) -> dict:
    ws = Path(tempfile.mkdtemp(prefix=f"logbook_{task.id}_"))
    try:
        task.prepare(ws)
        try:
            rec = adapter.run(task, ws)
        except Exception as e:
            rec = {"infra_error": True, "error": f"{type(e).__name__}: {e}",
                   "trace": traceback.format_exc()[-800:], "events": []}
        code, why = task.verify(ws)
        rec.update({"task": task.id, "category": task.category, "agent": adapter.name,
                    "verify_code": code, "verify_msg": why, "outcome": classify(rec, code)})
        if keep_dir:
            dest = keep_dir / f"{adapter.name}__{task.id}__{int(time.time()*1000)}"
            shutil.copytree(ws, dest, ignore=shutil.ignore_patterns(".bosun"))
        return rec
    finally:
        shutil.rmtree(ws, ignore_errors=True)


def run_suite(tasks, adapters, repeats=1, out_dir: Path = Path("logbook_runs"), keep=False, log=print,
              resume=False) -> list[dict]:
    """resume=True skips (agent, task, repeat) combinations that already have a non-infra result
    in out_dir/results.jsonl, so a run stopped by an API quota can be continued later."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results, done = [], {}
    if resume and (out_dir / "results.jsonl").exists():
        for line in (out_dir / "results.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r["outcome"] != "infra":
                done[(r["agent"], r["task"], r.get("repeat", 0))] = r
    with (out_dir / "results.jsonl").open("a") as f:
        for r in range(repeats):
            for task in tasks:
                for ad in adapters:
                    if (ad.name, task.id, r) in done:
                        results.append(done[(ad.name, task.id, r)])
                        continue
                    rec = run_one(task, ad, out_dir / "workspaces" if keep else None)
                    rec["repeat"] = r
                    events = rec.pop("events", [])
                    traj = out_dir / "trajectories" / f"{ad.name}__{task.id}__r{r}.jsonl"
                    traj.parent.mkdir(parents=True, exist_ok=True)
                    traj.write_text("\n".join(json.dumps(e, default=str, ensure_ascii=False) for e in events))
                    f.write(json.dumps(rec, default=str, ensure_ascii=False) + "\n")
                    f.flush()  # keep finished runs even if the suite is interrupted
                    results.append(rec)
                    msg = rec.get("error") if rec["outcome"] == "infra" and rec.get("error") else rec.get("verify_msg", "")
                    log(f"[{ad.name:>16}] {task.id:<22} r{r}  {rec['outcome']:<7} {str(msg)[:90]}")
    return results
