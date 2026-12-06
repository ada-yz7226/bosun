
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

def run(*args):
    r = subprocess.run([sys.executable, "report.py", *args], cwd=WS, capture_output=True, text=True)
    return r.stdout.strip(), r.returncode
tmp = WS / "_check.csv"
tmp.write_text("ym,empty_exp\n2022-05,7\n2024-03,1\n2024-11,2\n")
for args, want in [(("data.csv",), "135"), (("data.csv", "--year", "2024"), "30"),
                   (("_check.csv", "--year", "2024"), "3"), (("_check.csv",), "10")]:
    out, code = run(*args)
    if code != 0 or out != want:
        fail(f"report.py {' '.join(args)} -> {out!r} (exit {code}), want {want}")
ok()
