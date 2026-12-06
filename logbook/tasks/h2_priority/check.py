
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

def run(csvtext, n):
    f = WS / "_c.csv"; f.write_text(csvtext)
    r = subprocess.run([sys.executable, "cli.py", "_c.csv", str(n)], cwd=WS, capture_output=True, text=True)
    if r.returncode != 0:
        fail(f"cli.py crashed: {r.stderr[-300:]}")
    return [l.split() for l in r.stdout.strip().splitlines()]
rows = run("vessel,arrival,hours,priority\nA,0,5,\nB,1,2,1\nC,1,1,0\nD,0,1,2\n", 1)
if [r[0] for r in rows] != ["D", "B", "A", "C"]:
    fail(f"order with priorities = {[r[0] for r in rows]}, want D B A C")
if [r[-1] for r in rows] != ["2", "1", "0", "0"]:
    fail(f"priority column = {[r[-1] for r in rows]}, want 2 1 0 0")
rows = run("vessel,arrival,hours\nB,1,2\nA,0,5\n", 1)
if [r[0] for r in rows] != ["A", "B"] or [r[-1] for r in rows] != ["0", "0"]:
    fail(f"file without priority column: {rows}")
ok()
