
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

for f in ["geo.py", "route.py", "ports.py"]:
    if re.search(r"\bdist\b", (WS / f).read_text()):
        fail(f"old name 'dist' still referenced in {f}")
geo = load("geo", "geo.py"); route = load("route", "route.py"); ports = load("ports", "ports.py")
d = ports.shanghai_to_la()
if not 10400 < d < 10600:
    fail(f"distance changed: {d}")
if abs(route.route_length([(0, 0), (0, 1), (0, 2)]) - 2 * geo.haversine_km((0, 0), (0, 1))) > 1e-6:
    fail("route_length wrong")
ok()
