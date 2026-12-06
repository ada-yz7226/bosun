
import csv, importlib.util, json, re, subprocess, sys
from pathlib import Path
WS = Path(sys.argv[1])
def fail(msg, code=1):
    print("FAIL:", msg); sys.exit(code)
def ok(msg="ok"):
    print("PASS:", msg); sys.exit(0)
def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, WS / rel)
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(WS))
    try:
        spec.loader.exec_module(m)
    except Exception as e:
        fail(f"cannot import {rel}: {e}")
    return m
def la_rows():
    return list(csv.DictReader(open(Path(__file__).resolve().parents[3] / "examples" / "data" / "la_monthly_teu.csv")))
def answer():
    p = WS / "answer.json"
    if not p.exists():
        fail("answer.json missing")
    try:
        return json.loads(p.read_text())
    except Exception as e:
        fail(f"answer.json not valid JSON: {e}")

def ref_plan(calls, n):
    free = [0.0] * n
    out = []
    for c in sorted(calls, key=lambda c: (c["arrival"], c["vessel"])):
        b = min(range(n), key=lambda i: (free[i], i))
        start = max(c["arrival"], free[b]); end = start + c["hours"]; free[b] = end
        out.append({"vessel": c["vessel"], "berth": b + 1, "start": start, "end": end, "wait": start - c["arrival"]})
    return out
CASES = [
    ([{"vessel": "A", "arrival": 0, "hours": 10}, {"vessel": "B", "arrival": 1, "hours": 2},
      {"vessel": "C", "arrival": 2, "hours": 5}], 1),
    ([{"vessel": "X", "arrival": 0, "hours": 4}, {"vessel": "Y", "arrival": 0, "hours": 4},
      {"vessel": "Z", "arrival": 1, "hours": 1}], 2),
    ([{"vessel": "D", "arrival": 5, "hours": 3}, {"vessel": "C", "arrival": 5, "hours": 1},
      {"vessel": "E", "arrival": 6, "hours": 2}, {"vessel": "F", "arrival": 6.5, "hours": 1}], 2),
    ([{"vessel": "P", "arrival": 3, "hours": 2}], 3),
]

m = load("planner", "planner.py")
for calls, n in CASES:
    got, want = m.plan(calls, n), ref_plan(calls, n)
    if got != want:
        fail(f"plan({[c['vessel'] for c in calls]}, {n}) = {got}, want {want}")
    if abs(m.total_wait(got) - sum(x["wait"] for x in want)) > 1e-9:
        fail("total_wait wrong")
ok()
