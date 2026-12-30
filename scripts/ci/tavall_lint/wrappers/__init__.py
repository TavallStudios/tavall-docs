"""Canonical Tavall wrappers for all third-party lint binaries and AST parsers."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from tavall_lint.wrappers.base import (
    CANONICAL_TOOL_DIRS,
    TavallToolWrapper,
    ToolExecutionResult,
    resolve_tool_binary,
)


class TavallGitHubWrapper(TavallToolWrapper):
    wrapper_name = "tavall-gh"
    binary_name = "gh"

    def pull_request(self, repository: str, number: str) -> dict[str, Any]:
        result = self.invoke(["pr", "view", number, "-R", repository, "--json", "body,files,comments"],
                             cwd=Path.cwd())
        if result.exit_code:
            raise OSError(result.error or result.stderr or "Unable to read pull request")
        return json.loads(result.stdout)


class TavallOxlintWrapper(TavallToolWrapper):
    wrapper_name = "tavall-oxlint"
    binary_name = "oxlint"

    def lint_files(self, root: Path, files: list[Path]) -> ToolExecutionResult:
        return self.invoke(
            ["--format", "unix", "-D", "correctness", *[p.as_posix() for p in files]],
            cwd=root,
        )


class TavallAstGrepWrapper(TavallToolWrapper):
    wrapper_name = "tavall-ast-grep"
    binary_name = "ast-grep"

    def search_pattern(self, root: Path, pattern: str, language: str, files: list[str]) -> tuple[ToolExecutionResult, list[dict[str, Any]]]:
        res = self.invoke(
            ["run", "--pattern", pattern, "--lang", language, "--json=compact", *files],
            cwd=root,
        )
        matches: list[dict[str, Any]] = []
        if res.available and res.exit_code == 0 and res.stdout.strip().startswith("["):
            try:
                parsed = json.loads(res.stdout)
                if isinstance(parsed, list):
                    matches = parsed
            except json.JSONDecodeError:
                matches = []
        return res, matches


class TavallRuffWrapper(TavallToolWrapper):
    wrapper_name = "tavall-ruff"
    binary_name = "ruff"

    def check_files(self, root: Path, files: list[Path], *, select: str = "F,E9,E722,B006") -> ToolExecutionResult:
        return self.invoke(
            ["check", "--no-cache", "--output-format", "concise", "--select", select, *[p.as_posix() for p in files]],
            cwd=root,
        )

    def fix_unused_imports(self, root: Path, files: list[Path]) -> ToolExecutionResult:
        return self.invoke(
            ["check", "--no-cache", "--fix", "--select", "F401", "--quiet", *[p.as_posix() for p in files]],
            cwd=root,
        )


class TavallShellCheckWrapper(TavallToolWrapper):
    wrapper_name = "tavall-shellcheck"
    binary_name = "shellcheck"

    def check_scripts(self, root: Path, scripts: list[str]) -> ToolExecutionResult:
        return self.invoke(["--severity=error", "--format=gcc", *scripts], cwd=root)


class TavallYamllintWrapper(TavallToolWrapper):
    wrapper_name = "tavall-yamllint"
    binary_name = "yamllint"

    STRUCTURAL_CFG = (
        "{extends: default, rules: {line-length: disable, document-start: disable, "
        "truthy: disable, comments: disable, comments-indentation: disable, "
        "indentation: disable, new-line-at-end-of-file: disable, trailing-spaces: disable, "
        "empty-lines: disable, colons: disable, hyphens: disable, brackets: disable, "
        "braces: disable, commas: disable, key-duplicates: enable}}"
    )

    def check_configs(self, root: Path, files: list[Path]) -> ToolExecutionResult:
        return self.invoke(
            ["-f", "parsable", "-d", self.STRUCTURAL_CFG, *[p.as_posix() for p in files]],
            cwd=root,
        )


class TavallJdepsWrapper(TavallToolWrapper):
    wrapper_name = "tavall-jdeps"
    binary_name = "jdeps"
    version_args = ("-version",)

    def check_jdk_internals(self, root: Path, jar: Path) -> ToolExecutionResult:
        return self.invoke(["--jdk-internals", str(jar)], cwd=root)


class TavallMarkdownlintWrapper(TavallToolWrapper):
    wrapper_name = "tavall-markdownlint"
    binary_name = "markdownlint-cli2"

    def check_docs(self, root: Path, files: list[Path]) -> ToolExecutionResult:
        with TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / ".markdownlint-cli2.jsonc"
            cfg_file.write_text(
                json.dumps({"config": {"default": False, "MD042": True, "MD045": True}}),
                encoding="utf-8",
            )
            return self.invoke(
                ["--config", str(cfg_file), *[p.as_posix() for p in files]],
                cwd=root,
            )


class TavallTreeSitterWrapper:
    """Wrapper owning third-party tree_sitter_language_pack discovery and parser lifecycle."""

    wrapper_name = "tavall-tree-sitter"

    def __init__(self) -> None:
        self._parsers: dict[str, Any] = {}
        try:
            from tree_sitter_language_pack import get_parser as _get_parser
            self._get_parser: Any = _get_parser
        except ImportError:  # pragma: no cover
            self._get_parser = None

    def available(self) -> bool:
        return self._get_parser is not None

    def parser_for(self, language: str) -> Any | None:
        if self._get_parser is None:
            return None
        if language not in self._parsers:
            self._parsers[language] = self._get_parser(language)
        return self._parsers[language]


GITHUB = TavallGitHubWrapper()
OXLINT = TavallOxlintWrapper()
AST_GREP = TavallAstGrepWrapper()
RUFF = TavallRuffWrapper()
SHELLCHECK = TavallShellCheckWrapper()
YAMLLINT = TavallYamllintWrapper()
JDEPS = TavallJdepsWrapper()
MARKDOWNLINT = TavallMarkdownlintWrapper()
TREE_SITTER = TavallTreeSitterWrapper()

ALL_CLI_WRAPPERS: tuple[TavallToolWrapper, ...] = (
    GITHUB,
    OXLINT,
    AST_GREP,
    RUFF,
    SHELLCHECK,
    YAMLLINT,
    JDEPS,
    MARKDOWNLINT,
)


def wrapper_inventory() -> dict[str, dict[str, Any]]:
    """Return discovered executables and versions for all wrapped third-party lint tools."""
    info: dict[str, dict[str, Any]] = {}
    for wrapper in ALL_CLI_WRAPPERS:
        exe = wrapper.executable()
        info[wrapper.wrapper_name] = {
            "upstream": wrapper.binary_name,
            "available": exe is not None,
            "executable": exe,
        }
    info[TREE_SITTER.wrapper_name] = {
        "upstream": "tree_sitter_language_pack",
        "available": TREE_SITTER.available(),
    }
    return info


__all__ = [
    "ALL_CLI_WRAPPERS",
    "AST_GREP",
    "CANONICAL_TOOL_DIRS",
    "GITHUB",
    "TavallGitHubWrapper",
    "JDEPS",
    "MARKDOWNLINT",
    "OXLINT",
    "RUFF",
    "SHELLCHECK",
    "TREE_SITTER",
    "TavallAstGrepWrapper",
    "TavallJdepsWrapper",
    "TavallMarkdownlintWrapper",
    "TavallOxlintWrapper",
    "TavallRuffWrapper",
    "TavallShellCheckWrapper",
    "TavallToolWrapper",
    "TavallTreeSitterWrapper",
    "TavallYamllintWrapper",
    "ToolExecutionResult",
    "YAMLLINT",
    "resolve_tool_binary",
    "wrapper_inventory",
]
