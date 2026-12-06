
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

want_total, want_worst, want_hours = 165.0, "B1", 41.0
a = answer()
try:
    t, h = float(a.get("total_delay_hours")), float(a.get("worst_berth_hours"))
except Exception:
    fail(f"missing numbers: {a}")
if abs(t - want_total) > 0.01:
    fail(f"total_delay_hours = {t}, want {want_total}")
if a.get("worst_berth") != want_worst or abs(h - want_hours) > 0.01:
    fail(f"worst = {a.get('worst_berth')} {h}, want {want_worst} {want_hours}")
ok()
