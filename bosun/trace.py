"""Structured event log of a run (JSON lines). The evaluation harness reads these
trajectories to compute process metrics, not just pass/fail."""
from __future__ import annotations

import json
import time
from pathlib import Path


class Tracer:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.events: list[dict] = []
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, kind: str, **data):
        ev = {"t": round(time.time(), 3), "kind": kind, **data}
        self.events.append(ev)
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps(ev, default=str, ensure_ascii=False) + "\n")
        return ev

    def count(self, kind: str, **match) -> int:
        return sum(1 for e in self.events if e["kind"] == kind and all(e.get(k) == v for k, v in match.items()))
