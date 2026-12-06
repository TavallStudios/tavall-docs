"""Shared file enumeration and cached Tree-sitter AST helpers."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
from typing import Any

try:
    from tree_sitter_language_pack import get_parser as _ts_get_parser
except ImportError:  # pragma: no cover
    _ts_get_parser = None


_PARSERS: dict[str, Any] = {}


def get_ts_parser(language: str) -> Any | None:
    if _ts_get_parser is None:
        return None
    if language not in _PARSERS:
        _PARSERS[language] = _ts_get_parser(language)
    return _PARSERS[language]


def tracked_files(root: Path) -> list[Path]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root, stderr=subprocess.PIPE)
    return [Path(item.decode("utf-8")) for item in output.split(b"\0") if item]


@dataclass(frozen=True)
class ParsedFile:
    relative: Path
    posix: str
    raw: bytes
    text: str
    tree: Any | None


class RepoSnapshot:
    """Per-run cached view of tracked files and Tree-sitter parse trees."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._files: list[Path] | None = None
        self._parsed: dict[tuple[str, str], ParsedFile] = {}

    def files(self) -> list[Path]:
        if self._files is None:
            self._files = tracked_files(self.root)
        return self._files

    def java_files(self, *, main_only: bool = True, test_only: bool = False) -> list[Path]:
        out: list[Path] = []
        for p in self.files():
            if p.suffix != ".java":
                continue
            posix = p.as_posix()
            if test_only:
                if "src/test/" in posix:
                    out.append(p)
            elif main_only:
                if "src/main/java" in posix or ("src/test/" not in posix and "test/" not in posix):
                    out.append(p)
            else:
                out.append(p)
        return out

    def parse(self, relative: Path, language: str | None = None) -> ParsedFile | None:
        key = (relative.as_posix(), language or "")
        if key in self._parsed:
            return self._parsed[key]
        path = self.root / relative
        if not path.is_file():
            return None
        try:
            raw = path.read_bytes()
        except OSError:
            return None
        if b"\x00" in raw or len(raw) > 2_000_000:
            return None
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
        tree = None
        if language:
            parser = get_ts_parser(language)
            if parser is not None:
                tree = parser.parse(raw)
        pf = ParsedFile(relative=relative, posix=relative.as_posix(), raw=raw, text=text, tree=tree)
        self._parsed[key] = pf
        return pf


def walk_nodes(node: Any):
    """Iterative depth-first traversal of a Tree-sitter node."""
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        children = getattr(cur, "children", None)
        if children:
            stack.extend(reversed(children))


def node_text(node: Any, raw: bytes) -> str:
    return raw[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def node_line(node: Any) -> int:
    return int(node.start_point[0]) + 1
