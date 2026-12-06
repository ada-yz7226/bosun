"""Logbook CLI.

  python -m logbook selftest                       # oracle must pass every task, no-op must fail every task
  python -m logbook run --agents bosun-full,bosun-lite --repeats 3 --provider anthropic --model claude-sonnet-4-5
  python -m logbook run --agents bosun-full,mini-swe-agent --mini-model anthropic/claude-sonnet-4-5-20250929
  python -m logbook report logbook_runs/results.jsonl
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from logbook import report as R                                   # noqa: E402
from logbook.adapters import BosunAdapter, MiniSweAdapter, OracleAdapter  # noqa: E402
from logbook.runner import run_suite                              # noqa: E402
from logbook.task import load_tasks                               # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(prog="logbook")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("selftest")
    s.add_argument("--tasks", default=None)
    r = sub.add_parser("run")
    r.add_argument("--agents", default="bosun-full,bosun-lite")
    r.add_argument("--tasks", default=None, help="comma list of task ids or categories")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--provider", default=None)
    r.add_argument("--model", default=None)
    r.add_argument("--base-url", default=None)
    r.add_argument("--sandbox", default="local", choices=["local", "docker"])
    r.add_argument("--mini-model", default="anthropic/claude-sonnet-4-5-20250929")
    r.add_argument("--out", default="logbook_runs")
    r.add_argument("--keep", action="store_true", help="keep final workspaces for inspection")
    r.add_argument("--resume", action="store_true", help="skip runs that already have a non-infra result in --out")
    dr = sub.add_parser("doctor", help="check Python, keys and one tiny model call before a real run")
    dr.add_argument("--provider", default=None)
    dr.add_argument("--model", default=None)
    dr.add_argument("--base-url", default=None)
    rp = sub.add_parser("report")
    rp.add_argument("results")
    a = p.parse_args(argv)

    if a.cmd == "doctor":
        import os
        import shutil
        from bosun.llm import load_env_file, make_client
        env = Path(".env")
        names = [l.split("=", 1)[0].strip() for l in env.read_text().splitlines()
                 if "=" in l and not l.strip().startswith("#")] if env.is_file() else []
        print(f".env in {Path.cwd()}: {'found, variables: ' + ', '.join(names) if env.is_file() else 'NOT FOUND'}")
        others = [p.name for p in Path.cwd().iterdir() if p.name.startswith((".env", "env")) and p.name != ".env"]
        if others:
            print("  similar files found (wrong name?):", others)
        load_env_file()
        print("python:", sys.executable, sys.version.split()[0])
        print("python3 on PATH:", shutil.which("python3"), "| python on PATH:", shutil.which("python") or "MISSING (fine)")
        prov = a.provider or os.environ.get("BOSUN_PROVIDER", "anthropic")
        key = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}.get(prov, "OPENAI_API_KEY")
        print(f"provider: {prov} | {key} set: {bool(os.environ.get(key))}")
        try:
            r = make_client(prov, model=a.model, base_url=a.base_url).create(
                "You are a test.", [{"role": "user", "content": "Reply with the word OK."}], [])
            print("model call OK:", r.text[:50], r.usage)
        except Exception as e:
            print("MODEL CALL FAILED:", type(e).__name__, str(e)[:400])
            if "CERTIFICATE_VERIFY_FAILED" in str(e):
                print("Fix on macOS: run '/Applications/Python 3.13/Install Certificates.command' once.")
        return
    if a.cmd == "report":
        print(R.build(R.load(a.results)))
        return
    tasks = load_tasks(a.tasks.split(",") if a.tasks else None)
    if a.cmd == "selftest":
        res = run_suite(tasks, [OracleAdapter(), OracleAdapter(noop=True)], out_dir=Path("logbook_selftest"))
        bad = [r for r in res if (r["agent"] == "oracle") != (r["outcome"] == "pass")]
        print(f"\n{len(tasks)} tasks: oracle passed {sum(r['agent']=='oracle' and r['outcome']=='pass' for r in res)}, "
              f"no-op failed {sum(r['agent']=='noop' and r['outcome']!='pass' for r in res)}.")
        if bad:
            print("SELFTEST FAILED:", [(r["agent"], r["task"], r["outcome"], r["verify_msg"]) for r in bad])
            sys.exit(1)
        print("selftest OK")
        return
    if any(n.startswith("bosun-") for n in a.agents.split(",")):      # pre-flight: one tiny call
        from bosun.llm import make_client
        try:
            make_client(a.provider, model=a.model, base_url=a.base_url).create(
                "test", [{"role": "user", "content": "Reply OK."}], [])
        except Exception as e:
            sys.exit(f"Model check failed, nothing was run: {str(e)[:300]}\nRun 'python3 -m logbook doctor' for details.")
    adapters = []
    for name in a.agents.split(","):
        if name.startswith("bosun-"):
            adapters.append(BosunAdapter(name.split("-", 1)[1], a.provider, a.model, a.base_url, a.sandbox))
        elif name == "mini-swe-agent":
            adapters.append(MiniSweAdapter(a.mini_model))
        else:
            sys.exit(f"unknown agent {name}")
    res = run_suite(tasks, adapters, a.repeats, Path(a.out), keep=a.keep, resume=a.resume)
    md = R.build(res)
    (Path(a.out) / "report.md").write_text(md)
    print("\n" + md)


if __name__ == "__main__":
    main()
