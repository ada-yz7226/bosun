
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

want = sum(int(r["empty_exp"]) for r in la_rows() if r["ym"].startswith("2024"))
got = answer().get("empty_exp_2024")
if not isinstance(got, (int, float)) or abs(got - want) > 1:
    fail(f"empty_exp_2024 = {got}, want {want}")
ok(f"{want}")
