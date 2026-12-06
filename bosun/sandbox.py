"""Where shell commands run: on the host, or inside a throw-away Docker container.

DockerExecutor mounts only the workspace, disables networking by default and
caps memory/CPU, so a bad command cannot touch the rest of the machine.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

MAX_OUTPUT = 30_000


def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    half = MAX_OUTPUT // 2
    return text[:half] + f"\n...[{len(text) - MAX_OUTPUT} chars truncated]...\n" + text[-half:]


class LocalExecutor:
    name = "local"

    def __init__(self, workdir: Path):
        self.workdir = Path(workdir)

    def run(self, command: str, timeout: int = 120) -> tuple[int, str]:
        try:
            r = subprocess.run(command, shell=True, cwd=self.workdir, capture_output=True,
                               text=True, errors="replace", timeout=timeout)
            return r.returncode, _clip((r.stdout + r.stderr).strip() or "(no output)")
        except subprocess.TimeoutExpired:
            return 124, f"Error: command timed out after {timeout}s"


class DockerExecutor:
    name = "docker"

    def __init__(self, workdir: Path, image: str = "python:3.12-slim", network: bool = False,
                 memory: str = "1g", cpus: str = "1"):
        if not shutil.which("docker"):
            raise RuntimeError("docker not found on PATH")
        self.workdir = Path(workdir).resolve()
        self.image, self.network, self.memory, self.cpus = image, network, memory, cpus

    def command_line(self, command: str) -> list[str]:
        args = ["docker", "run", "--rm", "-i", "-v", f"{self.workdir}:/workspace", "-w", "/workspace",
                f"--memory={self.memory}", f"--cpus={self.cpus}", "--pids-limit=256"]
        if not self.network:
            args.append("--network=none")
        return args + [self.image, "sh", "-c", command]

    def run(self, command: str, timeout: int = 120) -> tuple[int, str]:
        try:
            r = subprocess.run(self.command_line(command), capture_output=True, text=True,
                               errors="replace", timeout=timeout)
            return r.returncode, _clip((r.stdout + r.stderr).strip() or "(no output)")
        except subprocess.TimeoutExpired:
            return 124, f"Error: command timed out after {timeout}s (container killed)"


def make_executor(kind: str, workdir: Path, **kw):
    if kind == "docker":
        return DockerExecutor(workdir, **kw)
    return LocalExecutor(workdir)
