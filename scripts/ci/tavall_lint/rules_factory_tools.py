"""Rule adapters consuming canonical Tavall third-party tool wrappers (tavall_lint.wrappers)."""
from __future__ import annotations

from tavall_lint.ast_helpers import RepoSnapshot
from tavall_lint.wrappers import (
    AST_GREP,
    JDEPS,
    MARKDOWNLINT,
    OXLINT,
    RUFF,
    SHELLCHECK,
    YAMLLINT,
    resolve_tool_binary,
)

JS_TS_SUFFIXES = frozenset({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"})


def resolve_factory_tool(name: str) -> str | None:
    return resolve_tool_binary(name)


def check_oxlint_factory(snap: RepoSnapshot) -> tuple[str, list[str]]:
    js_files = [
        p for p in snap.files()
        if p.suffix.casefold() in JS_TS_SUFFIXES
        and "node_modules" not in p.parts
        and "build" not in p.parts
        and "dist" not in p.parts
    ]
    if not js_files:
        return "NOT_APPLICABLE", ["No tracked JS/TS source files in repository"]
    res = OXLINT.lint_files(snap.root, js_files)
    if not res.available or res.timed_out:
        return "INCOMPLETE", [res.error or "tavall-oxlint unavailable"]
    if res.exit_code == 0:
        return "PASS", []
    output = (res.stdout + "\n" + res.stderr).strip()
    lines = [ln for ln in output.splitlines() if ln.strip() and not ln.startswith("Found ")][:50]
    return "FINDINGS", lines or ["tavall-oxlint reported JS/TS violations"]


def check_ast_grep_polyglot(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".rs"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
        and "build" not in p.parts and "target" not in p.parts
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No JS/TS/Rust source files for ast-grep structural rules"]
    if not AST_GREP.executable():
        return "INCOMPLETE", ["JS/TS/Rust files exist but tavall-ast-grep wrapper has no ast-grep binary"]
    findings: list[str] = []
    js_ts = [p.as_posix() for p in targets if p.suffix.casefold() in JS_TS_SUFFIXES]
    if js_ts:
        for pat, desc in (
            ("debugger", "prohibited debugger statement"),
            ("try { $$$A } catch ($E) {}", "empty catch block swallows errors"),
        ):
            res, matches = AST_GREP.search_pattern(snap.root, pat, "javascript", js_ts)
            if not res.available or res.timed_out:
                return "INCOMPLETE", [res.error or "tavall-ast-grep unavailable"]
            for m in matches[:25]:
                fpath = m.get("file", "?")
                line = m.get("range", {}).get("start", {}).get("line", 0) + 1
                findings.append(f"{fpath}:{line}: tavall-ast-grep: {desc}")
    rs_files = [p.as_posix() for p in targets if p.suffix.casefold() == ".rs"]
    if rs_files:
        res, matches = AST_GREP.search_pattern(snap.root, "$X.unwrap()", "rust", rs_files)
        if not res.available or res.timed_out:
            return "INCOMPLETE", [res.error or "tavall-ast-grep unavailable"]
        for m in matches[:25]:
            fpath = m.get("file", "?")
            line = m.get("range", {}).get("start", {}).get("line", 0) + 1
            findings.append(f"{fpath}:{line}: tavall-ast-grep: unchecked Rust .unwrap() in production code")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ruff_python(snap: RepoSnapshot) -> tuple[str, list[str]]:
    py_files = [
        p for p in snap.files()
        if p.suffix == ".py" and "venv" not in p.parts and ".venv" not in p.parts
        and "site-packages" not in p.parts
    ]
    if not py_files:
        return "NOT_APPLICABLE", ["No tracked Python files in repository"]
    res = RUFF.check_files(snap.root, py_files)
    if not res.available or res.timed_out:
        return "INCOMPLETE", [res.error or "tavall-ruff unavailable"]
    if res.exit_code == 0:
        return "PASS", []
    lines = [
        ln for ln in res.stdout.splitlines()
        if ln.strip() and not ln.startswith("Found ") and not ln.startswith("[*]")
    ][:50]
    return ("FINDINGS", lines or [res.stderr.strip() or "tavall-ruff reported Python errors"])


def check_shellcheck_scripts(snap: RepoSnapshot) -> tuple[str, list[str]]:
    sh_files = [
        p for p in snap.files()
        if p.suffix == ".sh" or (len(p.parts) >= 3 and p.parts[:2] == ("scripts", "ci") and p.suffix == "")
    ]
    valid_sh: list[str] = []
    for p in sh_files:
        pf = snap.parse(p)
        if pf and pf.text.startswith("#!") and "sh" in pf.text.splitlines()[0]:
            valid_sh.append(p.as_posix())
    if not valid_sh:
        return "NOT_APPLICABLE", ["No shell scripts in repository"]
    res = SHELLCHECK.check_scripts(snap.root, valid_sh)
    if not res.available or res.timed_out:
        return "INCOMPLETE", [res.error or "tavall-shellcheck unavailable"]
    if res.exit_code == 0:
        return "PASS", []
    lines = [ln for ln in res.stdout.splitlines() if ln.strip()][:50]
    return "FINDINGS", lines or [res.stderr.strip() or "tavall-shellcheck reported shell errors"]


def check_yamllint_configs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    yml_files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".yml", ".yaml"} and "node_modules" not in p.parts
    ]
    if not yml_files:
        return "NOT_APPLICABLE", ["No tracked YAML files in repository"]
    res = YAMLLINT.check_configs(snap.root, yml_files)
    if not res.available or res.timed_out:
        return "INCOMPLETE", [res.error or "tavall-yamllint unavailable"]
    if res.exit_code == 0:
        return "PASS", []
    lines = [ln for ln in res.stdout.splitlines() if "[error]" in ln][:50]
    return ("FINDINGS", lines) if lines else ("PASS", [])


def check_jdeps_compiled_jars(snap: RepoSnapshot) -> tuple[str, list[str]]:
    jars = sorted(
        p for p in snap.root.glob("**/build/libs/*.jar")
        if p.is_file() and not p.name.endswith(("-sources.jar", "-javadoc.jar"))
    )
    if not jars:
        return "NOT_APPLICABLE", ["No compiled build/libs/*.jar artifacts present in checkout"]
    if not JDEPS.executable():
        return "INCOMPLETE", ["Compiled JARs exist but tavall-jdeps wrapper has no jdeps binary"]
    findings: list[str] = []
    for jar in jars[:10]:
        res = JDEPS.check_jdk_internals(snap.root, jar)
        if not res.available or res.timed_out:
            return "INCOMPLETE", [res.error or "tavall-jdeps unavailable"]
        for line in res.stdout.splitlines():
            if "JDK internal API" in line or "sun.misc.Unsafe" in line:
                findings.append(f"{jar.relative_to(snap.root).as_posix()}: tavall-jdeps: {line.strip()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_markdownlint_docs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    md_files = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and "archive" not in {part.casefold() for part in p.parts}
    ]
    if not md_files:
        return "NOT_APPLICABLE", ["No active docs/**/*.md files in repository"]
    res = MARKDOWNLINT.check_docs(snap.root, md_files)
    if not res.available or res.timed_out:
        return "INCOMPLETE", [res.error or "tavall-markdownlint unavailable"]
    if res.exit_code == 0:
        return "PASS", []
    lines = [
        ln for ln in (res.stdout + "\n" + res.stderr).splitlines()
        if "MD042" in ln or "MD045" in ln
    ][:50]
    return ("FINDINGS", lines) if lines else ("PASS", [])


FACTORY_TOOL_ENGINES = {
    "oxlint": check_oxlint_factory,
    "ast-grep-polyglot": check_ast_grep_polyglot,
    "ruff-python": check_ruff_python,
    "shellcheck": check_shellcheck_scripts,
    "yamllint": check_yamllint_configs,
    "jdeps-jars": check_jdeps_compiled_jars,
    "markdownlint-docs": check_markdownlint_docs,
}
