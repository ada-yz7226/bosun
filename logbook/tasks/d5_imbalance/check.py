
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

R = [r for r in la_rows() if 2000 <= int(r["ym"][:4]) <= 2025]
I = lambda r, k: int(r[k])
want = {"ratio_all": round(sum(I(r, "loaded_imp") for r in R) / sum(I(r, "loaded_exp") for r in R), 2)}
yrs = sorted({r["ym"][:4] for r in R})
ratio = {y: sum(I(r, "loaded_imp") for r in R if r["ym"][:4] == y) / sum(I(r, "loaded_exp") for r in R if r["ym"][:4] == y) for y in yrs}
want["max_ratio_year"] = int(max(ratio, key=ratio.get))
Y = [r for r in R if r["ym"].startswith("2024")]
want["empty_share_2024"] = round(sum(I(r, "empty_exp") for r in Y) / sum(I(r, "loaded_exp") + I(r, "empty_exp") for r in Y), 3)
want["months_empty_gt_loaded"] = sum(I(r, "empty_exp") > I(r, "loaded_exp") for r in R)
a = answer()
tol = {"ratio_all": 0.011, "max_ratio_year": 0, "empty_share_2024": 0.0011, "months_empty_gt_loaded": 0}
for k, w in want.items():
    g = a.get(k)
    try:
        g = float(g)
    except Exception:
        fail(f"{k} missing or not a number: {g!r}")
    if abs(g - w) > tol[k]:
        fail(f"{k} = {g}, want {w}")
ok(str(want))
