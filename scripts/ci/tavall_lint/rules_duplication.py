"""Pack: dup.* duplication detection and cleanup (Docs #199, owner direction 2026-12-09).

Every finding names the canonical location to keep (first by path order, except
.properties where Spring last-wins keeps the last occurrence) and the duplicates
to remove. Engines are read-only; deterministic fixes live in the fix_* helpers
and run only through ``lint_shadow.apply_safe_fixes`` (``check --fix``).
"""
from __future__ import annotations

from bisect import bisect_right
from hashlib import sha256
import html
import json
from pathlib import Path
import re

from tavall_lint.ast_helpers import RepoSnapshot

_EXCLUDED_PARTS = frozenset({"node_modules", "build", "dist", ".git"})
_TEST_PARTS = frozenset({"test", "tests"})
_CLONE_SUFFIXES = frozenset({".java", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".py"})
_BINARY_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".woff", ".woff2", ".ttf", ".pdf", ".jar"})
_IGNORE_NAMES = frozenset({".gitignore", ".dockerignore", ".npmignore"})

_KEYWORDS = frozenset(
    "abstract assert async await boolean break byte case catch char class const continue default delete do double "
    "else enum except export extends final finally float for from function if implements import in instanceof int "
    "interface is lambda let long native new nonlocal not null of or package pass private protected public raise "
    "return short static super switch synchronized this throw throws transient try type var void volatile while "
    "with yield True False None undefined typeof global as and".split()
)


def _excluded(posix: str) -> bool:
    return any(part in _EXCLUDED_PARTS or part in {"upstream", "third_party"} for part in Path(posix).parts)


def _is_test_path(posix: str, name: str) -> bool:
    if any(part in _TEST_PARTS for part in Path(posix).parts):
        return True
    return (
        name.startswith("test_")
        or name.endswith(("_test.py", "_test.js", "_test.ts", "_test.java"))
        or ".test." in name
        or name == "conftest.py"
    )


def _result(findings: list[str]) -> tuple[str, list[str]]:
    return ("FINDINGS", findings) if findings else ("PASS", [])


def _na(message: str) -> tuple[str, list[str]]:
    return "NOT_APPLICABLE", [message]


def _line_starts(text: str) -> list[int]:
    starts = [0]
    starts.extend(m.end() for m in re.finditer("\n", text))
    return starts


def _line_of(starts: list[int], offset: int) -> int:
    return bisect_right(starts, offset)


_TOKEN_PATTERNS = {
    "py": re.compile(
        r"(?P<ws>\s+)"
        r"|(?P<comment>\#[^\n]*)"
        r"|(?P<string>\"\"\"(?:.|\n)*?\"\"\"|'''(?:.|\n)*?''')|(?P<string2>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')"
        r"|(?P<ident>[A-Za-z_$][\w$]*)"
        r"|(?P<number>\d[\w.]*)"
        r"|(?P<punct>\S)",
        re.DOTALL,
    ),
    "cstyle": re.compile(
        r"(?P<ws>\s+)"
        r"|(?P<comment>//[^\n]*|/\*.*?\*/)"
        r"|(?P<string>\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)"
        r"|(?P<ident>[A-Za-z_$][\w$]*)"
        r"|(?P<number>\d[\w.]*)"
        r"|(?P<punct>\S)",
        re.DOTALL,
    ),
}


def _normalize_tokens(text: str, lang: str) -> list[tuple[str, int]]:
    """Strip comments/whitespace; identifiers and literals become placeholders."""
    pattern = _TOKEN_PATTERNS["py" if lang == "py" else "cstyle"]
    starts = _line_starts(text)
    tokens: list[tuple[str, int]] = []
    for m in pattern.finditer(text):
        kind = m.lastgroup
        if kind in {"ws", "comment"}:
            continue
        raw = m.group()
        if kind in {"string", "string2"}:
            norm = "STR"
        elif kind == "number":
            norm = "NUM"
        elif kind == "ident":
            norm = raw if raw in _KEYWORDS else "ID"
        else:
            norm = raw
        tokens.append((norm, _line_of(starts, m.start())))
    return tokens


def _lang_for(path: Path) -> str:
    return "py" if path.suffix == ".py" else "cstyle"


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


# ── dup.code-clone-blocks ──

_CLONE_WINDOW = 40
_CLONE_MIN_TOKENS = 80
_CLONE_MIN_LINES = 12
_CLONE_MIN_TOKENS_LINED = 30
_IMPORT_LINE_RE = re.compile(r"^\s*(?:import\b|from\s+\S+\s+import\b|#include\b)")


def check_dup_code_clone_blocks(snap: RepoSnapshot) -> tuple[str, list[str]]:
    sources = [
        p for p in snap.files()
        if p.suffix in _CLONE_SUFFIXES
        and not _excluded(p.as_posix())
        and not _is_test_path(p.as_posix(), p.name)
    ]
    if not sources:
        return _na("No production Java/JS/TS/Python sources in repository")
    files: list[tuple[str, list[str], list[int], list[str]]] = []  # posix, tokens, lines, raw lines
    for p in sources:
        pf = snap.parse(p)
        if not pf:
            continue
        toks = _normalize_tokens(pf.text, _lang_for(p))
        files.append((pf.posix, [t for t, _ in toks], [ln for _, ln in toks], pf.text.splitlines()))
    if not files:
        return _na("No readable production Java/JS/TS/Python sources in repository")
    windows: dict[str, list[tuple[int, int]]] = {}
    for fidx, (_posix, tokens, _lines, _raw) in enumerate(files):
        if len(tokens) < _CLONE_MIN_TOKENS_LINED:
            continue
        for start in range(0, len(tokens) - _CLONE_WINDOW + 1):
            key = sha256("\x01".join(tokens[start:start + _CLONE_WINDOW]).encode()).hexdigest()
            windows.setdefault(key, []).append((fidx, start))
    blocks: dict[tuple, tuple[tuple[int, int, int], tuple[int, int, int]]] = {}
    for occs in windows.values():
        if len(occs) < 2:
            continue
        for i in range(min(len(occs), 12)):
            for j in range(i + 1, min(len(occs), 12)):
                (f1, s1), (f2, s2) = occs[i], occs[j]
                if f1 == f2 and abs(s1 - s2) < _CLONE_WINDOW:
                    continue
                t1, t2 = files[f1][1], files[f2][1]
                a, b = s1, s2
                while a > 0 and b > 0 and t1[a - 1] == t2[b - 1]:
                    a -= 1
                    b -= 1
                e1, e2 = s1 + _CLONE_WINDOW, s2 + _CLONE_WINDOW
                while e1 < len(t1) and e2 < len(t2) and t1[e1] == t2[e2]:
                    e1 += 1
                    e2 += 1
                length = e1 - a
                span = files[f1][3][files[f1][2][a] - 1:files[f1][2][e1 - 1]] if length else []
                if span and all(not ln.strip() or _IMPORT_LINE_RE.match(ln) for ln in span):
                    continue
                if length >= _CLONE_MIN_TOKENS or (
                    length >= _CLONE_MIN_TOKENS_LINED
                    and files[f1][2][e1 - 1] - files[f1][2][a] + 1 >= _CLONE_MIN_LINES
                ):
                    occ_a = (f1, a, e1)
                    occ_b = (f2, b, e2)
                    key = tuple(sorted([(f1, a), (f2, b)])) + (length,)
                    existing = blocks.get(key)
                    if existing is None or length > existing[0][2] - existing[0][1]:
                        blocks[key] = (occ_a, occ_b)
    candidates: dict[tuple[str, int], tuple[int, str]] = {}
    for (f1, a, e1), (f2, b, e2) in blocks.values():
        occs = [(f1, a, e1), (f2, b, e2)]
        keeper = min(occs, key=lambda o: (files[o[0]][0], files[o[0]][2][o[1]]))
        k_posix, k_line = files[keeper[0]][0], files[keeper[0]][2][keeper[1]]
        k_span = files[keeper[0]][2][keeper[2] - 1] - k_line + 1
        for fidx, start, end in occs:
            if (fidx, start) == (keeper[0], keeper[1]):
                continue
            posix, line = files[fidx][0], files[fidx][2][start]
            end_line = files[fidx][2][end - 1]
            message = (
                f"{posix}:{line}: duplicated {end - start}-token block ({end_line - line + 1} lines) is "
                f"also at {k_posix}:{k_line} ({k_span} lines); keep the canonical block at "
                f"{k_posix}:{k_line} and extract one shared implementation, deleting this copy"
            )
            existing = candidates.get((posix, line))
            if existing is None or end_line - line > existing[0] - line:
                candidates[(posix, line)] = (end_line, message)
    # Suppress chained overlaps: pairwise maximal matches in patterned code
    # otherwise report the same lines once per overlapping pair.
    findings: list[str] = []
    kept_spans: dict[str, list[tuple[int, int]]] = {}
    for (posix, line), (end_line, message) in sorted(candidates.items()):
        spans = kept_spans.setdefault(posix, [])
        if any(line <= kept_end and end_line >= kept_start for kept_start, kept_end in spans):
            continue
        spans.append((line, end_line))
        findings.append(message)
        if len(findings) >= 100:
            break
    return _result(findings)


# ── dup.java-type-name-across-modules ──

_GRADLE_INCLUDE_RE = re.compile(r"""include\s*\(([^)]*)\)""")
_QUOTED_RE = re.compile(r"""["']([^"']+)["']""")
_TOP_LEVEL_TYPE_RE = re.compile(
    r"^(?:public\s+)?(?:(?:final|abstract|sealed|non-sealed)\s+)*"
    r"(?:class|interface|enum|record)\s+([A-Za-z_$][\w$]*)"
)


def _gradle_modules(snap: RepoSnapshot) -> list[str]:
    modules: set[str] = set()
    for p in snap.files():
        if p.name not in {"settings.gradle", "settings.gradle.kts"}:
            continue
        pf = snap.parse(p)
        if not pf:
            continue
        for m in _GRADLE_INCLUDE_RE.finditer(pf.text):
            for q in _QUOTED_RE.finditer(m.group(1)):
                modules.add(q.group(1).replace(":", "/").strip("/"))
    return sorted(modules, key=len, reverse=True)


def check_dup_java_type_name_across_modules(snap: RepoSnapshot) -> tuple[str, list[str]]:
    modules = _gradle_modules(snap)
    if not modules:
        return _na("No Gradle modules declared in settings.gradle(.kts)")
    decls: dict[str, list[tuple[str, int, str]]] = {}
    for p in snap.java_files(main_only=True):
        if p.name in {"package-info.java", "module-info.java"} or _excluded(p.as_posix()):
            continue
        posix = p.as_posix()
        module = next((m for m in modules if posix == m or posix.startswith(m + "/")), None)
        if module is None:
            continue
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            m = _TOP_LEVEL_TYPE_RE.match(line)
            if m:
                decls.setdefault(m.group(1), []).append((posix, lineno, module))
    findings: list[str] = []
    for name in sorted(decls):
        locs = sorted(decls[name])
        if len({mod for _, _, mod in locs}) < 2:
            continue
        k_posix, k_line, k_mod = locs[0]
        for posix, line, mod in locs[1:]:
            findings.append(
                f"{posix}:{line}: top-level type '{name}' is also declared in module '{k_mod}' at "
                f"{k_posix}:{k_line}; keep the canonical declaration at {k_posix}:{k_line} and "
                f"depend on it from module '{mod}' instead of redeclaring '{name}'"
            )
    findings.sort()
    return _result(findings)


# ── dup.http-route-mapping ──

_MAPPING_ANN_RE = re.compile(r"@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\b")
_ANN_METHODS = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "DeleteMapping": "DELETE", "PatchMapping": "PATCH"}


def _annotation_path(ann_text: str) -> str:
    m = re.search(r'(?:value|path)\s*=\s*(?:\{\s*)?"([^"]*)"', ann_text)
    if m:
        return m.group(1)
    m = re.search(r'"([^"]*)"', ann_text)
    return m.group(1) if m else ""


def _annotation_method(kind: str, ann_text: str) -> str:
    if kind in _ANN_METHODS:
        return _ANN_METHODS[kind]
    m = re.search(r"method\s*=\s*(?:\{\s*)?(?:RequestMethod\.)?([A-Za-z]+)", ann_text)
    return m.group(1).upper() if m else "ANY"


def _join_route(class_path: str, method_path: str) -> str:
    joined = re.sub(r"/+", "/", f"{class_path}/{method_path}")
    if not joined.startswith("/"):
        joined = "/" + joined
    return joined.rstrip("/") or "/"


def check_dup_http_route_mapping(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [p for p in snap.java_files(main_only=True) if not _excluded(p.as_posix())]
    if not java_files:
        return _na("No production Java files in repository")
    routes: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for p in java_files:
        pf = snap.parse(p)
        if not pf:
            continue
        lines = pf.text.splitlines()
        class_path = ""
        idx = 0
        while idx < len(lines):
            m = _MAPPING_ANN_RE.search(lines[idx])
            if not m:
                idx += 1
                continue
            ann_line = idx + 1
            buf = lines[idx]
            idx += 1
            while buf.count("(") > buf.count(")") and idx < len(lines):
                buf += "\n" + lines[idx]
                idx += 1
            look = idx
            while look < len(lines) and (not lines[look].strip() or lines[look].lstrip().startswith("@")):
                look += 1
            following = lines[look] if look < len(lines) else ""
            if re.match(r"\s*(public\s+)?(final\s+|abstract\s+|sealed\s+)?(class|interface|enum|record)\b", following):
                class_path = _annotation_path(buf)
                continue
            if "(" in following:
                method = _annotation_method(m.group(1), buf)
                routes.setdefault((method, _join_route(class_path, _annotation_path(buf))), []).append((pf.posix, ann_line))
    findings: list[str] = []
    for (method, path), locs in sorted(routes.items()):
        if len(locs) < 2:
            continue
        locs.sort()
        k_posix, k_line = locs[0]
        for posix, line in locs[1:]:
            findings.append(
                f"{posix}:{line}: HTTP {method} {path} is already mapped at {k_posix}:{k_line}; "
                f"keep the canonical mapping at {k_posix}:{k_line} and remove this duplicate"
            )
    findings.sort()
    return _result(findings)


# ── dup.config-keys ──


def _properties_entries(lines: list[str]) -> list[tuple[str, int, int]]:
    """Return (key, start_idx, end_idx) logical-line entries, 0-based physical indexes."""
    entries: list[tuple[str, int, int]] = []
    idx = 0
    while idx < len(lines):
        start = idx
        logical = lines[idx]
        while idx + 1 < len(lines):
            trailing = len(logical) - len(logical.rstrip("\\"))
            if trailing % 2 == 1:
                idx += 1
                logical += lines[idx].lstrip()
            else:
                break
        end = idx
        idx += 1
        stripped = logical.lstrip()
        if not stripped or stripped[0] in "#!":
            continue
        key_chars: list[str] = []
        pos = 0
        while pos < len(stripped):
            ch = stripped[pos]
            if ch == "\\" and pos + 1 < len(stripped):
                key_chars.append(stripped[pos + 1])
                pos += 2
                continue
            if ch in "=:" or ch.isspace():
                break
            key_chars.append(ch)
            pos += 1
        key = "".join(key_chars).strip()
        if key:
            entries.append((key, start, end))
    return entries


def _json_duplicate_keys(text: str) -> list[tuple[str, int, int]]:
    """Return (key, dup_line, first_line) per duplicate key in any JSON object."""
    token_re = re.compile(r'"(?:\\.|[^"\\])*"|[{}[\],:]|[^\s{}[\],:"]+')
    starts = _line_starts(text)
    toks: list[tuple[str, str, int]] = []
    for m in token_re.finditer(text):
        raw = m.group()
        if raw.startswith('"'):
            try:
                value = json.loads(raw)
            except ValueError:
                value = raw[1:-1]
            toks.append(("string", value, _line_of(starts, m.start())))
        elif raw in "{}[],:":
            toks.append((raw, raw, _line_of(starts, m.start())))
        else:
            toks.append(("literal", raw, _line_of(starts, m.start())))
    dups: list[tuple[str, int, int]] = []
    pos = 0

    def parse_value(depth: int) -> None:
        nonlocal pos
        if pos >= len(toks) or depth > 200:
            return
        kind = toks[pos][0]
        if kind == "{":
            pos += 1
            seen: dict[str, int] = {}
            while pos < len(toks) and toks[pos][0] != "}":
                if toks[pos][0] != "string":
                    pos += 1
                    continue
                key, kline = toks[pos][1], toks[pos][2]
                pos += 1
                if pos < len(toks) and toks[pos][0] == ":":
                    pos += 1
                if key in seen:
                    dups.append((key, kline, seen[key]))
                else:
                    seen[key] = kline
                parse_value(depth + 1)
                if pos < len(toks) and toks[pos][0] == ",":
                    pos += 1
            if pos < len(toks):
                pos += 1
        elif kind == "[":
            pos += 1
            while pos < len(toks) and toks[pos][0] != "]":
                parse_value(depth + 1)
                if pos < len(toks) and toks[pos][0] == ",":
                    pos += 1
            if pos < len(toks):
                pos += 1
        else:
            pos += 1

    parse_value(0)
    return dups


_TOML_HEADER_RE = re.compile(r"^\s*(\[{1,2})\s*([^\]]+?)\s*(\]{1,2})\s*(?:#.*)?$")
_TOML_KEY_RE = re.compile(r"^\s*(\"(?:[^\"\\]|\\.)*\"|'[^']*'|[A-Za-z0-9_-]+(?:\s*\.\s*[A-Za-z0-9_-]+)*)\s*=")


def _toml_duplicate_keys(text: str) -> list[tuple[str, str, int, int]]:
    """Return (table, key, dup_line, first_line)."""
    dups: list[tuple[str, str, int, int]] = []
    table = ""
    instance = 0
    array_counts: dict[str, int] = {}
    seen: dict[tuple[str, int, str], int] = {}
    in_triple: str | None = None
    for lineno, line in enumerate(text.splitlines(), 1):
        if in_triple:
            if in_triple in line:
                in_triple = None
            continue
        if line.count('"""') % 2 == 1:
            in_triple = '"""'
            continue
        if line.count("'''") % 2 == 1:
            in_triple = "'''"
            continue
        hm = _TOML_HEADER_RE.match(line)
        if hm:
            table = _collapse_ws(hm.group(2)).replace(" ", "")
            if hm.group(1) == "[[":
                array_counts[table] = array_counts.get(table, 0) + 1
                instance = array_counts[table]
            else:
                instance = 0
            continue
        km = _TOML_KEY_RE.match(line)
        if km:
            key = re.sub(r"\s*\.\s*", ".", km.group(1).strip().strip("\"'"))
            ident = (table, instance, key)
            if ident in seen:
                dups.append((table, key, lineno, seen[ident]))
            else:
                seen[ident] = lineno
    return dups


def check_dup_config_keys(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix in {".properties", ".json", ".toml"} and not _excluded(p.as_posix())
    ]
    if not targets:
        return _na("No .properties, JSON, or TOML config files in repository")
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        if p.suffix == ".properties":
            by_key: dict[str, list[int]] = {}
            for key, start, _end in _properties_entries(pf.text.splitlines()):
                by_key.setdefault(key, []).append(start + 1)
            for key, occ in sorted(by_key.items()):
                if len(occ) > 1:
                    for line in occ[:-1]:
                        findings.append(
                            f"{pf.posix}:{line}: duplicate properties key '{key}'; Spring keeps the "
                            f"last value at line {occ[-1]}; remove this earlier line"
                        )
        elif p.suffix == ".json":
            for key, dup_line, first_line in _json_duplicate_keys(pf.text):
                findings.append(
                    f"{pf.posix}:{dup_line}: duplicate JSON key '{key}' in the same object; keep the "
                    f"first occurrence at line {first_line} and remove this duplicate key"
                )
        else:
            for table, key, dup_line, first_line in _toml_duplicate_keys(pf.text):
                where = f"table '{table}'" if table else "the root table"
                findings.append(
                    f"{pf.posix}:{dup_line}: duplicate TOML key '{key}' in {where}; keep the first "
                    f"occurrence at line {first_line} and remove this duplicate"
                )
    findings.sort()
    return _result(findings)


# ── dup.gradle-dependency-and-include ──


def _strip_code(line: str) -> str:
    out = re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', '""', line)
    return out.split("//", 1)[0]


def _strip_line_comment(line: str) -> str:
    idx = 0
    while idx < len(line):
        ch = line[idx]
        if ch in "\"'":
            idx += 1
            while idx < len(line) and line[idx] != ch:
                idx += 2 if line[idx] == "\\" else 1
            idx += 1
            continue
        if line.startswith("//", idx):
            return line[:idx]
        idx += 1
    return line


def _gradle_dependency_lines(lines: list[str]) -> list[tuple[int, str]]:
    """(0-based line index, normalized text) for self-contained lines in dependencies blocks."""
    found: list[tuple[int, str]] = []
    in_block = False
    pending_open = False
    depth = 0
    for idx, line in enumerate(lines):
        code = _strip_code(line)
        if not in_block:
            if re.search(r"\bdependencies\b", code):
                if "{" in code:
                    in_block = True
                    depth = code.count("{") - code.count("}")
                    if depth <= 0:
                        in_block = False
                        depth = 0
                else:
                    pending_open = True
            elif pending_open and "{" in code:
                in_block = True
                pending_open = False
                depth = code.count("{") - code.count("}")
                if depth <= 0:
                    in_block = False
                    depth = 0
            continue
        stripped = line.strip()
        if (
            depth >= 1 and stripped and not stripped.startswith("//")
            and not stripped.startswith("}")
            and code.count("(") == code.count(")")
            and not code.rstrip().endswith("{")
        ):
            found.append((idx, _collapse_ws(_strip_line_comment(line))))
        depth += code.count("{") - code.count("}")
        if depth <= 0:
            in_block = False
            depth = 0
    return found


def _include_args(line: str) -> list[tuple[str, str]]:
    """(module value, raw quoted token) per settings include(...) call on the line."""
    out: list[tuple[str, str]] = []
    for m in _GRADLE_INCLUDE_RE.finditer(line):
        for q in _QUOTED_RE.finditer(m.group(1)):
            out.append((q.group(1), q.group(0)))
    return out


def check_dup_gradle_dependency_and_include(snap: RepoSnapshot) -> tuple[str, list[str]]:
    builds = [p for p in snap.files() if p.name in {"build.gradle", "build.gradle.kts"} and not _excluded(p.as_posix())]
    settings = [p for p in snap.files() if p.name in {"settings.gradle", "settings.gradle.kts"} and not _excluded(p.as_posix())]
    if not builds and not settings:
        return _na("No Gradle build or settings files in repository")
    findings: list[str] = []
    for p in builds:
        pf = snap.parse(p)
        if not pf:
            continue
        seen: dict[str, int] = {}
        for idx, normalized in _gradle_dependency_lines(pf.text.splitlines()):
            if not normalized:
                continue
            if normalized in seen:
                findings.append(
                    f"{pf.posix}:{idx + 1}: duplicate Gradle dependency declaration '{normalized}'; "
                    f"keep the canonical declaration at line {seen[normalized]} and remove this duplicate"
                )
            else:
                seen[normalized] = idx + 1
    for p in settings:
        pf = snap.parse(p)
        if not pf:
            continue
        seen_inc: dict[str, int] = {}
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            for value, _raw in _include_args(line):
                if value in seen_inc:
                    findings.append(
                        f"{pf.posix}:{lineno}: duplicate Gradle include '{value}'; keep the canonical "
                        f"include at line {seen_inc[value]} and remove this duplicate"
                    )
                else:
                    seen_inc[value] = lineno
    findings.sort()
    return _result(findings)


# ── dup.ci-source-pins ──

_CI_KEY_RE = re.compile(r"^([ ]*)([\w-]+):(?:\s*(?:#.*)?)$")
_CI_REPO_RE = re.compile(r"^\s*repository:\s*\"?([^\"\s#]+)\"?")
_CI_ITEM_RE = re.compile(r"^([ ]*)-\s+(\S.*)$")
_CI_ITEM_REPO_RE = re.compile(r"^(?:repository|repo):\s*\"?([^\"\s#]+)\"?")


def _ci_pin_entries(lines: list[str]) -> list[tuple[str, int, str]]:
    """(repository, 0-based line index, raw line) for source-pin entries."""
    entries: list[tuple[str, int, str]] = []
    stack: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        context = [key for _, key in stack]
        in_pins = any("source" in k or "pin" in k for k in context)
        rm = _CI_REPO_RE.match(line)
        if rm and "source" in context:
            entries.append((rm.group(1), idx, line))
            continue
        im = _CI_ITEM_RE.match(line)
        if im and in_pins:
            rest = im.group(2).strip()
            repo_m = _CI_ITEM_REPO_RE.match(rest)
            if repo_m:
                entries.append((repo_m.group(1), idx, line))
            elif not re.match(r"^[\w-]+:\s", rest):
                entries.append((rest.strip("\"'").split()[0], idx, line))
            continue
        km = _CI_KEY_RE.match(line)
        if km:
            stack.append((indent, km.group(2)))
    return entries


def check_dup_ci_source_pins(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [p for p in snap.files() if p.as_posix() == ".tavallci/ci.yaml"]
    if not targets:
        return _na("No .tavallci/ci.yaml source pins in repository")
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        seen: dict[str, int] = {}
        for repo, idx, _raw in _ci_pin_entries(pf.text.splitlines()):
            if repo in seen:
                findings.append(
                    f"{pf.posix}:{idx + 1}: source pin '{repo}' is already listed at line {seen[repo]}; "
                    f"keep the canonical pin at line {seen[repo]} and remove this duplicate"
                )
            else:
                seen[repo] = idx + 1
    return _result(findings)


# ── dup.java-imports ──

_JAVA_IMPORT_RE = re.compile(r"^\s*import\s+(?:static\s+)?[\w.]+\*?\s*;")


def _java_import_lines(lines: list[str]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        m = _JAVA_IMPORT_RE.match(line)
        if m:
            out.append((idx, _collapse_ws(m.group(0))))
    return out


def check_dup_java_imports(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [p for p in snap.java_files(main_only=True) if not _excluded(p.as_posix())]
    if not java_files:
        return _na("No production Java files in repository")
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p)
        if not pf:
            continue
        seen: dict[str, int] = {}
        for idx, normalized in _java_import_lines(pf.text.splitlines()):
            if normalized in seen:
                findings.append(
                    f"{pf.posix}:{idx + 1}: duplicate Java import '{normalized}'; keep the canonical "
                    f"import at line {seen[normalized]} and remove this repeat"
                )
            else:
                seen[normalized] = idx + 1
    findings.sort()
    return _result(findings)


# ── dup.doc-headings-and-paragraphs ──

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_HTML_HEADING_RE = re.compile(r"<h([1-6])\b[^>]*>(.*?)</h\1>", re.IGNORECASE | re.DOTALL)
_HTML_PARAGRAPH_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def _md_paragraphs(lines: list[str]) -> list[tuple[int, str]]:
    """(1-based start line, normalized paragraph) for blank-line-separated blocks."""
    out: list[tuple[int, str]] = []
    block: list[str] = []
    block_start = 0
    in_fence = False

    def flush() -> None:
        if not block:
            return
        body = [ln for ln in block if ln.strip()]
        if not body:
            return
        non_table = sum(1 for ln in body if not ln.lstrip().startswith("|"))
        normalized = _collapse_ws(" ".join(ln.strip().lstrip("> ").strip() for ln in body))
        if (
            len(normalized) >= 200
            and non_table * 2 > len(body)
            and not body[0].lstrip().startswith(("#", "```", "---"))
        ):
            out.append((block_start, normalized))

    for lineno, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not line.strip():
            flush()
            block = []
            continue
        if not block:
            block_start = lineno
        block.append(line)
    flush()
    return out


def check_dup_doc_headings_and_paragraphs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    docs = [
        p for p in snap.files()
        if p.as_posix().startswith("docs/") and p.suffix in {".md", ".html", ".htm"} and not _excluded(p.as_posix())
    ]
    if not docs:
        return _na("No Markdown or HTML documents under docs/")
    findings: list[str] = []
    paragraphs: dict[str, list[tuple[str, int]]] = {}
    for p in docs:
        pf = snap.parse(p)
        if not pf:
            continue
        lines = pf.text.splitlines()
        seen_headings: dict[tuple[int, str], int] = {}
        if p.suffix == ".md":
            for lineno, line in enumerate(lines, 1):
                hm = _MD_HEADING_RE.match(line)
                if not hm:
                    continue
                ident = (len(hm.group(1)), _collapse_ws(hm.group(2).rstrip("#").strip()).casefold())
                if ident in seen_headings:
                    findings.append(
                        f"{pf.posix}:{lineno}: duplicate heading '{hm.group(2).strip()}' at the same level; "
                        f"keep the canonical heading at line {seen_headings[ident]} and remove this duplicate"
                    )
                else:
                    seen_headings[ident] = lineno
            for start, normalized in _md_paragraphs(lines):
                paragraphs.setdefault(normalized, []).append((pf.posix, start))
        else:
            starts = _line_starts(pf.text)
            for hm in _HTML_HEADING_RE.finditer(pf.text):
                title = _collapse_ws(html.unescape(_TAG_RE.sub(" ", hm.group(2)))).casefold()
                ident = (int(hm.group(1)), title)
                line = _line_of(starts, hm.start())
                if ident in seen_headings:
                    findings.append(
                        f"{pf.posix}:{line}: duplicate heading '{title}' at the same level; keep the "
                        f"canonical heading at line {seen_headings[ident]} and remove this duplicate"
                    )
                else:
                    seen_headings[ident] = line
            for pm in _HTML_PARAGRAPH_RE.finditer(pf.text):
                normalized = _collapse_ws(html.unescape(_TAG_RE.sub(" ", pm.group(1))))
                if len(normalized) >= 200:
                    paragraphs.setdefault(normalized, []).append((pf.posix, _line_of(starts, pm.start())))
    for normalized, locs in paragraphs.items():
        if len(locs) < 2:
            continue
        locs.sort()
        k_posix, k_line = locs[0]
        for posix, line in locs[1:]:
            findings.append(
                f"{posix}:{line}: paragraph of {len(normalized)} normalized characters is identical to "
                f"the paragraph at {k_posix}:{k_line}; keep the canonical copy at "
                f"{k_posix}:{k_line} and remove this duplicate"
            )
    findings.sort()
    return _result(findings)


# ── dup.plugin-skill-agent-ids ──

_FRONTMATTER_KEY_RE = re.compile(r"^([A-Za-z_-]+):\s*(.*)$")
_REGISTRY_ITEM_RE = re.compile(r"^\s*-\s+(id|name):\s*\"?([^\"\s#]+)\"?")
_REGISTRY_TOP_RE = re.compile(r"^(id|name):\s*\"?([^\"\s#]+)\"?")


def _frontmatter(lines: list[str]) -> dict[str, tuple[str, int]]:
    out: dict[str, tuple[str, int]] = {}
    if not lines or lines[0].strip() != "---":
        return out
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            break
        m = _FRONTMATTER_KEY_RE.match(lines[idx])
        if m and m.group(1) not in out:
            out[m.group(1)] = (m.group(2).strip().strip("\"'"), idx + 1)
    return out


def check_dup_plugin_skill_agent_ids(snap: RepoSnapshot) -> tuple[str, list[str]]:
    skills: dict[str, list[tuple[str, int]]] = {}
    agents: dict[str, list[tuple[str, int]]] = {}
    found_any = False
    for p in snap.files():
        if _excluded(p.as_posix()):
            continue
        if p.name == "SKILL.md":
            pf = snap.parse(p)
            if not pf:
                continue
            fm = _frontmatter(pf.text.splitlines())
            if "name" in fm:
                found_any = True
                value, line = fm["name"]
                skills.setdefault(value, []).append((pf.posix, line))
        elif p.name == "AGENT.md":
            pf = snap.parse(p)
            if not pf:
                continue
            fm = _frontmatter(pf.text.splitlines())
            for key in ("id", "name"):
                if key in fm:
                    found_any = True
                    value, line = fm[key]
                    agents.setdefault(value, []).append((pf.posix, line))
                    break
        elif p.name == "registry.yaml":
            pf = snap.parse(p)
            if not pf:
                continue
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                m = _REGISTRY_ITEM_RE.match(line) or _REGISTRY_TOP_RE.match(line)
                if m:
                    found_any = True
                    agents.setdefault(m.group(2), []).append((pf.posix, lineno))
    if not found_any:
        return _na("No plugin skill or agent identity files in repository")
    findings: list[str] = []
    for label, groups in (("skill name", skills), ("agent id", agents)):
        for value, locs in sorted(groups.items()):
            if len(locs) < 2:
                continue
            locs.sort()
            k_posix, k_line = locs[0]
            for posix, line in locs[1:]:
                findings.append(
                    f"{posix}:{line}: duplicate {label} '{value}'; keep the canonical declaration at "
                    f"{k_posix}:{k_line} and remove this duplicate"
                )
    findings.sort()
    return _result(findings)


# ── dup.workflow-manifest-ids ──

_WORKFLOW_ID_RE = re.compile(r'"id"\s*:\s*"([^"]*)"')


def check_dup_workflow_manifest_ids(snap: RepoSnapshot) -> tuple[str, list[str]]:
    manifests = [
        p for p in snap.files()
        if p.name in {"workflow.json", "tavall-workflow.json"} and not _excluded(p.as_posix())
    ]
    if not manifests:
        return _na("No workflow.json or tavall-workflow.json manifests in repository")
    ids: dict[str, list[tuple[str, int]]] = {}
    for p in manifests:
        pf = snap.parse(p)
        if not pf:
            continue
        starts = _line_starts(pf.text)
        for m in _WORKFLOW_ID_RE.finditer(pf.text):
            ids.setdefault(m.group(1), []).append((pf.posix, _line_of(starts, m.start())))
    findings: list[str] = []
    for value, locs in sorted(ids.items()):
        if len(locs) < 2:
            continue
        locs.sort()
        k_posix, k_line = locs[0]
        for posix, line in locs[1:]:
            findings.append(
                f"{posix}:{line}: duplicate workflow id '{value}'; keep the canonical declaration at "
                f"{k_posix}:{k_line} and remove this duplicate"
            )
    findings.sort()
    return _result(findings)


# ── dup.test-bodies ──

_TEST_ANN_RE = re.compile(r"@(?:Test|ParameterizedTest)\b")
_METHOD_NAME_TAIL_RE = re.compile(r"([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*(?:throws[^{]*)?$", re.DOTALL)


def _brace_matched(text: str, open_idx: int) -> int:
    depth = 0
    idx = open_idx
    while idx < len(text):
        ch = text[idx]
        if text.startswith("//", idx):
            nl = text.find("\n", idx)
            idx = len(text) if nl < 0 else nl
            continue
        if text.startswith("/*", idx):
            end = text.find("*/", idx + 2)
            idx = len(text) if end < 0 else end + 2
            continue
        if ch in "\"'":
            idx += 1
            while idx < len(text) and text[idx] != ch:
                idx += 2 if text[idx] == "\\" else 1
            idx += 1
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return idx
        idx += 1
    return -1


def _test_methods(text: str) -> list[tuple[str, int, str]]:
    """(method name, 1-based name line, body text) for @Test methods."""
    out: list[tuple[str, int, str]] = []
    starts = _line_starts(text)
    for m in _TEST_ANN_RE.finditer(text):
        brace = text.find("{", m.end())
        if brace < 0:
            continue
        segment = text[m.end():brace]
        nm = _METHOD_NAME_TAIL_RE.search(segment.rstrip())
        if not nm:
            continue
        name = nm.group(1)
        name_abs = m.end() + nm.start(1)
        end = _brace_matched(text, brace)
        if end < 0:
            continue
        out.append((name, _line_of(starts, name_abs), text[brace + 1:end]))
    return out


def check_dup_test_bodies(snap: RepoSnapshot) -> tuple[str, list[str]]:
    test_only = snap.java_files(main_only=False, test_only=True)
    test_files = [p for p in test_only if not _excluded(p.as_posix())]
    test_files += [
        p for p in snap.files()
        if p.suffix == ".java" and p.stem.endswith("Test")
        and p not in test_only and not _excluded(p.as_posix())
    ]
    if not test_files:
        return _na("No JUnit test Java files in repository")
    findings: list[str] = []
    bodies: dict[str, list[tuple[str, int, str]]] = {}
    for p in test_files:
        pf = snap.parse(p)
        if not pf:
            continue
        methods = _test_methods(pf.text)
        by_name: dict[str, list[int]] = {}
        for name, line, body in methods:
            by_name.setdefault(name, []).append(line)
            norm = " ".join(t for t, _ in _normalize_tokens(body, "cstyle"))
            if len(norm.split()) >= 8 and len(norm) >= 40:
                bodies.setdefault(norm, []).append((pf.posix, line, name))
        for name, occ in by_name.items():
            if len(occ) > 1:
                for line in occ[1:]:
                    findings.append(
                        f"{pf.posix}:{line}: duplicate @Test method name '{name}' in this class; keep "
                        f"the canonical test at line {occ[0]} and delete this redundant test"
                    )
    for _norm, locs in bodies.items():
        if len(locs) < 2:
            continue
        locs.sort()
        k_posix, k_line, k_name = locs[0]
        for posix, line, name in locs[1:]:
            findings.append(
                f"{posix}:{line}: @Test method '{name}' has a body identical to '{k_name}' at "
                f"{k_posix}:{k_line}; keep the canonical test at {k_posix}:{k_line} and delete this "
                f"redundant test"
            )
    findings.sort()
    return _result(findings)


# ── dup.lint-inventory ──

_LINT_PACK_PATH = "docs/quality/tavall-lint-rules.json"


def check_dup_lint_inventory(snap: RepoSnapshot) -> tuple[str, list[str]]:
    rel = Path(_LINT_PACK_PATH)
    if rel not in snap.files():
        return _na("No docs/quality/tavall-lint-rules.json rule pack in repository")
    pf = snap.parse(rel)
    if not pf:
        return _na("No readable rule pack in repository")
    try:
        pack = json.loads(pf.text)
    except ValueError:
        return "FINDINGS", [f"{pf.posix}:1: rule pack JSON could not be parsed; fix the pack before checking duplicates"]
    rules = pack.get("rules") if isinstance(pack, dict) else None
    if not isinstance(rules, list):
        return "FINDINGS", [f"{pf.posix}:1: rule pack has no rules list; restore the canonical pack shape"]
    findings: list[str] = []
    seen_ids: dict[str, int] = {}
    seen_titles: dict[str, tuple[str, int]] = {}
    seen_engines: dict[tuple[str, str], tuple[str, int]] = {}
    for idx, rule in enumerate(rules):
        if not isinstance(rule, dict):
            continue
        rid = str(rule.get("id", ""))
        if rid in seen_ids:
            findings.append(
                f"{pf.posix}:1: duplicate rule id '{rid}' (first declaration at index {seen_ids[rid]}); "
                f"keep the first declaration and remove this later one at index {idx}"
            )
        else:
            seen_ids[rid] = idx
        title_key = str(rule.get("title", "")).strip().casefold()
        if title_key:
            if title_key in seen_titles:
                findings.append(
                    f"{pf.posix}:1: identical rule titles for '{seen_titles[title_key][0]}' (index "
                    f"{seen_titles[title_key][1]}) and '{rid}' (index {idx}); keep one title and "
                    f"retitle or remove the duplicate"
                )
            else:
                seen_titles[title_key] = (rid, idx)
        engine_key = (str(rule.get("engine", "")), str(rule.get("scope", "")))
        if engine_key[0]:
            if engine_key in seen_engines:
                findings.append(
                    f"{pf.posix}:1: rules '{seen_engines[engine_key][0]}' (index "
                    f"{seen_engines[engine_key][1]}) and '{rid}' (index {idx}) share engine "
                    f"'{engine_key[0]}' and scope '{engine_key[1]}'; merge them or give each rule "
                    f"its own engine function"
                )
            else:
                seen_engines[engine_key] = (rid, idx)
    return _result(findings)


# ── dup.binary-assets ──

_BINARY_MAX_BYTES = 64 * 1024 * 1024


def check_dup_binary_assets(snap: RepoSnapshot) -> tuple[str, list[str]]:
    candidates = [
        p for p in snap.files()
        if p.suffix.casefold() in _BINARY_SUFFIXES and not _excluded(p.as_posix())
    ]
    if not candidates:
        return _na("No binary asset files in repository")
    groups: dict[str, list[tuple[str, int]]] = {}
    kept_any = False
    for p in candidates:
        full = snap.root / p
        try:
            size = full.stat().st_size
            if size < 4096 or size > _BINARY_MAX_BYTES:
                continue
            digest = sha256(full.read_bytes()).hexdigest()
        except OSError:
            continue
        kept_any = True
        groups.setdefault(digest, []).append((p.as_posix(), size))
    if not kept_any:
        return _na("No binary asset files of at least 4 KiB in repository")
    findings: list[str] = []
    for digest, locs in sorted(groups.items()):
        if len(locs) < 2:
            continue
        locs.sort()
        k_posix, k_size = locs[0]
        for posix, _size in locs[1:]:
            findings.append(
                f"{posix}:1: byte-identical binary asset (sha256 {digest[:12]}..., {k_size} bytes) "
                f"also at {k_posix}; keep the canonical asset at {k_posix} and remove this copy"
            )
    findings.sort()
    return _result(findings)


# ── dup.ignore-file-lines ──


def _ignore_duplicate_lines(lines: list[str]) -> list[int]:
    seen: set[str] = set()
    dups: list[int] = []
    for idx, line in enumerate(lines):
        content = line.strip()
        if not content or content.startswith("#"):
            continue
        if content in seen:
            dups.append(idx)
        else:
            seen.add(content)
    return dups


def check_dup_ignore_file_lines(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [p for p in snap.files() if p.name in _IGNORE_NAMES and not _excluded(p.as_posix())]
    if not targets:
        return _na("No .gitignore, .dockerignore, or .npmignore files in repository")
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        lines = pf.text.splitlines()
        seen: dict[str, int] = {}
        for idx, line in enumerate(lines):
            content = line.strip()
            if not content or content.startswith("#"):
                continue
            if content in seen:
                findings.append(
                    f"{pf.posix}:{idx + 1}: duplicate ignore line '{content}'; keep the canonical "
                    f"line at line {seen[content]} and remove this repeat"
                )
            else:
                seen[content] = idx + 1
    findings.sort()
    return _result(findings)


# ── Deterministic autofixes (check --fix only) ──


def _rewrite_lines(path: Path, original: str, new_lines: list[str]) -> bool:
    rendered = "\n".join(new_lines)
    if original.endswith("\n") and rendered:
        rendered += "\n"
    if rendered == original:
        return False
    path.write_text(rendered, encoding="utf-8")
    return True


def _fix_properties(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    by_key: dict[str, list[tuple[int, int]]] = {}
    for key, start, end in _properties_entries(lines):
        by_key.setdefault(key, []).append((start, end))
    drop: set[int] = set()
    for occ in by_key.values():
        for start, end in occ[:-1]:  # Spring last-wins: keep the last occurrence
            drop.update(range(start, end + 1))
    if not drop:
        return []
    kept = [ln for i, ln in enumerate(lines) if i not in drop]
    if _rewrite_lines(full, original, kept):
        return [f"Removed {len(drop)} earlier duplicate .properties line(s) (keep-last): {rel.as_posix()}"]
    return []


def _fix_gradle_dependencies(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    seen: dict[str, int] = {}
    drop: set[int] = set()
    for idx, normalized in _gradle_dependency_lines(lines):
        if normalized and normalized in seen:
            drop.add(idx)
        elif normalized:
            seen[normalized] = idx
    if drop and _rewrite_lines(full, original, [ln for i, ln in enumerate(lines) if i not in drop]):
        return [f"Removed {len(drop)} duplicate Gradle dependency line(s): {rel.as_posix()}"]
    return []


def _fix_gradle_settings(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    seen: set[str] = set()
    new_lines: list[str] = []
    changed = False
    for line in lines:
        args = _include_args(line)
        if not args:
            new_lines.append(line)
            continue
        kept_raw = [raw for value, raw in args if value not in seen]
        newly = [value for value, _raw in args if value not in seen]
        if len(kept_raw) == len(args):
            seen.update(newly)
            new_lines.append(line)
            continue
        changed = True
        seen.update(newly)
        if not kept_raw:
            continue
        indent = line[:len(line) - len(line.lstrip())]
        suffix = line[line.rfind(")") + 1:] if ")" in line else ""
        new_lines.append(f"{indent}include({', '.join(kept_raw)}){suffix}")
    if changed and _rewrite_lines(full, original, new_lines):
        return [f"Removed duplicate Gradle include entries: {rel.as_posix()}"]
    return []


def _fix_ci_pins(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    seen_repos: set[str] = set()
    seen_raw: dict[str, str] = {}
    drop: set[int] = set()
    for repo, idx, raw in _ci_pin_entries(lines):
        if repo in seen_repos and seen_raw.get(raw) == repo:
            drop.add(idx)  # byte-identical repeat only
        seen_repos.add(repo)
        seen_raw[raw] = repo
    if drop and _rewrite_lines(full, original, [ln for i, ln in enumerate(lines) if i not in drop]):
        return [f"Removed {len(drop)} byte-identical duplicate CI source pin(s): {rel.as_posix()}"]
    return []


def _fix_java_imports(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    seen: set[str] = set()
    drop: set[int] = set()
    for idx, normalized in _java_import_lines(lines):
        if normalized in seen:
            drop.add(idx)
        else:
            seen.add(normalized)
    if drop and _rewrite_lines(full, original, [ln for i, ln in enumerate(lines) if i not in drop]):
        return [f"Removed {len(drop)} duplicate Java import(s): {rel.as_posix()}"]
    return []


def _fix_ignore_file(root: Path, rel: Path) -> list[str]:
    full = root / rel
    original = full.read_text(encoding="utf-8")
    lines = original.splitlines()
    drop = set(_ignore_duplicate_lines(lines))
    if drop and _rewrite_lines(full, original, [ln for i, ln in enumerate(lines) if i not in drop]):
        return [f"Removed {len(drop)} duplicate ignore line(s): {rel.as_posix()}"]
    return []


def apply_duplication_fixes(root: Path, files: list[Path]) -> list[str]:
    """Apply safe deterministic dup.* fixes for the given tracked files."""
    applied: list[str] = []
    for rel in files:
        full = root / rel
        if not full.is_file() or _excluded(rel.as_posix()):
            continue
        try:
            if rel.suffix == ".properties":
                applied.extend(_fix_properties(root, rel))
            elif rel.name in {"build.gradle", "build.gradle.kts"}:
                applied.extend(_fix_gradle_dependencies(root, rel))
            elif rel.name in {"settings.gradle", "settings.gradle.kts"}:
                applied.extend(_fix_gradle_settings(root, rel))
            elif rel.as_posix() == ".tavallci/ci.yaml":
                applied.extend(_fix_ci_pins(root, rel))
            elif rel.suffix == ".java":
                applied.extend(_fix_java_imports(root, rel))
            elif rel.name in _IGNORE_NAMES:
                applied.extend(_fix_ignore_file(root, rel))
        except (OSError, UnicodeDecodeError):
            continue
    return applied


DUPLICATION_ENGINES = {
    "dup-code-clone-blocks": check_dup_code_clone_blocks,
    "dup-java-type-name-across-modules": check_dup_java_type_name_across_modules,
    "dup-http-route-mapping": check_dup_http_route_mapping,
    "dup-config-keys": check_dup_config_keys,
    "dup-gradle-dependency-and-include": check_dup_gradle_dependency_and_include,
    "dup-ci-source-pins": check_dup_ci_source_pins,
    "dup-java-imports": check_dup_java_imports,
    "dup-doc-headings-and-paragraphs": check_dup_doc_headings_and_paragraphs,
    "dup-plugin-skill-agent-ids": check_dup_plugin_skill_agent_ids,
    "dup-workflow-manifest-ids": check_dup_workflow_manifest_ids,
    "dup-test-bodies": check_dup_test_bodies,
    "dup-lint-inventory": check_dup_lint_inventory,
    "dup-binary-assets": check_dup_binary_assets,
    "dup-ignore-file-lines": check_dup_ignore_file_lines,
}
