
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

I = lambda r, k: int(r[k])
def tot(y):
    return sum(sum(I(r, k) for k in ("loaded_imp", "empty_imp", "loaded_exp", "empty_exp"))
               for r in la_rows() if r["ym"].startswith(y) and r["ym"] not in ("2023-03", "2024-08"))
t23, t24 = tot("2023"), tot("2024")
want = {"total_2023": t23, "total_2024": t24, "growth_pct": round(100 * (t24 - t23) / t23, 1)}
a = answer()
for k, w in want.items():
    try:
        g = float(a.get(k))
    except Exception:
        fail(f"{k} missing: {a.get(k)!r}")
    if abs(g - w) > (0.11 if k == "growth_pct" else 1):
        fail(f"{k} = {g}, want {w}")
ok(str(want))
