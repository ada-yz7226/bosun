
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

import collections
tot = collections.Counter()
for r in la_rows():
    y = int(r["ym"][:4])
    if 2000 <= y <= 2025:
        tot[y] += int(r["empty_exp"])
year, val = tot.most_common(1)[0]
p = WS / "report.md"
if not p.exists():
    fail("report.md missing")
text = p.read_text()
if str(year) not in text:
    fail(f"peak year {year} not mentioned")
nums = []
for m in re.finditer(r"(\d[\d,]*\.?\d*)\s*(million|m\b)?", text, re.I):
    n = float(m.group(1).replace(",", ""))
    nums.append(n * 1e6 if m.group(2) else n)
if not any(abs(n - val) / val < 0.01 for n in nums):
    fail(f"peak value {val} (within 1%) not found in report")
ok(f"{year}: {val}")
