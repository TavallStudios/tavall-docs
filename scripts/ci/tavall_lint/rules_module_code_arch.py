"""Pack 3: Tavall Module Architecture, Third-Party Tool Wrapper Boundaries, Wrapped GitHub CLI, and Deep Code Architecture rules."""
from __future__ import annotations

from pathlib import Path
import re

from tavall_lint.ast_helpers import RepoSnapshot, node_line, node_text, walk_nodes

CANONICAL_PRIMARY_TYPES = frozenset({"RUNTIME", "SYSTEM", "FEATURE", "APPLICATION", "API", "TOOLING", "TEST_SUITE"})
SECONDARY_ONLY_ROLES = frozenset({"LIBRARY", "PROVIDER", "ADAPTER", "INTEGRATION"})

MODULE_TYPE_README_RE = re.compile(
    r"(?:Primary\s+(?:module\s+)?type|Module\s+Type)\s*(?:\*\*|\*)?\s*[:—-]\s*(?:\*\*|\*)?\s*`?([A-Z][A-Z0-9_]+)`?",
    re.IGNORECASE,
)
RUNTIME_OWNER_README_RE = re.compile(
    r"(?:Runtime(?:\s+owner)?)\s*(?:\*\*|\*)?\s*[:—-]\s*",
    re.IGNORECASE,
)
GRADLE_INCLUDE_RE = re.compile(r"""include\s*\(\s*["']:([a-z0-9][a-z0-9._:-]*)["']""")
GRADLE_PROJECT_DEP_RE = re.compile(r"""project\s*\(\s*["']:([a-z0-9][a-z0-9._:-]*)["']\s*\)""")

THIRD_PARTY_CLI_CALL_RE = re.compile(
    r"""(?:ProcessBuilder\s*\([^;\n]*|Runtime\.getRuntime\(\)\.exec\s*\([^;\n]*|subprocess\.(?:run|Popen|check_output|check_call|call)\s*\([^;\n]*|child_process\.(?:exec|execFile|spawn|execSync|spawnSync)\s*\([^;\n]*)["'](?:gh|ffmpeg|ffprobe|playwright|chromium|remotion|hyperframes|oxlint|ast-grep|ruff|shellcheck|yamllint|markdownlint-cli2|jdeps)["']"""
)
VENDOR_ENV_VAR_RE = re.compile(
    r"""(?:System\.getenv|os\.environ(?:\.get)?|os\.getenv|process\.env)\s*(?:\[|\(|\.)\s*["']?(GH_TOKEN|GH_CONFIG_DIR|PLAYWRIGHT_BROWSERS_PATH|FFMPEG_PATH|FFPROBE_PATH|CHROMIUM_PATH|OPENCV_LIB_PATH)\b"""
)
LEGACY_GITHUB_OP_RE = re.compile(r"(?:/usr/local/bin/tavall-cloud-github-operation|tavall-cloud-github-runner-all\.jar)")

VENDOR_DUMP_IMPORT_RE = re.compile(
    r"(?:import\s+(?:com\.microsoft\.playwright|org\.bytedeco\.opencv|org\.opencv|org\.kohsuke\.github|net\.bramp\.ffmpeg)|(?:ffmpeg|ffprobe|playwright|remotion|hyperframes))"
)
PER_SYSTEM_LIFECYCLE_MAP_RE = re.compile(
    r"(?:ConcurrentHashMap|HashMap)\s*<\s*String\s*,\s*[A-Za-z0-9_]*(?:Feature|Module|System)\s*>"
)
WEB_FRONTEND_FORBIDDEN_RE = re.compile(
    r"(?:POST\s+/mcp/|/mcp/\{service\}|com\.stripe\.|com\.paypal\.|package\s+org\.tavall\.web\.frontend\.forge\b|SessionAuthenticationStrategy|MfaVerificationService)"
)
DAO_EVASION_TYPE_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*(?:Dao|DAO|DataAccessObject|RepositoryImpl|RepositoryAdapter|RepositoryStore)$")


def _gradle_subprojects(snap: RepoSnapshot) -> list[str]:
    settings_paths = [p for p in snap.files() if p.as_posix() in {"settings.gradle.kts", "settings.gradle"}]
    modules: list[str] = []
    for sp in settings_paths:
        pf = snap.parse(sp)
        if not pf:
            continue
        for m in GRADLE_INCLUDE_RE.finditer(pf.text):
            mod = m.group(1).replace(":", "/")
            if mod not in modules:
                modules.append(mod)
    return modules


def _is_wrapper_path(posix: str) -> bool:
    low = posix.casefold()
    if any(seg in low for seg in (
        "/wrappers/", "tavall_lint/wrappers/", "tavall-gh/", "tavall-open-cv/",
        "tavall-ffmpeg/", "tavall-playwright/", "tavall-chromium/",
        "tavall-hyperframes/", "tavall-remotion/", "tavall-animotion/",
        "tavall-oxlint/", "tavall-ast-grep/", "tavall-ruff/", "tavall-shellcheck/",
        "tavall-yamllint/", "tavall-jdeps/", "tavall-markdownlint/",
    )):
        return True
    parts = Path(posix).parts
    if parts and parts[0].startswith("tavall-") and any(
        k in parts[0] for k in ("-gh", "-ffmpeg", "-playwright", "-chromium", "-open-cv", "-remotion", "-hyperframes", "-animotion")
    ):
        return True
    return False


# ── A. Tavall Module Architecture (MODULE_SEPARATION.md & MODULE_TYPES.md) ──


def check_module_canonical_primary_type(snap: RepoSnapshot) -> tuple[str, list[str]]:
    mt_files = [p for p in snap.files() if p.name == "MODULE_TYPE"]
    mod_readmes = [
        p for p in snap.files()
        if p.name == "README.md" and len(p.parts) >= 2 and p.parts[0] != "docs"
        and "archive" not in {x.casefold() for x in p.parts}
    ]
    if not mt_files and not mod_readmes:
        return "NOT_APPLICABLE", ["No module MODULE_TYPE or subproject README files in repository"]
    findings: list[str] = []
    for p in mt_files:
        pf = snap.parse(p)
        if not pf:
            continue
        first_line = pf.text.strip().splitlines()[0].strip().upper() if pf.text.strip() else ""
        tokens = [t.strip() for t in re.split(r"[/,;+]", first_line) if t.strip()]
        val = tokens[0] if tokens else ""
        if val in SECONDARY_ONLY_ROLES:
            findings.append(f"{pf.posix}: '{val}' is a secondary role, not a canonical primary module type (use RUNTIME|SYSTEM|FEATURE|APPLICATION|API|TOOLING|TEST_SUITE)")
        elif val not in CANONICAL_PRIMARY_TYPES:
            findings.append(f"{pf.posix}: unknown primary module type '{first_line}' (expected one of {sorted(CANONICAL_PRIMARY_TYPES)})")
        else:
            bad_sec = [t for t in tokens[1:] if t not in SECONDARY_ONLY_ROLES and t not in CANONICAL_PRIMARY_TYPES]
            if bad_sec:
                findings.append(f"{pf.posix}: unknown secondary module role(s) {bad_sec} in '{first_line}'")
    for p in mod_readmes:
        pf = snap.parse(p)
        if not pf:
            continue
        m = MODULE_TYPE_README_RE.search(pf.text)
        if not m:
            continue
        val = m.group(1).upper()
        if val in SECONDARY_ONLY_ROLES:
            findings.append(f"{pf.posix}: primary module type '{val}' is a secondary role; classify using canonical primary type and record '{val}' as secondary role")
        elif val not in CANONICAL_PRIMARY_TYPES:
            findings.append(f"{pf.posix}: non-canonical primary module type '{val}' (expected RUNTIME|SYSTEM|FEATURE|APPLICATION|API|TOOLING|TEST_SUITE)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_six_identity_axes_readme(snap: RepoSnapshot) -> tuple[str, list[str]]:
    subprojects = _gradle_subprojects(snap)
    if not subprojects:
        return "NOT_APPLICABLE", ["No Gradle subprojects declared in settings.gradle(.kts)"]
    tracked = {p.as_posix() for p in snap.files()}
    checked = 0
    findings: list[str] = []
    for mod in subprojects:
        readme_rel = f"{mod}/README.md"
        if readme_rel not in tracked:
            continue
        checked += 1
        pf = snap.parse(Path(readme_rel))
        if not pf:
            continue
        if not MODULE_TYPE_README_RE.search(pf.text):
            findings.append(f"{readme_rel}: module README must record canonical Module Type (MODULE_SEPARATION.md §2)")
        if not RUNTIME_OWNER_README_RE.search(pf.text):
            findings.append(f"{readme_rel}: module README must record Runtime ownership (Self, owning module, or None)")
    if checked == 0:
        return "NOT_APPLICABLE", ["No Gradle subproject README.md files to verify"]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_subproject_tavallci_and_progression(snap: RepoSnapshot) -> tuple[str, list[str]]:
    subprojects = _gradle_subprojects(snap)
    if not subprojects:
        return "NOT_APPLICABLE", ["No Gradle subprojects declared in settings.gradle(.kts)"]
    tracked = {p.as_posix() for p in snap.files()}
    root_ci = ".tavallci/ci.yaml" in tracked
    root_ci_text = (snap.parse(Path(".tavallci/ci.yaml")).text if root_ci and snap.parse(Path(".tavallci/ci.yaml")) else "")
    findings: list[str] = []
    for mod in subprojects:
        if f"{mod}/build.gradle.kts" not in tracked and f"{mod}/build.gradle" not in tracked:
            continue
        has_local_ci = f"{mod}/.tavallci/ci.yaml" in tracked
        mod_leaf = mod.split("/")[-1]
        in_root_ci = root_ci and (mod in root_ci_text or mod_leaf in root_ci_text)
        if not has_local_ci and not in_root_ci:
            findings.append(f"{mod}: Gradle module has neither module-local .tavallci/ci.yaml nor root .tavallci/ci.yaml declaration")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_no_cyclic_gradle_dependencies(snap: RepoSnapshot) -> tuple[str, list[str]]:
    build_files = [
        p for p in snap.files()
        if p.name in {"build.gradle.kts", "build.gradle"} and len(p.parts) >= 2
    ]
    if not build_files:
        return "NOT_APPLICABLE", ["No subproject Gradle build files in repository"]
    graph: dict[str, list[str]] = {}
    for bf in build_files:
        mod = ":".join(bf.parts[:-1])
        pf = snap.parse(bf)
        if not pf:
            continue
        deps = [m.group(1) for m in GRADLE_PROJECT_DEP_RE.finditer(pf.text)]
        graph[mod] = deps
    findings: list[str] = []
    visited: set[str] = set()
    stack: list[str] = []
    on_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        stack.append(node)
        for nxt in graph.get(node, ()):
            if nxt not in graph:
                continue
            if nxt in on_stack:
                cycle = " -> ".join(stack[stack.index(nxt):] + [nxt])
                findings.append(f"Cyclic Gradle module dependency detected: {cycle}")
            elif nxt not in visited:
                dfs(nxt)
        stack.pop()
        on_stack.remove(node)

    for node in sorted(graph):
        if node not in visited:
            dfs(node)
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_dependency_direction(snap: RepoSnapshot) -> tuple[str, list[str]]:
    build_files = [
        p for p in snap.files()
        if p.name in {"build.gradle.kts", "build.gradle"} and len(p.parts) >= 2
    ]
    if not build_files:
        return "NOT_APPLICABLE", ["No subproject Gradle build files in repository"]
    findings: list[str] = []
    for bf in build_files:
        mod = bf.parts[-2].casefold()
        pf = snap.parse(bf)
        if not pf:
            continue
        deps = [m.group(1).casefold() for m in GRADLE_PROJECT_DEP_RE.finditer(pf.text)]
        if mod.endswith("-api"):
            for dep in deps:
                if dep.endswith(("-runtime", "-app", "-system", "-feature", "-service", "-provider")):
                    findings.append(f"{pf.posix}: API module '{mod}' must not depend on implementation/runtime module ':{dep}'")
        if not mod.endswith("-test-suite"):
            for dep in deps:
                if dep.endswith("-test-suite"):
                    findings.append(f"{pf.posix}: production module '{mod}' must not depend on TEST_SUITE module ':{dep}'")
        if "filesystem" in mod and (mod.endswith("-zfs") or mod.endswith("-nfs") or mod.endswith("-feature")):
            if re.search(r"(?:io\.lettuce|redis\.clients|jedis|tavall-database)", pf.text):
                findings.append(f"{pf.posix}: Filesystem FEATURE module '{mod}' must not depend on Redis/tavall-database")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_no_per_system_handmade_lifecycle_map(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if not any(k in p.as_posix().casefold() for k in ("tavall-di", "tavall-registry", "modulelifecycleregistry"))
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No application Java files outside DI/Registry infrastructure"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if PER_SYSTEM_LIFECYCLE_MAP_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: handmade per-SYSTEM module/feature lifecycle map is prohibited; use canonical tavall-di/tavall-registry lifecycle")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_web_frontend_consolidation_boundary(snap: RepoSnapshot) -> tuple[str, list[str]]:
    frontend_files = [
        p for p in snap.java_files(main_only=True)
        if any(
            part.endswith("-web-frontend") and part != "tavall-web-frontend"
            for part in p.parts
        )
    ]
    if not frontend_files:
        return "NOT_APPLICABLE", ["No consolidated product *-web-frontend module Java sources in repository"]
    findings: list[str] = []
    for p in frontend_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if WEB_FRONTEND_FORBIDDEN_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: product *-web-frontend module must not own auth/MFA, MCP transport, payment provider SDK, or duplicate Forge primitives (MODULE_SEPARATION.md §8.3)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_no_generic_vendor_dumping_ground(snap: RepoSnapshot) -> tuple[str, list[str]]:
    generic_files = [
        p for p in snap.java_files(main_only=True)
        if any(
            part.endswith(("-tools", "-common", "-util", "-utils"))
            and part not in {"tavall-java-tools", "tavall-test-suite-tools"}
            for part in p.parts
        )
    ]
    if not generic_files:
        return "NOT_APPLICABLE", ["No generic *-tools/*-common/*-util module Java files in repository"]
    findings: list[str] = []
    for p in generic_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if VENDOR_DUMP_IMPORT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: reusable third-party integration must live in a dedicated tavall-<tool> wrapper module, not a generic *-tools/*-common/*-util module")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# ── B. Third-Party Tool Wrapper Boundaries & Wrapped GitHub CLI ──


def check_thirdparty_all_external_tools_wrapped(snap: RepoSnapshot) -> tuple[str, list[str]]:
    code_files = [
        p for p in snap.files()
        if p.suffix in {".java", ".py", ".js", ".ts"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "node_modules" not in p.parts
        and not _is_wrapper_path(p.as_posix())
        and p.as_posix() not in {"scripts/ci/tavall_lint/rules_module_code_arch.py"}
    ]
    if not code_files:
        return "NOT_APPLICABLE", ["No production source files outside third-party wrapper boundaries"]
    findings: list[str] = []
    for p in code_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("//", "#")):
                continue
            if THIRD_PARTY_CLI_CALL_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: direct invocation of third-party CLI outside its canonical tavall-<tool> wrapper is prohibited (THIRD_PARTY_TOOL_BOUNDARIES.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_thirdparty_no_vendor_env_vars_outside_wrapper(snap: RepoSnapshot) -> tuple[str, list[str]]:
    code_files = [
        p for p in snap.files()
        if p.suffix in {".java", ".py", ".js", ".ts"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "node_modules" not in p.parts
        and not _is_wrapper_path(p.as_posix())
        and p.as_posix() not in {"scripts/ci/tavall_lint/rules_module_code_arch.py"}
    ]
    if not code_files:
        return "NOT_APPLICABLE", ["No production source files outside third-party wrapper boundaries"]
    findings: list[str] = []
    for p in code_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith(("//", "#")):
                continue
            m = VENDOR_ENV_VAR_RE.search(line)
            if m:
                findings.append(f"{pf.posix}:{lineno}: vendor env var '{m.group(1)}' must be read only inside the owning tavall-<tool> wrapper")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ci_wrapped_gh_cli_no_legacy_github_op(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix in {".java", ".py", ".sh", ".yaml", ".yml"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and p.parts[:1] != ("docs",)
        and p.as_posix() not in {"scripts/ci/tavall_lint/rules_module_code_arch.py"}
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No CI/code/script files to check for retired GitHub operation runner"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if LEGACY_GITHUB_OP_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: retired tavall-cloud-github-operation runner is prohibited; use Tavall CI with wrapped tavall-gh CLI")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# ── C. Deep Code Architecture Chapters (docs/quality/code-architecture/*) ──


def check_java_di_max_four_managed_dependencies(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = snap.java_files(main_only=True)
    if not java_files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf:
            continue
        for m in re.finditer(r"DependencyAccess\s*<([^>]+)>", pf.text):
            raw_args = m.group(1)
            # Count top-level generic arguments separated by commas
            depth = 0
            count = 1
            for ch in raw_args:
                if ch == "<":
                    depth += 1
                elif ch == ">":
                    depth -= 1
                elif ch == "," and depth == 0:
                    count += 1
            if count > 4:
                line = pf.text[:m.start()].count("\n") + 1
                findings.append(f"{pf.posix}:{line}: DependencyAccess declares {count} managed dependencies (max 4 without architectural split/review; DEPENDENCY_INJECTION_AND_ORCHESTRATION.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_di_no_direct_dependency_map(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if not any(
            k in p.as_posix().casefold()
            for k in ("tavall-di", "/dependency/", "bootstrap", "composition", "runtimebuilder")
        )
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No consumer Java files outside DI/bootstrap infrastructure"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p)
        if not pf or "@CompositionBoundary" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if re.search(r"\b(?:IDependencyMap|DependencyMap)\b", line):
                findings.append(f"{pf.posix}:{lineno}: direct IDependencyMap/DependencyMap usage is prohibited outside DI/bootstrap infrastructure; use DependencyAccess<...>")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_builder_not_dependency_container(snap: RepoSnapshot) -> tuple[str, list[str]]:
    builders = [p for p in snap.java_files(main_only=True) if p.stem.endswith("Builder")]
    if not builders:
        return "NOT_APPLICABLE", ["No *Builder Java classes in repository"]
    findings: list[str] = []
    for p in builders:
        pf = snap.parse(p, "java")
        if not pf:
            continue
        if re.search(r"\bDependencyAccess\b|\bEntityManager\b|\bHttpClient\b", pf.text):
            findings.append(f"{pf.posix}: *Builder must remain construction-only and must not act as a DI dependency container or perform DB/HTTP I/O (BUILDERS.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_router_no_persistence_or_state(snap: RepoSnapshot) -> tuple[str, list[str]]:
    routers = [p for p in snap.java_files(main_only=True) if p.stem.endswith("Router")]
    if not routers:
        return "NOT_APPLICABLE", ["No *Router Java classes in repository"]
    findings: list[str] = []
    for p in routers:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if re.search(r"\b(?:EntityManager|JdbcTemplate|PreparedStatement|DataSource|DriverManager)\b|\.beginTransaction\s*\(", line):
                findings.append(f"{pf.posix}:{lineno}: *Router must only route/delegate and must not perform direct JDBC/JPA persistence (ROUTERS_AND_DELEGATION.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_request_result_immutable(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [p for p in snap.java_files(main_only=True) if p.stem.endswith(("Request", "Result"))]
    if not targets:
        return "NOT_APPLICABLE", ["No *Request/*Result Java types in repository"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type == "method_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                mname = node_text(name_node, pf.raw)
                txt = node_text(node, pf.raw)
                if mname.startswith("set") and len(mname) > 3 and mname[3].isupper() and "public " in txt.split("{", 1)[0]:
                    findings.append(f"{pf.posix}:{node_line(node)}: *Request/*Result type defines mutable public setter '{mname}'; use immutable record or final value fields")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_formatter_viewer_read_only(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [p for p in snap.java_files(main_only=True) if p.stem.endswith(("Formatter", "Viewer"))]
    if not targets:
        return "NOT_APPLICABLE", ["No *Formatter/*Viewer Java classes in repository"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if re.search(r"\b(?:Files\.write|EntityManager|PreparedStatement)\b|\.(?:save|delete|update|persist)\s*\(", line):
                findings.append(f"{pf.posix}:{lineno}: *Formatter/*Viewer must remain read-only presentation and must not mutate DB/filesystem state")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_utility_class_pure_and_final(snap: RepoSnapshot) -> tuple[str, list[str]]:
    utils = [p for p in snap.java_files(main_only=True) if p.stem.endswith(("Util", "Utils"))]
    if not utils:
        return "NOT_APPLICABLE", ["No *Util/*Utils Java classes in repository"]
    findings: list[str] = []
    for p in utils:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type == "class_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                cname = node_text(name_node, pf.raw)
                if not cname.endswith(("Util", "Utils")):
                    continue
                header = node_text(node, pf.raw).split("{", 1)[0]
                if "final " not in header and "abstract " not in header:
                    findings.append(f"{pf.posix}:{node_line(node)}: pure utility class '{cname}' must be declared final (UTILITIES.md)")
                if "DependencyAccess" in node_text(node, pf.raw):
                    findings.append(f"{pf.posix}:{node_line(node)}: pure utility class '{cname}' must not depend on Tavall DI DependencyAccess")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_cli_command_uses_tavall_cli(snap: RepoSnapshot) -> tuple[str, list[str]]:
    cmds = [
        p for p in snap.java_files(main_only=True)
        if p.stem.endswith("Command") and "tavall-cli" not in p.as_posix().casefold()
    ]
    if not cmds:
        return "NOT_APPLICABLE", ["No external *Command Java classes outside tavall-cli"]
    findings: list[str] = []
    for p in cmds:
        pf = snap.parse(p)
        if not pf:
            continue
        if "System.exit(" in pf.text and not re.search(r"\b(?:CLICommand|ICLICommand)\b", pf.text):
            findings.append(f"{pf.posix}: *Command calls System.exit() without implementing Tavall CLI CLICommand/ICLICommand contract (CLI_FRAMEWORK.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_method_max_length(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = snap.java_files(main_only=True)
    if not java_files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type == "method_declaration":
                length = int(node.end_point[0]) - int(node.start_point[0]) + 1
                if length > 120:
                    name_node = node.child_by_field_name("name")
                    mname = node_text(name_node, pf.raw) if name_node else "?"
                    findings.append(f"{pf.posix}:{node_line(node)}: method '{mname}' is {length} lines (>120); split cohesive helper or handler (METHODS.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_entity_no_dao_evasion(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = snap.java_files(main_only=True)
    if not java_files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type in {"class_declaration", "interface_declaration", "record_declaration"}:
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                tname = node_text(name_node, pf.raw)
                if DAO_EVASION_TYPE_RE.match(tname):
                    findings.append(f"{pf.posix}:{node_line(node)}: type '{tname}' evades *Repository prohibition; use Tavall Database entity persistence (ENTITY_PERSISTENCE.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_test_no_tautological_mock_suite(snap: RepoSnapshot) -> tuple[str, list[str]]:
    tests = snap.java_files(main_only=False, test_only=True)
    if not tests:
        return "NOT_APPLICABLE", ["No Java test files in repository"]
    findings: list[str] = []
    for p in tests:
        pf = snap.parse(p)
        if not pf:
            continue
        mock_count = len(re.findall(r"(?:@Mock\b|\bMockito\.mock\s*\(|\bmock\s*\()", pf.text))
        if mock_count >= 8 and not re.search(r"\b(?:Testcontainers|PostgreSQLContainer|GenericContainer|TavallDependency|DependencyBootstrap)\b", pf.text):
            findings.append(f"{pf.posix}: test declares {mock_count} mocks with no real runtime/container composition; prefer real behavior tests (TESTING_AND_GIT.md)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


MODULE_CODE_ARCH_ENGINES = {
    "module-canonical-primary-type": check_module_canonical_primary_type,
    "module-six-identity-axes": check_module_six_identity_axes_readme,
    "module-subproject-tavallci": check_module_subproject_tavallci_and_progression,
    "module-no-cyclic-gradle": check_module_no_cyclic_gradle_dependencies,
    "module-dependency-direction": check_module_dependency_direction,
    "module-no-handmade-lifecycle-map": check_module_no_per_system_handmade_lifecycle_map,
    "module-web-frontend-boundary": check_module_web_frontend_consolidation_boundary,
    "module-no-vendor-dumping-ground": check_module_no_generic_vendor_dumping_ground,
    "thirdparty-all-tools-wrapped": check_thirdparty_all_external_tools_wrapped,
    "thirdparty-no-vendor-env-vars": check_thirdparty_no_vendor_env_vars_outside_wrapper,
    "ci-wrapped-gh-no-legacy-op": check_ci_wrapped_gh_cli_no_legacy_github_op,
    "java-di-max-four-deps": check_java_di_max_four_managed_dependencies,
    "java-di-no-direct-dep-map": check_java_di_no_direct_dependency_map,
    "java-builder-no-di-container": check_java_builder_not_dependency_container,
    "java-router-no-persistence": check_java_router_no_persistence_or_state,
    "java-request-result-immutable": check_java_request_result_immutable,
    "java-formatter-viewer-readonly": check_java_formatter_viewer_read_only,
    "java-utility-pure-final": check_java_utility_class_pure_and_final,
    "java-cli-uses-tavall-cli": check_java_cli_command_uses_tavall_cli,
    "java-method-max-length": check_java_method_max_length,
    "java-entity-no-dao-evasion": check_java_entity_no_dao_evasion,
    "java-test-no-mock-bloat": check_java_test_no_tautological_mock_suite,
}
