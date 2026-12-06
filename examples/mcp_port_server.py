#!/usr/bin/env python3
"""A tiny MCP server (stdio, standard library only) that serves Port of Los Angeles
monthly container statistics. Used to demonstrate and test Bosun's MCP client.

Run by the agent with:  python examples/mcp_port_server.py
"""
import csv
import json
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data" / "la_monthly_teu.csv"
ROWS = list(csv.DictReader(DATA.open()))
FIELDS = ["loaded_imp", "empty_imp", "loaded_exp", "empty_exp", "total"]

TOOLS = [
    {"name": "month", "description": "TEU figures for one month at the Port of Los Angeles (ym = 'YYYY-MM').",
     "inputSchema": {"type": "object", "properties": {"ym": {"type": "string"}}, "required": ["ym"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "year_summary", "description": "Yearly totals of loaded/empty imports and exports for a year.",
     "inputSchema": {"type": "object", "properties": {"year": {"type": "integer"}}, "required": ["year"]},
     "annotations": {"readOnlyHint": True}},
    {"name": "coverage", "description": "First and last month available.",
     "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
]


def handle(name, args):
    if name == "coverage":
        return {"first": ROWS[0]["ym"], "last": ROWS[-1]["ym"], "months": len(ROWS)}
    if name == "month":
        for r in ROWS:
            if r["ym"] == args["ym"]:
                return {k: int(r[k]) for k in FIELDS}
        raise ValueError(f"no data for {args['ym']}")
    if name == "year_summary":
        rows = [r for r in ROWS if r["ym"].startswith(str(args["year"]))]
        if not rows:
            raise ValueError(f"no data for {args['year']}")
        tot = {k: sum(int(r[k]) for r in rows) for k in FIELDS}
        tot["months"] = len(rows)
        return tot
    raise ValueError(f"unknown tool {name}")


def reply(rid, result=None, error=None):
    msg = {"jsonrpc": "2.0", "id": rid}
    msg["error" if error else "result"] = error or result
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


for line in sys.stdin:
    try:
        req = json.loads(line)
    except json.JSONDecodeError:
        continue
    method, rid = req.get("method"), req.get("id")
    if rid is None:
        continue                                   # notification
    if method == "initialize":
        reply(rid, {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                    "serverInfo": {"name": "la-port-stats", "version": "0.1"}})
    elif method == "tools/list":
        reply(rid, {"tools": TOOLS})
    elif method == "tools/call":
        p = req.get("params", {})
        try:
            out = handle(p.get("name"), p.get("arguments") or {})
            reply(rid, {"content": [{"type": "text", "text": json.dumps(out)}], "isError": False})
        except Exception as e:                     # tool errors are results, not protocol errors
            reply(rid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
    else:
        reply(rid, error={"code": -32601, "message": f"method not found: {method}"})
