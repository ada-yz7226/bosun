"""Minimal MCP client over stdio (JSON-RPC 2.0, one JSON message per line).

Starts a server process, performs the initialize handshake, lists its tools and
exposes each one to the agent as  mcp__<server>__<tool>.
"""
from __future__ import annotations

import json
import select
import subprocess
import time

from .tools import Tool, ToolError

PROTOCOL_VERSION = "2025-06-18"


class MCPClient:
    def __init__(self, name: str, command: list[str], timeout: float = 30.0, env=None):
        self.name, self.command, self.timeout = name, command, timeout
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1, env=env)
        self._id = 0
        self.server_info = self._request("initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "bosun", "version": "0.1"}})
        self._notify("notifications/initialized", {})
        self.tools = self._request("tools/list", {}).get("tools", [])

    def _send(self, msg: dict):
        if self.proc.poll() is not None:
            raise ToolError(f"MCP server '{self.name}' exited (code {self.proc.returncode})")
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method, params):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method, params) -> dict:
        self._id += 1
        rid = self._id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            ready, _, _ = select.select([self.proc.stdout], [], [], max(0.0, deadline - time.time()))
            if not ready:
                break
            line = self.proc.stdout.readline()
            if not line:
                raise ToolError(f"MCP server '{self.name}' closed the connection")
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue                      # ignore stray log lines
            if msg.get("id") != rid:
                continue                      # notifications or other responses
            if "error" in msg:
                raise ToolError(f"MCP error from '{self.name}': {msg['error'].get('message')}")
            return msg.get("result", {})
        raise ToolError(f"MCP server '{self.name}' timed out on {method}")

    def call(self, tool: str, args: dict) -> str:
        res = self._request("tools/call", {"name": tool, "arguments": args})
        text = "\n".join(c.get("text", json.dumps(c)) for c in res.get("content", []))
        if res.get("isError"):
            raise ToolError(text or "MCP tool reported an error")
        return text

    def as_tools(self) -> list[Tool]:
        out = []
        for t in self.tools:
            schema = t.get("inputSchema") or {"type": "object", "properties": {}}
            schema.setdefault("properties", {})
            out.append(Tool(f"mcp__{self.name}__{t['name']}", t.get("description", ""), schema,
                            (lambda tn: (lambda **kw: self.call(tn, kw)))(t["name"]),
                            read_only=bool(t.get("annotations", {}).get("readOnlyHint", False))))
        return out

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
