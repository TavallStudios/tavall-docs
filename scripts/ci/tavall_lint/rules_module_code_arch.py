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
    r"""(?:ProcessBuilder\s*\([^;\n]*|Runtime\.getRuntime\(\)\.exec\s*\([^;\n]*|subprocess\.(?:run|Popen|check_output|check_call|call)\s*\([^;\n]*|child_process\.(?:exec|execFile|spawn|execSync|spawnSync)\s*\([^;\n]*)["'](?:gh|ffmpeg|ffprobe|playwright|chromium|remotion|hyperframes|oxlint|ast-grep|ruff|shellcheck|yamllint|markdownlint-cli2|jdeps|node|npm|npx|pnpm|bun|t3code|t3)["']"""
)
VENDOR_ENV_VAR_RE = re.compile(
    r"""(?:System\.getenv|os\.environ(?:\.get)?|os\.getenv|process\.env)\s*(?:\[|\(|\.)\s*["']?(GH_TOKEN|GH_CONFIG_DIR|PLAYWRIGHT_BROWSERS_PATH|FFMPEG_PATH|FFPROBE_PATH|CHROMIUM_PATH|OPENCV_LIB_PATH|NODE_OPTIONS|NODE_PATH|NPM_CONFIG_PREFIX|T3CODE_[A-Z0-9_]+|T3_[A-Z0-9_]+)\b"""
)
LEGACY_GITHUB_OP_RE = re.compile(r"(?:/usr/local/bin/tavall-cloud-github-operation|tavall-cloud-github-runner-all\.jar)")

VENDOR_DUMP_IMPORT_RE = re.compile(
    r"(?:import\s+(?:com\.microsoft\.playwright|org\.bytedeco\.opencv|org\.opencv|org\.kohsuke\.github|net\.bramp\.ffmpeg)|(?:ffmpeg|ffprobe|playwright|remotion|hyperframes))"
)
PER_SYSTEM_LIFECYCLE_MAP_RE = re.compile(
    r"(?:ConcurrentHashMap|HashMap)\s*<\s*String\s*,\s*[A-Za-z0-9_]*(?:Feature|Module|System)\s*>"
)
WEB_FRONTEND_FORBIDDEN_RE = re.compile(
    r"(?:POST\s+/mcp/|/mcp/\{service\}|com\.stripe\.|com\.paypal\.|package\s+org\.tavall\.web\.frontend\.forge\b|SessionAuthenticationStrategy|MfaVerificationService|ProcessBuilder|Runtime\.getRuntime\(\)\.exec)"
)
DAO_EVASION_TYPE_RE = re.compile(r"^[A-Z][A-Za-z0-9_]*(?:Dao|DAO|DataAccessObject|RepositoryImpl|RepositoryAdapter|RepositoryStore)$")
MANAGED_COLLABORATOR_TYPE_RE = re.compile(
    r"\bI?[A-Z][A-Za-z0-9_]*(?:Service|Handler|Registry|Cache|Router|Orchestrator|Resolver|DataHandler|MetaDataHandler)\b"
)
STATIC_LOOKUP_METHOD_NAMES = frozenset({"getInstance", "instance", "globalInstance"})
JCA_FACTORY_RECEIVERS = frozenset({
    "MessageDigest", "SecretKeyFactory", "KeyFactory", "Cipher", "Mac", "Signature",
    "KeyPairGenerator", "KeyAgreement", "KeyStore", "CertificateFactory", "SecureRandom",
    "KeyGenerator", "DRBG", "PasswordHasher",
})
RAW_REGISTRY_CACHE_METHOD_NAMES = frozenset(
    {"put", "putAll", "putIfAbsent", "remove", "clear", "replace", "merge", "compute", "computeIfAbsent", "computeIfPresent"}
)
REGISTRY_CACHE_RECEIVER_RE = re.compile(r"(?i)(?:registry|cache)")
BACKING_MAP_MEMBER_RE = re.compile(r"(?i)(?:backing|raw|underlying|internal|delegate|shadow)[_-]?map")
CONSUMER_PERSISTENCE_BYPASS_RE = re.compile(
    r"\b(?:EntityManager|EntityManagerFactory|EntityTransaction|JdbcTemplate|EntityListeners)\b"
    r"|@(?:PersistenceContext|PrePersist|PostPersist|PreUpdate|PostUpdate|PreRemove|PostRemove|PostLoad)\b"
    r"|\bIPostgresJpaContext\b|\bdatabase\.jpa\(\)\s*\.\s*(?:read|write)\b"
    r"|^\s*import\s+(?:jakarta|javax)\.persistence\.|^\s*import\s+java\.sql\."
)
CONSUMER_COMPOSITION_OWNER_PATHS = ("tavall-di", "/dependency/", "bootstrap", "composition", "runtimebuilder")
VAGUE_PACKAGE_SEGMENTS = frozenset({"manager", "misc", "common", "util", "utils"})
PACKAGE_DECL_RE = re.compile(r"^\s*package\s+([A-Za-z_$][A-Za-z0-9_$.]*)\s*;", re.MULTILINE)
PLATFORM_UTIL_IMPORT_RE = re.compile(
    r"^\s*import\s+(?:org\.bukkit|org\.spigotmc|net\.md_5|com\.velocitypowered|net\.minecraft|io\.papermc"
    r"|org\.springframework|net\.dv8tion|com\.discord|org\.javacord|org\.telegram"
    r"|org\.tavall\.(?:minecraft|discord|paper|velocity|bukkit|hytale))\b"
)
PLATFORM_UTIL_NAME_PREFIXES = (
    "Bukkit", "Paper", "Velocity", "Minecraft", "Mc", "Spring", "Discord", "Slack",
    "Nukkit", "Sponge", "Fabric", "Forge", "NeoForge", "Purpur", "JDA", "Telegram", "Hytale",
)
DIRECT_THREAD_FACTORY_RE = re.compile(
    r"\b(?:Thread\.startVirtualThread|Thread\.ofVirtual|Thread\.ofPlatform"
    r"|Executors\.newVirtualThreadPerTaskExecutor|Executors\.newWorkStealingPool)\s*\("
)
HIDDEN_MUTATION_METHOD_RE = re.compile(
    r"\.\s*(?:put|save|saveAll|delete|deleteById|update|persist|merge|refresh|invalidate"
    r"|clear|remove|evict|notify|publish|dispatch|sendMessage|schedule|executeAtomic"
    r"|beginTransaction)\s*\("
)
ACCESSOR_METHOD_RE = re.compile(r"^(?:get|is|has|find|load|read)(?:[A-Z]|$)")
RAW_KEY_RECEIVER_RE = re.compile(r"(?i)(?:permission|message|i18n|locale|lang|translat|config|propert|descriptor|metadata|resolver|lookup)")
RAW_KEY_METHOD_NAMES = frozenset(
    {"has", "get", "resolve", "lookup", "checkPermission", "requirePermission",
     "hasPermission", "getString", "getMessage", "getTranslation", "translate", "permission", "message"}
)
DOTTED_KEY_LITERAL_RE = re.compile(r'^"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+"$')


def _gradle_subproject_declarations(snap: RepoSnapshot) -> list[tuple[str, str, int]]:
    settings_paths = [p for p in snap.files() if p.as_posix() in {"settings.gradle.kts", "settings.gradle"}]
    modules: list[tuple[str, str, int]] = []
    seen: set[str] = set()
    for sp in settings_paths:
        pf = snap.parse(sp)
        if not pf:
            continue
        for m in GRADLE_INCLUDE_RE.finditer(pf.text):
            mod = m.group(1).replace(":", "/")
            if mod in seen:
                continue
            seen.add(mod)
            line = pf.text[:m.start()].count("\n") + 1
            modules.append((mod, pf.posix, line))
    return modules


def _is_wrapper_path(posix: str) -> bool:
    low = posix.casefold()
    if any(seg in low for seg in (
        "/wrappers/", "tavall_lint/wrappers/", "tavall-gh/", "tavall-open-cv/",
        "tavall-ffmpeg/", "tavall-playwright/", "tavall-chromium/",
        "tavall-hyperframes/", "tavall-remotion/", "tavall-animotion/",
        "tavall-oxlint/", "tavall-ast-grep/", "tavall-ruff/", "tavall-shellcheck/",
        "tavall-yamllint/", "tavall-jdeps/", "tavall-markdownlint/",
        "tavall-t3/", "tavall-node/",
    )):
        return True
    parts = Path(posix).parts
    if parts and parts[0].startswith("tavall-") and any(
        k in parts[0] for k in ("-gh", "-ffmpeg", "-playwright", "-chromium", "-open-cv", "-remotion", "-hyperframes", "-animotion")
    ):
        return True
    return False


# ── A. Tavall Module Architecture ──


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
        raw_lines = pf.text.splitlines()
        first_line_index = next((index for index, text in enumerate(raw_lines) if text.strip()), 0)
        first_line = raw_lines[first_line_index].strip().upper() if raw_lines else ""
        first_line_number = first_line_index + 1
        tokens = [t.strip() for t in re.split(r"[/,;+]", first_line) if t.strip()]
        val = tokens[0] if tokens else ""
        if val in SECONDARY_ONLY_ROLES:
            findings.append(f"{pf.posix}:{first_line_number}: '{val}' is a secondary role; replace it with one primary type: RUNTIME, SYSTEM, FEATURE, APPLICATION, API, TOOLING, or TEST_SUITE")
        elif val not in CANONICAL_PRIMARY_TYPES:
            findings.append(f"{pf.posix}:{first_line_number}: replace unknown primary type '{first_line}' with one of: RUNTIME, SYSTEM, FEATURE, APPLICATION, API, TOOLING, TEST_SUITE")
        else:
            bad_sec = [t for t in tokens[1:] if t not in SECONDARY_ONLY_ROLES and t not in CANONICAL_PRIMARY_TYPES]
            if bad_sec:
                findings.append(f"{pf.posix}:{first_line_number}: replace unknown secondary role(s) {bad_sec} in '{first_line}' with a supported module role")
    for p in mod_readmes:
        pf = snap.parse(p)
        if not pf:
            continue
        m = MODULE_TYPE_README_RE.search(pf.text)
        if not m:
            continue
        val = m.group(1).upper()
        line = pf.text[:m.start(1)].count("\n") + 1
        if val in SECONDARY_ONLY_ROLES:
            findings.append(f"{pf.posix}:{line}: '{val}' is a secondary role; replace it with one primary type and keep '{val}' in the secondary-role field")
        elif val not in CANONICAL_PRIMARY_TYPES:
            findings.append(f"{pf.posix}:{line}: replace non-canonical primary type '{val}' with one of: RUNTIME, SYSTEM, FEATURE, APPLICATION, API, TOOLING, TEST_SUITE")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_six_identity_axes_readme(snap: RepoSnapshot) -> tuple[str, list[str]]:
    subprojects = _gradle_subproject_declarations(snap)
    if not subprojects:
        return "NOT_APPLICABLE", ["No Gradle subprojects declared in settings.gradle(.kts)"]
    tracked = {p.as_posix() for p in snap.files()}
    findings: list[str] = []
    for mod, settings_path, include_line in subprojects:
        readme_rel = f"{mod}/README.md"
        if readme_rel not in tracked:
            findings.append(f"{settings_path}:{include_line}: Gradle module '{mod}' is missing {readme_rel}; create it with the primary module type and runtime owner")
            continue
        pf = snap.parse(Path(readme_rel))
        if not pf:
            continue
        if not MODULE_TYPE_README_RE.search(pf.text):
            findings.append(f"{readme_rel}:1: add a `Primary Module Type: <type>` field using the module's actual role")
        if not RUNTIME_OWNER_README_RE.search(pf.text):
            findings.append(f"{readme_rel}:1: add `Runtime owner: Self`, the owning module name, or `None`")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_subproject_tavallci_and_progression(snap: RepoSnapshot) -> tuple[str, list[str]]:
    subprojects = _gradle_subproject_declarations(snap)
    if not subprojects:
        return "NOT_APPLICABLE", ["No Gradle subprojects declared in settings.gradle(.kts)"]
    tracked = {p.as_posix() for p in snap.files()}
    root_ci = ".tavallci/ci.yaml" in tracked
    root_ci_text = (snap.parse(Path(".tavallci/ci.yaml")).text if root_ci and snap.parse(Path(".tavallci/ci.yaml")) else "")
    findings: list[str] = []
    for mod, settings_path, include_line in subprojects:
        if f"{mod}/build.gradle.kts" not in tracked and f"{mod}/build.gradle" not in tracked:
            continue
        has_local_ci = f"{mod}/.tavallci/ci.yaml" in tracked
        mod_leaf = mod.split("/")[-1]
        in_root_ci = root_ci and (mod in root_ci_text or mod_leaf in root_ci_text)
        if not has_local_ci and not in_root_ci:
            findings.append(f"{settings_path}:{include_line}: module '{mod}' has no Tavall CI declaration; add `{mod}/.tavallci/ci.yaml` or declare this module in root `.tavallci/ci.yaml`")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_no_cyclic_gradle_dependencies(snap: RepoSnapshot) -> tuple[str, list[str]]:
    build_files = [
        p for p in snap.files()
        if p.name in {"build.gradle.kts", "build.gradle"} and len(p.parts) >= 2
    ]
    if not build_files:
        return "NOT_APPLICABLE", ["No subproject Gradle build files in repository"]
    graph: dict[str, list[tuple[str, str, int]]] = {}
    for bf in build_files:
        mod = ":".join(bf.parts[:-1])
        pf = snap.parse(bf)
        if not pf:
            continue
        deps = [
            (m.group(1), pf.posix, pf.text[:m.start()].count("\n") + 1)
            for m in GRADLE_PROJECT_DEP_RE.finditer(pf.text)
        ]
        graph[mod] = deps
    findings: list[str] = []
    visited: set[str] = set()
    stack: list[str] = []
    on_stack: set[str] = set()

    def dfs(node: str) -> None:
        visited.add(node)
        on_stack.add(node)
        stack.append(node)
        for nxt, path, line in graph.get(node, ()):
            if nxt not in graph:
                continue
            if nxt in on_stack:
                cycle = " -> ".join(stack[stack.index(nxt):] + [nxt])
                findings.append(f"{path}:{line}: project dependency from '{node}' to '{nxt}' closes cycle {cycle}; remove this edge or depend on a shared lower-level API")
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
        deps = [
            (m.group(1), pf.text[:m.start()].count("\n") + 1)
            for m in GRADLE_PROJECT_DEP_RE.finditer(pf.text)
        ]
        if mod.endswith("-api"):
            for dep, line in deps:
                if dep.endswith(("-runtime", "-app", "-system", "-feature", "-service", "-provider")):
                    findings.append(f"{pf.posix}:{line}: API module '{mod}' depends on implementation module ':{dep}'; remove this dependency and move the shared contract into the API")
        if not mod.endswith("-test-suite"):
            for dep, line in deps:
                if dep.endswith("-test-suite"):
                    findings.append(f"{pf.posix}:{line}: production module '{mod}' depends on TEST_SUITE module ':{dep}'; remove this test-only dependency")
        if "filesystem" in mod and (mod.endswith("-zfs") or mod.endswith("-nfs") or mod.endswith("-feature")):
            redis_dep = re.search(r"(?:io\.lettuce|redis\.clients|jedis|tavall-database)", pf.text, re.IGNORECASE)
            if redis_dep:
                line = pf.text[:redis_dep.start()].count("\n") + 1
                findings.append(f"{pf.posix}:{line}: filesystem module '{mod}' depends on Redis or tavall-database; remove that dependency and keep storage access within the filesystem module")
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
                findings.append(f"{pf.posix}:{lineno}: move auth/MFA, MCP transport, payment SDK, or duplicate Forge code to its owning module; keep this web frontend limited to presentation and delegation")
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
                findings.append(f"{pf.posix}:{lineno}: replace this direct third-party CLI call with the owning `tavall-<tool>` wrapper API")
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
            if line.lstrip().startswith(("//", "#")):
                continue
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
                findings.append(f"{pf.posix}:{line}: DependencyAccess declares {count} managed dependencies; move a cohesive responsibility behind one collaborator or split this class by responsibility")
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
        for lineno, source_line in enumerate(pf.text.splitlines(), 1):
            if source_line.lstrip().startswith("//"):
                continue
            if re.search(r"\bDependencyAccess\b|\bEntityManager\b|\bHttpClient\b", source_line):
                findings.append(f"{pf.posix}:{lineno}: remove dependency injection and DB/HTTP access from this builder; keep it limited to constructing the requested value")
                break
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
                findings.append(f"{pf.posix}:{lineno}: move persistence into the owning service and have this router call that service")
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
                    findings.append(f"{pf.posix}:{node_line(node)}: declare pure utility class '{cname}' final and remove instance state or overridable behavior")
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
        if not re.search(r"\b(?:CLICommand|ICLICommand)\b", pf.text):
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                if line.lstrip().startswith("//"):
                    continue
                if re.search(r"System\.exit\s*\(", line):
                    findings.append(f"{pf.posix}:{lineno}: implement the Tavall CLICommand or ICLICommand contract and let the CLI framework own process exit")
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
                    findings.append(f"{pf.posix}:{node_line(node)}: method '{mname}' is {length} lines; extract a cohesive responsibility into a named helper or collaborator, without splitting just to meet a line count")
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
                    findings.append(f"{pf.posix}:{node_line(node)}: type '{tname}' uses a persistence wrapper name; remove the DAO/repository wrapper and model persisted state with the Tavall Database entity API")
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
        mock_matches = list(re.finditer(r"(?:@Mock\b|\bMockito\.mock\s*\(|\bmock\s*\()", pf.text))
        mock_count = len(mock_matches)
        if mock_count >= 8 and not re.search(r"\b(?:Testcontainers|PostgreSQLContainer|GenericContainer|TavallDependency|DependencyBootstrap)\b", pf.text):
            line = pf.text[:mock_matches[0].start()].count("\n") + 1
            findings.append(f"{pf.posix}:{line}: test declares {mock_count} mocks without real runtime/container composition; exercise the real behavior and mock only external boundaries")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def _method_invocation_name_and_receiver(node, pf) -> tuple[str, str]:
    named = [ch for ch in node.children if ch.is_named]
    if named and named[-1].type == "argument_list":
        named = named[:-1]
    if not named:
        return "", ""
    name = node_text(named[-1], pf.raw)
    receiver = node_text(named[-2], pf.raw) if len(named) >= 2 else ""
    return name, receiver


def _field_access_member_name(node, pf) -> str:
    named = [ch for ch in node.children if ch.is_named]
    return node_text(named[-1], pf.raw) if named else ""


def check_java_consumer_no_static_managed_lookup(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if not any(k in p.as_posix().casefold() for k in CONSUMER_COMPOSITION_OWNER_PATHS)
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No consumer Java files outside DI/bootstrap infrastructure"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type == "method_invocation":
                name, receiver = _method_invocation_name_and_receiver(node, pf)
                receiver_head = receiver.rsplit(".", 1)[-1].strip()
                if (
                    name in STATIC_LOOKUP_METHOD_NAMES
                    and receiver_head[:1].isupper()
                    and receiver_head not in JCA_FACTORY_RECEIVERS
                ):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: static dependency lookup call '{receiver}.{name}()' is prohibited in a consumer; declare collaborators through DependencyAccess<...>"
                    )
            elif node.type == "field_declaration":
                mods_node = next((ch for ch in node.children if ch.type == "modifiers"), None)
                mods = node_text(mods_node, pf.raw) if mods_node is not None else ""
                if "static" not in mods.split():
                    continue
                type_node = node.child_by_field_name("type")
                if type_node is None:
                    continue
                type_text = node_text(type_node, pf.raw).strip()
                simple_type = re.match(r"[A-Za-z_$][A-Za-z0-9_$.]*", type_text)
                if simple_type and simple_type.group(0).rsplit(".", 1)[-1] == p.stem:
                    continue
                if MANAGED_COLLABORATOR_TYPE_RE.search(type_text):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: static managed collaborator field of type '{type_text.strip()}' is prohibited; bind dependencies through DependencyAccess<...> at composition time"
                    )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_consumer_no_raw_registry_cache_access(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if "tavall-registry" not in p.as_posix() and "tavall-cache" not in p.as_posix()
        and not p.stem.endswith(("Registry", "Cache"))
        and not any(k in p.as_posix().casefold() for k in CONSUMER_COMPOSITION_OWNER_PATHS)
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No consumer Java files outside Registry/Cache implementation owners"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type == "method_invocation":
                name, receiver = _method_invocation_name_and_receiver(node, pf)
                if BACKING_MAP_MEMBER_RE.search(name):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: backing-map accessor '{name}()' is prohibited; call domain lookup/registration methods on the Registry/Cache contract"
                    )
                elif name in RAW_REGISTRY_CACHE_METHOD_NAMES and REGISTRY_CACHE_RECEIVER_RE.search(receiver):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: raw backing-map mutation '{receiver}.{name}()' is prohibited; use the domain Registry/Cache operation instead"
                    )
            elif node.type == "field_access":
                if BACKING_MAP_MEMBER_RE.search(_field_access_member_name(node, pf)):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: backing-map member access is prohibited; call domain lookup/registration methods on the Registry/Cache contract"
                    )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_consumer_no_persistence_bypass(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if "tavall-database" not in p.as_posix() and "/persistence/" not in p.as_posix()
        and not any(k in p.as_posix().casefold() for k in CONSUMER_COMPOSITION_OWNER_PATHS)
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No consumer Java files outside persistence owners"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf:
            continue
        if "@Entity" in pf.text or "@MappedSuperclass" in pf.text or "@Embeddable" in pf.text or "@Configuration" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if CONSUMER_PERSISTENCE_BYPASS_RE.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: EntityManager/JPA callback/JDBC access is prohibited in an ordinary consumer; persist through the owning Tavall Database entity and repository contract"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_di_access_local_capture(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if not any(k in p.as_posix().casefold() for k in CONSUMER_COMPOSITION_OWNER_PATHS)
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No consumer Java files outside DI/bootstrap infrastructure"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type != "method_invocation":
                continue
            name, receiver = _method_invocation_name_and_receiver(node, pf)
            receiver_head = receiver.rsplit(".", 1)[-1].strip()
            if (
                name == "getInstance"
                and receiver_head not in JCA_FACTORY_RECEIVERS
                and node.parent is not None
                and node.parent.type == "variable_declarator"
            ):
                findings.append(
                    f"{pf.posix}:{node_line(node)}: do not assign getInstance() to a local or field variable; call getInstance().namedCapability() directly or use a named private dependency getter"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_concurrency_no_direct_thread_factory(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if not any(k in p.as_posix() for k in ("tavall-concurrency", "/concurrent/", "/concurrency/"))
        and p.stem != "AsyncTask"
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No production Java files outside Tavall concurrency infrastructure"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if DIRECT_THREAD_FACTORY_RE.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: direct thread factory creation bypasses Tavall concurrency ownership; submit work through the canonical concurrency/AsyncTask abstraction"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_package_no_vague_segments(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.java_files(main_only=True)
    if not files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        m = PACKAGE_DECL_RE.search(pf.text)
        if not m:
            continue
        segments = set(m.group(1).split("."))
        vague = sorted(segments & VAGUE_PACKAGE_SEGMENTS)
        if vague:
            findings.append(
                f"{pf.posix}:1: package '{m.group(1)}' uses prohibited vague segment(s) {', '.join(vague)}; name packages by owning domain and purpose"
            )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_util_class_no_platform_imports(snap: RepoSnapshot) -> tuple[str, list[str]]:
    java_files = [
        p for p in snap.java_files(main_only=True)
        if p.stem.endswith(("Util", "Utils")) and not p.stem.startswith(PLATFORM_UTIL_NAME_PREFIXES)
    ]
    if not java_files:
        return "NOT_APPLICABLE", ["No pure *Util/*Utils Java classes in repository"]
    findings: list[str] = []
    for p in java_files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("import ") and PLATFORM_UTIL_IMPORT_RE.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: pure utility class imports a platform API; keep platform adaptation in a clearly platform-named type or move the behavior to the owning platform module"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_hidden_side_effect_read_methods(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.java_files(main_only=True)
    if not files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type != "method_declaration":
                continue
            name_node = node.child_by_field_name("name")
            if name_node is None:
                continue
            mname = node_text(name_node, pf.raw)
            if not ACCESSOR_METHOD_RE.match(mname):
                continue
            body = node.child_by_field_name("body")
            if body is None:
                continue
            if HIDDEN_MUTATION_METHOD_RE.search(node_text(body, pf.raw)):
                findings.append(
                    f"{pf.posix}:{node_line(node)}: accessor-style method '{mname}' performs collaborator mutation; give the side effect an explicit action name and owner"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_raw_string_keys(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.java_files(main_only=True)
    if not files:
        return "NOT_APPLICABLE", ["No production Java files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p, "java")
        if not pf or pf.tree is None:
            continue
        for node in walk_nodes(pf.tree.root_node):
            if node.type != "method_invocation":
                continue
            name, receiver = _method_invocation_name_and_receiver(node, pf)
            if not RAW_KEY_RECEIVER_RE.search(receiver) or name not in RAW_KEY_METHOD_NAMES:
                continue
            args = next((ch for ch in node.children if ch.type == "argument_list"), None)
            if args is None:
                continue
            for arg in args.children:
                if arg.type == "string_literal" and DOTTED_KEY_LITERAL_RE.match(node_text(arg, pf.raw).strip()):
                    findings.append(
                        f"{pf.posix}:{node_line(node)}: raw string key literal passed to '{receiver + '.' if receiver else ''}{name}()'; use a typed key/enum constant so the compiler rejects category mistakes"
                    )
                    break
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
    "java-consumer-no-static-lookup": check_java_consumer_no_static_managed_lookup,
    "java-consumer-no-raw-registry-cache": check_java_consumer_no_raw_registry_cache_access,
    "java-consumer-no-persistence-bypass": check_java_consumer_no_persistence_bypass,
    "java-di-no-access-local-capture": check_java_no_di_access_local_capture,
    "java-concurrency-no-thread-factory": check_java_concurrency_no_direct_thread_factory,
    "java-package-no-vague-segments": check_java_package_no_vague_segments,
    "java-util-no-platform-imports": check_java_util_class_no_platform_imports,
    "java-no-hidden-side-effect-accessor": check_java_no_hidden_side_effect_read_methods,
    "java-no-raw-string-keys": check_java_no_raw_string_keys,
}
