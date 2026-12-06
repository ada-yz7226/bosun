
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

m = load("stats", "stats.py")
cases = [(([1, 2, 3, 4], 2), [1.5, 2.5, 3.5]), (([5], 1), [5.0]), (([1, 2, 3], 3), [2.0]), (([1, 2], 3), [])]
for (xs, k), want in cases:
    got = m.moving_average(xs, k)
    if got != want:
        fail(f"moving_average({xs},{k}) = {got}, want {want}")
ok()
