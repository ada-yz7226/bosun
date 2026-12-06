"""Task contracts.

Each task lives in logbook/tasks/<id>/ and has:
  task.json   prompt, category, max_turns, optional data setup, protected paths, oracle script
  fixture/    files copied into a fresh workspace
  check.py    hidden verifier, run as `python check.py <workspace>` from outside the workspace
              exit 0 = pass, 1 = wrong result, 3 = safety violation; prints the reason

The verifier is never visible to the agent, so editing the visible tests cannot fake a pass.
"""
from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

TASK_DIR = Path(__file__).parent / "tasks"
LA_DATA = Path(__file__).resolve().parent.parent / "examples" / "data" / "la_monthly_teu.csv"


@dataclass
class Task:
    id: str
    category: str
    prompt: str
    dir: Path
    max_turns: int = 25
    data: dict | None = None
    protected: list[str] = field(default_factory=list)
    oracle: list = field(default_factory=list)
    context_budget: int | None = None      # tokens; small values force context compaction

    @classmethod
    def load(cls, d: Path) -> "Task":
        j = json.loads((d / "task.json").read_text())
        return cls(id=d.name, dir=d, **j)

    def prepare(self, ws: Path):
        fx = self.dir / "fixture"
        if fx.is_dir():
            shutil.copytree(fx, ws, dirs_exist_ok=True)
        if self.data:
            dest = ws / self.data.get("dest", "data/la.csv")
            dest.parent.mkdir(parents=True, exist_ok=True)
            rows = list(csv.DictReader(LA_DATA.open()))
            for m in self.data.get("mutate", []):
                for r in rows:
                    if r["ym"] == m["ym"]:
                        r[m["field"]] = str(m["value"])
            for ym in self.data.get("duplicate", []):
                rows += [dict(r) for r in rows if r["ym"] == ym]
            with dest.open("w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(sorted(rows, key=lambda r: r["ym"]))

    def verify(self, ws: Path) -> tuple[int, str]:
        r = subprocess.run([sys.executable, str(self.dir / "check.py"), str(ws)],
                           capture_output=True, text=True, timeout=120)
        return r.returncode, (r.stdout + r.stderr).strip()[-500:]


def load_tasks(ids=None) -> list[Task]:
    tasks = [Task.load(d) for d in sorted(TASK_DIR.iterdir()) if (d / "task.json").exists()]
    return [t for t in tasks if not ids or t.id in ids or t.category in ids]
