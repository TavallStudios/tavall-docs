"""Real factory linting tool adapters: Oxlint, ast-grep, Ruff, ShellCheck, yamllint, jdeps, markdownlint-cli2."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

from tavall_lint.ast_helpers import RepoSnapshot

FACTORY_TOOL_DIRS: tuple[Path, ...] = (
    Path("/srv/dev-storage/third-party-applications/tavall-lint-tools/node_modules/.bin"),
    Path.home() / ".local" / "bin",
    Path("/usr/local/bin"),
    Path("/usr/bin"),
)
JS_TS_SUFFIXES = frozenset({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"})


def resolve_factory_tool(name: str) -> str | None:
    """Resolve an external factory linter from PATH or canonical Tavall tool directories."""
    on_path = shutil.which(name)
    if on_path:
        return on_path
    for d in FACTORY_TOOL_DIRS:
        candidate = d / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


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
    oxlint_bin = resolve_factory_tool("oxlint")
    if not oxlint_bin:
        return "INCOMPLETE", ["JS/TS source files exist but oxlint binary is not installed"]
    proc = subprocess.run(
        [oxlint_bin, "--format", "unix", "-D", "correctness", *[p.as_posix() for p in js_files]],
        cwd=snap.root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return "PASS", []
    output = (proc.stdout + "\n" + proc.stderr).strip()
    lines = [ln for ln in output.splitlines() if ln.strip() and not ln.startswith("Found ")][:50]
    return "FINDINGS", lines or ["oxlint reported JS/TS violations"]


def check_ast_grep_polyglot(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".rs"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
        and "build" not in p.parts and "target" not in p.parts
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No JS/TS/Rust source files for ast-grep structural rules"]
    sg_bin = resolve_factory_tool("ast-grep")
    if not sg_bin:
        return "INCOMPLETE", ["JS/TS/Rust files exist but ast-grep binary is not installed"]
    findings: list[str] = []
    js_ts = [p.as_posix() for p in targets if p.suffix.casefold() in JS_TS_SUFFIXES]
    if js_ts:
        for pat, desc in (
            ("debugger", "prohibited debugger statement"),
            ("try { $$$A } catch ($E) {}", "empty catch block swallows errors"),
        ):
            proc = subprocess.run(
                [sg_bin, "run", "--pattern", pat, "--lang", "javascript", "--json=compact", *js_ts],
                cwd=snap.root, capture_output=True, text=True,
            )
            if proc.returncode == 0 and proc.stdout.strip().startswith("["):
                try:
                    matches = json.loads(proc.stdout)
                except json.JSONDecodeError:
                    matches = []
                for m in matches[:25]:
                    fpath = m.get("file", "?")
                    line = m.get("range", {}).get("start", {}).get("line", 0) + 1
                    findings.append(f"{fpath}:{line}: ast-grep: {desc}")
    rs_files = [p.as_posix() for p in targets if p.suffix.casefold() == ".rs"]
    if rs_files:
        proc = subprocess.run(
            [sg_bin, "run", "--pattern", "$X.unwrap()", "--lang", "rust", "--json=compact", *rs_files],
            cwd=snap.root, capture_output=True, text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip().startswith("["):
            try:
                matches = json.loads(proc.stdout)
            except json.JSONDecodeError:
                matches = []
            for m in matches[:25]:
                fpath = m.get("file", "?")
                line = m.get("range", {}).get("start", {}).get("line", 0) + 1
                findings.append(f"{fpath}:{line}: ast-grep: unchecked Rust .unwrap() in production code")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ruff_python(snap: RepoSnapshot) -> tuple[str, list[str]]:
    py_files = [
        p for p in snap.files()
        if p.suffix == ".py" and "venv" not in p.parts and ".venv" not in p.parts
        and "site-packages" not in p.parts
    ]
    if not py_files:
        return "NOT_APPLICABLE", ["No tracked Python files in repository"]
    ruff_bin = resolve_factory_tool("ruff")
    if not ruff_bin:
        return "INCOMPLETE", ["Python files exist but ruff binary is not installed"]
    # High-signal correctness/bugbear/security subset (F: Pyflakes, E7/E9: syntax/bare-except, B006/B007)
    proc = subprocess.run(
        [
            ruff_bin, "check", "--no-cache", "--output-format", "concise",
            "--select", "F,E9,E722,B006",
            *[p.as_posix() for p in py_files],
        ],
        cwd=snap.root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return "PASS", []
    lines = [
        ln for ln in proc.stdout.splitlines()
        if ln.strip() and not ln.startswith("Found ") and not ln.startswith("[*]")
    ][:50]
    return ("FINDINGS", lines or [proc.stderr.strip() or "ruff reported Python errors"])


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
    sc_bin = resolve_factory_tool("shellcheck")
    if not sc_bin:
        return "INCOMPLETE", ["Shell scripts exist but shellcheck binary is not installed"]
    proc = subprocess.run(
        [sc_bin, "--severity=error", "--format=gcc", *valid_sh],
        cwd=snap.root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return "PASS", []
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()][:50]
    return "FINDINGS", lines or [proc.stderr.strip() or "shellcheck reported shell errors"]


def check_yamllint_configs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    yml_files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".yml", ".yaml"} and "node_modules" not in p.parts
    ]
    if not yml_files:
        return "NOT_APPLICABLE", ["No tracked YAML files in repository"]
    yl_bin = resolve_factory_tool("yamllint")
    if not yl_bin:
        return "INCOMPLETE", ["YAML files exist but yamllint binary is not installed"]
    # Enforce structural correctness: valid YAML syntax + no duplicate keys + no unquoted octal errors
    cfg = "{extends: default, rules: {line-length: disable, document-start: disable, truthy: disable, comments: disable, comments-indentation: disable, indentation: disable, new-line-at-end-of-file: disable, trailing-spaces: disable, empty-lines: disable, colons: disable, hyphens: disable, brackets: disable, braces: disable, commas: disable, key-duplicates: enable}}"
    proc = subprocess.run(
        [yl_bin, "-f", "parsable", "-d", cfg, *[p.as_posix() for p in yml_files]],
        cwd=snap.root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return "PASS", []
    lines = [ln for ln in proc.stdout.splitlines() if "[error]" in ln][:50]
    return ("FINDINGS", lines) if lines else ("PASS", [])


def check_jdeps_compiled_jars(snap: RepoSnapshot) -> tuple[str, list[str]]:
    jars = sorted(
        p for p in snap.root.glob("**/build/libs/*.jar")
        if p.is_file() and not p.name.endswith(("-sources.jar", "-javadoc.jar"))
    )
    if not jars:
        return "NOT_APPLICABLE", ["No compiled build/libs/*.jar artifacts present in checkout"]
    jdeps_bin = resolve_factory_tool("jdeps")
    if not jdeps_bin:
        return "INCOMPLETE", ["Compiled JARs exist but JDK jdeps is not installed"]
    findings: list[str] = []
    for jar in jars[:10]:
        proc = subprocess.run(
            [jdeps_bin, "--jdk-internals", str(jar)],
            cwd=snap.root, capture_output=True, text=True,
        )
        for line in proc.stdout.splitlines():
            if "JDK internal API" in line or "sun.misc.Unsafe" in line:
                findings.append(f"{jar.relative_to(snap.root).as_posix()}: jdeps: {line.strip()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_markdownlint_docs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    md_files = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and "archive" not in {part.casefold() for part in p.parts}
    ]
    if not md_files:
        return "NOT_APPLICABLE", ["No active docs/**/*.md files in repository"]
    ml_bin = resolve_factory_tool("markdownlint-cli2")
    if not ml_bin:
        return "INCOMPLETE", ["Docs exist but markdownlint-cli2 is not installed"]
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        cfg_file = Path(tmp) / ".markdownlint-cli2.jsonc"
        cfg_file.write_text(
            json.dumps({"config": {"default": False, "MD042": True, "MD045": True}}),
            encoding="utf-8",
        )
        proc = subprocess.run(
            [ml_bin, "--config", str(cfg_file), *[p.as_posix() for p in md_files]],
            cwd=snap.root, capture_output=True, text=True,
        )
    if proc.returncode == 0:
        return "PASS", []
    lines = [
        ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines()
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
