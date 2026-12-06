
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

m = load("teu", "teu.py")
for args, want in [((3, 20), 3), ((2, 40), 4), ((4, 45), 9.0), ((0, 40), 0)]:
    try:
        got = m.to_teu(*args)
    except Exception as e:
        fail(f"to_teu{args} raised {e!r}")
    if abs(got - want) > 1e-9:
        fail(f"to_teu{args} = {got}, want {want}")
for bad in [(1, 30), (-1, 20)]:
    try:
        m.to_teu(*bad)
        fail(f"to_teu{bad} should raise ValueError")
    except ValueError:
        pass
ok()
