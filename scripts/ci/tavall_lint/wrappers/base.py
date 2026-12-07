"""Canonical Tavall third-party tool wrapper base contract (THIRD_PARTY_TOOL_BOUNDARIES.md)."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess


CANONICAL_TOOL_DIRS: tuple[Path, ...] = (
    Path("/srv/dev-storage/third-party-applications/tavall-lint-tools/node_modules/.bin"),
    Path("/srv/dev-storage/third-party-applications/github-cli/current/bin"),
    Path.home() / ".local" / "bin",
    Path("/usr/local/bin"),
    Path("/usr/bin"),
)


@dataclass(frozen=True)
class ToolExecutionResult:
    """Typed result returned by every Tavall third-party tool wrapper."""

    wrapper_name: str
    tool_name: str
    executable: str | None
    available: bool
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None


def resolve_tool_binary(binary_name: str) -> str | None:
    """Resolve a pinned third-party executable from PATH or canonical Tavall tool directories."""
    on_path = shutil.which(binary_name)
    if on_path:
        return on_path
    for directory in CANONICAL_TOOL_DIRS:
        candidate = directory / binary_name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


class TavallToolWrapper:
    """Base wrapper owning discovery, version check, process invocation, timeout, and error translation."""

    wrapper_name: str = "tavall-tool"
    binary_name: str = ""
    version_args: tuple[str, ...] = ("--version",)
    default_timeout_s: int = 90

    def executable(self) -> str | None:
        return resolve_tool_binary(self.binary_name)

    def version(self) -> str | None:
        exe = self.executable()
        if not exe:
            return None
        try:
            proc = subprocess.run(
                [exe, *self.version_args],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        combined = (proc.stdout or proc.stderr).strip()
        return combined.splitlines()[0].strip() if combined else None

    def invoke(
        self,
        args: list[str],
        *,
        cwd: Path,
        timeout_s: int | None = None,
    ) -> ToolExecutionResult:
        exe = self.executable()
        if not exe:
            return ToolExecutionResult(
                wrapper_name=self.wrapper_name,
                tool_name=self.binary_name,
                executable=None,
                available=False,
                exit_code=127,
                stdout="",
                stderr="",
                error=f"{self.wrapper_name}: upstream binary '{self.binary_name}' is not installed",
            )
        limit = timeout_s or self.default_timeout_s
        try:
            proc = subprocess.run(
                [exe, *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=limit,
                check=False,
            )
            return ToolExecutionResult(
                wrapper_name=self.wrapper_name,
                tool_name=self.binary_name,
                executable=exe,
                available=True,
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
            )
        except subprocess.TimeoutExpired as exc:
            return ToolExecutionResult(
                wrapper_name=self.wrapper_name,
                tool_name=self.binary_name,
                executable=exe,
                available=True,
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
                timed_out=True,
                error=f"{self.wrapper_name}: timed out after {limit}s",
            )
        except OSError as exc:
            return ToolExecutionResult(
                wrapper_name=self.wrapper_name,
                tool_name=self.binary_name,
                executable=exe,
                available=False,
                exit_code=126,
                stdout="",
                stderr="",
                error=f"{self.wrapper_name}: failed to execute '{self.binary_name}': {exc}",
            )
