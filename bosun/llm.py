"""Model clients.

Messages use the Anthropic Messages format internally:
  {"role": "user"|"assistant", "content": str | [blocks]}
  blocks: {"type":"text","text":..} {"type":"tool_use","id","name","input"}
          {"type":"tool_result","tool_use_id","content","is_error"}

Clients use only the standard library (urllib), so the harness has no
third-party dependency. Transient failures (429, 5xx, network) are retried
with exponential backoff plus jitter.
"""
from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path
import urllib.error
import urllib.request
from dataclasses import dataclass, field

RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}


@dataclass
class LLMResponse:
    content: list[dict]
    stop_reason: str = "end_turn"
    usage: dict = field(default_factory=dict)

    @property
    def tool_calls(self) -> list[dict]:
        return [b for b in self.content if b.get("type") == "tool_use"]

    @property
    def text(self) -> str:
        return "".join(b.get("text", "") for b in self.content if b.get("type") == "text")


class LLMError(RuntimeError):
    pass


class PromptTooLong(LLMError):
    pass


# Shared request pacing. Free API tiers cap requests per minute (Gemini free: 15/min),
# and every agent and sub-agent in the process draws on the same quota, so the limit is global.
_PACE = {"min_interval": 0.0, "last": 0.0}


def set_rate_limit(requests_per_minute: float | None):
    _PACE["min_interval"] = 60.0 / requests_per_minute if requests_per_minute else 0.0


def _retry_after(headers, detail: str) -> float | None:
    """Server-suggested wait: Retry-After header, or Google's retryDelay / 'retry in Ns'."""
    import re
    v = headers.get("Retry-After") if headers else None
    if v and v.replace(".", "", 1).isdigit():
        return float(v)
    m = re.search(r'"retryDelay":\s*"([\d.]+)s"', detail) or re.search(r"retry in ([\d.]+)\s*s", detail, re.I)
    return float(m.group(1)) if m else None


def _post(url, headers, body, timeout=300, max_retries=6, base_delay=1.0, sleep=time.sleep, max_wait=90.0):
    data = json.dumps(body).encode()
    for attempt in range(max_retries + 1):
        if _PACE["min_interval"]:
            wait = _PACE["last"] + _PACE["min_interval"] - time.monotonic()
            if wait > 0:
                sleep(wait)
            _PACE["last"] = time.monotonic()
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        suggested = None
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            full = e.read().decode(errors="replace")
            detail = full[:500]
            if e.code == 400 and ("prompt is too long" in detail or "context" in detail.lower() and "length" in detail.lower()):
                raise PromptTooLong(detail)
            if e.code not in RETRY_STATUS or attempt == max_retries:
                raise LLMError(f"HTTP {e.code}: {detail}")
            if "per day" in full.lower() or "PerDay" in full:
                raise LLMError(f"HTTP {e.code} daily quota exhausted: {detail}")
            suggested = _retry_after(e.headers, full)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == max_retries:
                raise LLMError(f"network error: {e}")
        if suggested is not None:          # the server told us how long to wait
            sleep(min(suggested + random.uniform(0, 1), max_wait))
        else:                              # exponential backoff with full jitter
            sleep(random.uniform(0, min(base_delay * (2 ** attempt), max_wait)))
    raise LLMError("unreachable")


class AnthropicClient:
    def __init__(self, model=None, api_key=None, base_url=None, max_tokens=8000):
        self.model = model or os.environ.get("BOSUN_MODEL", "claude-sonnet-4-5")
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.base_url = (base_url or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").rstrip("/")
        self.max_tokens = max_tokens

    def create(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse:
        body = {"model": self.model, "system": system, "messages": messages,
                "max_tokens": self.max_tokens}
        if tools:
            body["tools"] = tools
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        j = _post(f"{self.base_url}/v1/messages", headers, body)
        return LLMResponse(j.get("content", []), j.get("stop_reason", "end_turn"), j.get("usage", {}))


class OpenAICompatClient:
    """Any OpenAI-compatible /chat/completions endpoint (OpenAI, DeepSeek, Qwen, Gemini...).
    Converts to and from the internal Anthropic-style format."""

    def __init__(self, model=None, api_key=None, base_url=None, max_tokens=8000):
        self.model = model or os.environ.get("BOSUN_MODEL", "gpt-4o-mini")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.max_tokens = max_tokens

    @staticmethod
    def to_openai(system, messages, tools):
        out = [{"role": "system", "content": system}]
        for m in messages:
            c = m["content"]
            if isinstance(c, str):
                out.append({"role": m["role"], "content": c})
                continue
            if m["role"] == "assistant":
                text = "".join(b.get("text", "") for b in c if b["type"] == "text")
                calls = [{"id": b["id"], "type": "function",
                          "function": {"name": b["name"], "arguments": json.dumps(b["input"])},
                          **b.get("provider_extra", {})}
                         for b in c if b["type"] == "tool_use"]
                msg = {"role": "assistant", "content": text or None}
                if calls:
                    msg["tool_calls"] = calls
                out.append(msg)
            else:
                texts = [b.get("text", "") for b in c if b["type"] == "text"]
                for b in c:
                    if b["type"] == "tool_result":
                        out.append({"role": "tool", "tool_call_id": b["tool_use_id"],
                                    "content": str(b.get("content", ""))})
                if texts:
                    out.append({"role": "user", "content": "\n".join(texts)})
        fns = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                  "parameters": t["input_schema"]}} for t in tools]
        return out, fns

    def create(self, system, messages, tools) -> LLMResponse:
        msgs, fns = self.to_openai(system, messages, tools)
        body = {"model": self.model, "messages": msgs, "max_tokens": self.max_tokens}
        if fns:
            body["tools"] = fns
        headers = {"Authorization": f"Bearer {self.api_key}", "content-type": "application/json"}
        j = _post(f"{self.base_url}/chat/completions", headers, body)
        choice = j["choices"][0]
        msg = choice["message"]
        content = []
        if msg.get("content"):
            content.append({"type": "text", "text": msg["content"]})
        for call in msg.get("tool_calls") or []:
            try:
                args = json.loads(call["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_raw": call["function"].get("arguments")}
            block = {"type": "tool_use", "id": call["id"], "name": call["function"]["name"], "input": args}
            extra = {k: v for k, v in call.items() if k not in ("id", "type", "function", "index")}
            if extra:
                block["provider_extra"] = extra
            content.append(block)
        stop = "tool_use" if msg.get("tool_calls") else "end_turn"
        u = j.get("usage", {})
        return LLMResponse(content, stop, {"input_tokens": u.get("prompt_tokens", 0),
                                           "output_tokens": u.get("completion_tokens", 0)})


class ScriptedLLM:
    """Deterministic stand-in for tests: returns pre-written responses in order.
    Each step is either a string (final text) or a list of (tool_name, input) calls,
    or a callable(system, messages, tools) -> LLMResponse."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def create(self, system, messages, tools):
        self.calls.append({"system": system, "messages": json.loads(json.dumps(messages, default=str)),
                           "tools": [t["name"] for t in tools]})
        if not self.steps:
            return LLMResponse([{"type": "text", "text": "(script exhausted)"}])
        step = self.steps.pop(0)
        if callable(step):
            return step(system, messages, tools)
        if isinstance(step, str):
            return LLMResponse([{"type": "text", "text": step}], usage={"input_tokens": 10, "output_tokens": 5})
        blocks = [{"type": "tool_use", "id": f"call_{len(self.calls)}_{i}", "name": n, "input": a}
                  for i, (n, a) in enumerate(step)]
        return LLMResponse(blocks, "tool_use", {"input_tokens": 10, "output_tokens": 5})


def load_env_file(path=".env"):
    """Read KEY=VALUE lines from a .env file into the environment (existing variables win).
    Keeps API keys out of the shell history and out of the code. Never commit .env."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip('"').strip("'"))


def make_client(provider=None, **kw):
    load_env_file()
    provider = provider or os.environ.get("BOSUN_PROVIDER", "anthropic")
    if provider == "anthropic":
        return AnthropicClient(**kw)
    if provider == "gemini":
        kw = {k: v for k, v in kw.items() if v is not None}
        kw.setdefault("model", os.environ.get("BOSUN_MODEL", "gemini-3.8-flash"))
        kw.setdefault("base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
        kw.setdefault("api_key", os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", ""))
        # free tier: 15 requests/min; leave headroom. Override with BOSUN_MAX_RPM (0 = no pacing).
        set_rate_limit(float(os.environ.get("BOSUN_MAX_RPM", "13")))
        return OpenAICompatClient(**kw)
    if provider in ("openai", "openai_compat", "deepseek", "qwen"):
        return OpenAICompatClient(**kw)
    raise ValueError(f"unknown provider {provider}")
