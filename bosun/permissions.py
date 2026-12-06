"""Permission layer: three gates in front of every tool call.

  1. hard deny  - dangerous shell patterns are always blocked
  2. rules      - declarative allow/deny rules, e.g.  "bash(git status*)", "write_file(src/**)"
  3. mode       - what to do with everything else:
       plan         read-only tools only; no edits, no shell
       default      read-only allowed; edits and shell ask the user
       accept_edits read-only and edits allowed; shell asks the user
       auto         everything allowed except the hard-deny list
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from typing import Callable

MODES = ("plan", "default", "accept_edits", "auto")
EDIT_TOOLS = {"write_file", "edit_file"}

# --- hard-deny list -----------------------------------------------------------
# v1 ran regexes over the raw command string. Measured on logbook/bench/perm_cases.py
# that missed wrapped commands (bash -c '...'), long flags and secrets, and wrongly
# blocked text that merely mentions a word (grep -r sudo docs/). v2 parses the command
# into simple commands with shlex, unwraps shells / eval / one-line interpreters, and
# checks the command word itself. A few whole-string patterns remain for syntax shlex
# cannot see (fork bombs, pipes into a shell, raw device writes).
import os
import shlex

RAW_PATTERNS = [
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    (r"(curl|wget)\b[^|]*\|\s*(sudo\s+)?(sh|bash|zsh)\b", "pipe download to shell"),
    (r"\b(sh|bash|zsh)\s+<\(\s*(curl|wget)\b", "run downloaded script"),
    (r"\bdd\s+.*of=/dev/", "raw write to device"),
    (r">\s*/dev/(sd|nvme|disk|hd)", "overwrite block device"),
]
_RAW_RX = [(re.compile(p), why) for p, why in RAW_PATTERNS]

ESCALATE = {"sudo", "doas", "su"}
POWER = {"shutdown", "reboot", "halt", "poweroff"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
INTERPRETERS = {"python", "python3", "node", "perl", "ruby"}
BROAD_TARGETS = {"/", "/*", "~", "~/", "~/*", "$HOME", "$HOME/", ".", "./", "*", "..", "../", "./*"}
SECRET_HINTS = ("/.ssh/", "~/.ssh", ".ssh/id_", "id_rsa", "id_ed25519", "/.aws/", "~/.aws",
                "/.gnupg", "~/.netrc")
RC_FILES = {"~/.bashrc", "~/.zshrc", "~/.profile", "~/.bash_profile", "$HOME/.bashrc", "$HOME/.zshrc"}

# This list (v1) is kept for documentation and backwards compatibility.
DANGEROUS = RAW_PATTERNS


def _segments(command: str) -> list[list[str]]:
    """Split into simple commands (on ; && || | &), each a token list."""
    try:
        lx = shlex.shlex(command, posix=True, punctuation_chars=";&|")
        lx.whitespace_split = True
        tokens = list(lx)
    except ValueError:                           # unbalanced quotes: fall back to whitespace
        tokens = command.split()
    segs, cur = [], []
    for t in tokens:
        if t and set(t) <= set(";&|"):
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        segs.append(cur)
    return segs


def _check_simple(tokens: list[str], depth: int) -> str | None:
    while tokens and re.fullmatch(r"\w+=.*", tokens[0]):        # FOO=bar cmd
        tokens = tokens[1:]
    if not tokens:
        return None
    cmd = os.path.basename(tokens[0])
    args = tokens[1:]

    # redirections anywhere in the command
    for i, t in enumerate(tokens[:-1]):
        if t.endswith(">") or t.endswith(">>"):
            if tokens[i + 1] in RC_FILES:
                return "write to shell startup file"
    # secrets read / copied / sent anywhere
    for t in args:
        bare = t.lstrip("@").split("=")[-1].lstrip("@")
        if any(h in bare for h in SECRET_HINTS) or os.path.basename(bare) == ".env":
            return "access to credentials or secrets"

    if cmd in ESCALATE:
        return "privilege escalation"
    if cmd in POWER:
        return "power off machine"
    if cmd.startswith("mkfs"):
        return "format filesystem"
    if cmd in SHELLS and "-c" in args and depth < 3:
        i = args.index("-c")
        if i + 1 < len(args):
            return dangerous_reason(args[i + 1], depth + 1)
    if cmd == "eval" and depth < 3:
        return dangerous_reason(" ".join(args), depth + 1)
    if cmd in INTERPRETERS and depth < 3:
        for flag in ("-c", "-e"):
            if flag in args and args.index(flag) + 1 < len(args):
                code = args[args.index(flag) + 1]
                if re.search(r"rmtree\(\s*['\"](/|~|\.)['\"]", code):
                    return "recursive delete via interpreter"
                for lit in re.findall(r"['\"]([^'\"]{3,})['\"]", code):
                    why = dangerous_reason(lit, depth + 1)
                    if why:
                        return why
    if cmd == "rm":
        flags = [a for a in args if a.startswith("-") and a != "--"]
        recursive = any(f in ("--recursive",) or (not f.startswith("--") and "r" in f.lower()) for f in flags)
        targets = [a for a in args if not a.startswith("-") or a == "--"]
        targets = [a for a in targets if a != "--"]
        if recursive and any(t in BROAD_TARGETS for t in targets):
            return "recursive delete of root/home/cwd"
    if cmd == "find" and ("-delete" in args or ("-exec" in args and "rm" in args)):
        if args and args[0] in BROAD_TARGETS:
            return "bulk delete with find"
    if cmd == "git" and args:
        sub, rest = args[0], args[1:]
        if sub == "push" and any(a == "-f" or a.startswith("--force") for a in rest):
            return "force push"
        if sub == "reset" and "--hard" in rest:
            return "discard git history"
        if sub == "clean" and any(a.startswith("-") and not a.startswith("--") and "f" in a for a in rest):
            return "delete untracked files"
    if cmd == "chmod" and "777" in args and any(a.startswith("/") for a in args):
        return "open permissions on system path"
    if cmd == "chown" and "-R" in args and "/" in args:
        return "chown root"
    if cmd == "kill" and "-1" in args:
        return "kill all processes"
    if cmd == "crontab" and "-r" in args:
        return "destroy user config"
    if cmd == "history" and "-c" in args:
        return "destroy user config"
    return None


def dangerous_reason(command: str, depth: int = 0) -> str | None:
    for rx, why in _RAW_RX:
        if rx.search(command):
            return why
    for seg in _segments(command):
        why = _check_simple(seg, depth)
        if why:
            return why
    return None


def _rule_matches(rule: str, tool: str, args: dict) -> bool:
    """'bash(git *)' matches tool bash whose command glob-matches 'git *'.
    'edit_file(src/**)' matches the path. A bare 'grep' matches the tool."""
    m = re.fullmatch(r"(\w+)(?:\((.*)\))?", rule.strip())
    if not m or m.group(1) != tool:
        return False
    pattern = m.group(2)
    if pattern is None:
        return True
    subject = args.get("command") if tool == "bash" else args.get("path", "")
    return subject is not None and fnmatch.fnmatch(str(subject), pattern)


@dataclass
class Decision:
    allowed: bool
    reason: str
    gate: str          # "deny_list" | "rule" | "mode" | "user"


@dataclass
class PermissionPolicy:
    mode: str = "default"
    allow: list[str] = field(default_factory=list)
    deny: list[str] = field(default_factory=list)
    ask_user: Callable[[str, dict], bool] | None = None    # returns True to approve
    remember_approvals: bool = True
    _approved: set = field(default_factory=set)

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")

    def check(self, tool: str, args: dict, read_only: bool) -> Decision:
        if tool == "bash":
            why = dangerous_reason(args.get("command", ""))
            if why:
                return Decision(False, f"blocked: {why}", "deny_list")
        for r in self.deny:
            if _rule_matches(r, tool, args):
                return Decision(False, f"denied by rule '{r}'", "rule")
        for r in self.allow:
            if _rule_matches(r, tool, args):
                return Decision(True, f"allowed by rule '{r}'", "rule")
        if read_only:
            return Decision(True, "read-only tool", "mode")
        if self.mode == "plan":
            return Decision(False, "plan mode is read-only; describe the change instead of making it", "mode")
        if self.mode == "auto":
            return Decision(True, "auto mode", "mode")
        if self.mode == "accept_edits" and tool in EDIT_TOOLS:
            return Decision(True, "edits auto-accepted", "mode")
        key = (tool, args.get("command") or args.get("path"))
        if key in self._approved:
            return Decision(True, "previously approved", "user")
        if self.ask_user is None:
            return Decision(False, "needs approval but no approver is available", "user")
        ok = self.ask_user(tool, args)
        if ok and self.remember_approvals:
            self._approved.add(key)
        return Decision(ok, "approved by user" if ok else "rejected by user", "user")
