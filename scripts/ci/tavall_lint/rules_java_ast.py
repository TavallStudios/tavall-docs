"""Tree-sitter Java AST rules covering Tavall Java code architecture, DI, routes, DB, concurrency, and tests."""
from __future__ import annotations

from pathlib import Path
import re

from tavall_lint.ast_helpers import RepoSnapshot, get_ts_parser, node_line, node_text, walk_nodes

OWNED_VENDOR_BINARIES: dict[str, str] = {
    "ffmpeg": "tavall-ffmpeg",
    "ffprobe": "tavall-ffmpeg",
    "playwright": "tavall-playwright",
    "chromium": "tavall-chromium",
    "remotion": "tavall-remotion",
}
OWNED_VENDOR_IMPORTS: tuple[tuple[str, str], ...] = (
    ("org.opencv.", "tavall-open-cv"),
    ("org.bytedeco.opencv.", "tavall-open-cv"),
    ("com.microsoft.playwright.", "tavall-playwright"),
    ("net.bramp.ffmpeg.", "tavall-ffmpeg"),
)
NUMBERED_VAR_RE = re.compile(r"^(?:tmp|val|var|item|res|result|data|obj|str|num|arg|param|foo|bar|[a-z])[0-9]+$")
VAGUE_METHOD_RE = re.compile(r"^(?:doThing|doStuff|processData|handleStuff|runThing|executeThing|doWork)$")
MUTABLE_COLLECTION_TYPES = frozenset({"HashMap", "ConcurrentHashMap", "LinkedHashMap", "TreeMap", "ArrayList", "HashSet", "LinkedHashSet"})
MUTABLE_MAP_TYPES = frozenset({"HashMap", "ConcurrentHashMap", "LinkedHashMap", "TreeMap"})
INFRA_COLLECTION_OWNERS = ("tavall-registry", "tavall-di", "tavall-cache", "tavall-database", "tavall-eventbus", "tavall-concurrency", "tavall-custom-enum")
SPRING_MAPPING_LITERAL = re.compile(
    r"""@(?:Get|Post|Put|Patch|Delete|Request)Mapping\s*\(\s*(?:(?:value|path)\s*=\s*)?["']([^"']*)["']"""
)
JAVA_PROCESS_EXEC = re.compile(
    r"""(?:new\s+ProcessBuilder\s*\(|Runtime\.getRuntime\(\)\.exec\s*\()[^;\n"']{0,120}["']([^"']+)["']"""
)
JAVA_RAW_DB_BYPASS = re.compile(r"\b(?:DriverManager\.getConnection|Persistence\.createEntityManagerFactory)\s*\(")
JAVA_PRINT_STACK_TRACE = re.compile(r"\.printStackTrace\s*\(\s*\)")
JAVA_RAW_REDIS_CLIENT = re.compile(r"\b(?:RedisClient\.create|new\s+Jedis(?:Pool)?\s*\(|StatefulRedisConnection)\b")
JAVA_FS_REDIS_IMPORT = re.compile(r"^\s*import\s+(?:io\.lettuce|redis\.clients|org\.tavall\.database\.redis)\.", re.MULTILINE)
JAVA_RAW_THREAD_POOL = re.compile(r"\b(?:new\s+Thread\s*\(|Executors\.new(?:Fixed|Cached|Single|Scheduled)Thread(?:Pool|Executor)\s*\(|new\s+Timer\s*\()")
JAVA_NETWORKING_FORBIDDEN_IMPORT = re.compile(r"^\s*import\s+(?:org\.tavall\.cloud\.node|org\.bukkit|net\.minecraft)\.", re.MULTILINE)
JAVA_STATIC_REGISTRY = re.compile(r"\bstatic\s+(?:final\s+)?I[A-Za-z0-9_]*Registry\b")
ENTITY_FORBIDDEN_IMPORTS = ("org.bukkit.", "net.minecraft.", "org.springframework.web.", "net.dv8tion.jda.", "org.tavall.cache.")


def _require_java_ast(snap: RepoSnapshot, *, main_only: bool = True, test_only: bool = False):
    files = snap.java_files(main_only=main_only, test_only=test_only)
    if not files:
        return None, ("NOT_APPLICABLE", ["No matching Java files in repository"])
    if get_ts_parser("java") is None:
        return None, ("INCOMPLETE", ["Java files exist but tree-sitter Java parser is unavailable"])
    parsed = [pf for p in files if (pf := snap.parse(p, "java")) is not None and pf.tree is not None]
    if not parsed:
        return None, ("INCOMPLETE", ["Java files could not be parsed"])
    return parsed, None


def _modifiers_text(node, raw: bytes) -> str:
    for ch in node.children:
        if ch.type == "modifiers":
            return node_text(ch, raw)
    return ""


def _decl_name(node, raw: bytes) -> str:
    name_node = node.child_by_field_name("name")
    return node_text(name_node, raw) if name_node else ""


def check_java_no_repository_or_store(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type in {"class_declaration", "interface_declaration", "record_declaration"}:
                name = _decl_name(n, pf.raw)
                if re.search(r"(?:Repository|Store)$", name) and "ArtifactStore" not in name and "KeyStore" not in name:
                    findings.append(f"{pf.posix}:{node_line(n)}: type {name!r} uses prohibited Repository/Store naming")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_manager_or_junk_util(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type in {"class_declaration", "interface_declaration"}:
                name = _decl_name(n, pf.raw)
                if name.endswith("Manager") and name != "EntityManager" and "InferenceManager" not in name:
                    findings.append(f"{pf.posix}:{node_line(n)}: type {name!r} uses prohibited *Manager role name; use Service/Handler/Orchestrator/Registry")
                if name in {"PlayerUtil", "BukkitUtil", "CoreUtil", "CommonUtil"}:
                    findings.append(f"{pf.posix}:{node_line(n)}: junk-drawer utility type {name!r} is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_non_static_inner_classes(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "class_declaration" and n.parent and n.parent.type == "class_body":
                mods = _modifiers_text(n, pf.raw)
                if "static" not in mods.split():
                    findings.append(f"{pf.posix}:{node_line(n)}: non-static inner class {_decl_name(n, pf.raw)!r} is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_empty_marker_interfaces(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "interface_declaration":
                continue
            has_extends = any(ch.type == "extends_interfaces" for ch in n.children)
            body = n.child_by_field_name("body")
            if has_extends or body is None:
                continue
            members = [ch for ch in body.children if ch.type not in {"{", "}", "line_comment", "block_comment"}]
            if not members:
                findings.append(f"{pf.posix}:{node_line(n)}: empty marker interface {_decl_name(n, pf.raw)!r} without contract members")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_var_locals(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "local_variable_declaration":
                t = n.child_by_field_name("type")
                if t is not None and node_text(t, pf.raw).strip() == "var":
                    findings.append(f"{pf.posix}:{node_line(n)}: explicit Java type required instead of 'var'")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_numbered_vars(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "local_variable_declaration":
                for ch in walk_nodes(n):
                    if ch.type == "variable_declarator":
                        vname = _decl_name(ch, pf.raw)
                        if NUMBERED_VAR_RE.fullmatch(vname):
                            findings.append(f"{pf.posix}:{node_line(ch)}: numbered local variable {vname!r} lacks domain name")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_vague_methods(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "method_declaration":
                name = _decl_name(n, pf.raw)
                if VAGUE_METHOD_RE.fullmatch(name):
                    findings.append(f"{pf.posix}:{node_line(n)}: vague method name {name!r}; use get/load/build/resolve/save/refresh/send")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_forwarding_only_methods(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "Adapter" in pf.relative.stem or "Proxy" in pf.relative.stem:
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "method_declaration":
                continue
            mods = _modifiers_text(n, pf.raw)
            if "public" not in mods.split() or "@Override" in mods:
                continue
            body = n.child_by_field_name("body")
            if body is None:
                continue
            stmts = [ch for ch in body.children if ch.type not in {"{", "}", "line_comment", "block_comment"}]
            if len(stmts) == 1 and stmts[0].type == "return_statement":
                mname = _decl_name(n, pf.raw)
                stmt_txt = node_text(stmts[0], pf.raw)
                if re.search(rf"return\s+[a-z][A-Za-z0-9_]*\.{re.escape(mname)}\s*\(", stmt_txt):
                    findings.append(f"{pf.posix}:{node_line(n)}: public method {mname!r} is a forwarding-only wrapper")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_mutable_static_state(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(owner in pf.posix for owner in INFRA_COLLECTION_OWNERS):
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "field_declaration":
                continue
            mods = _modifiers_text(n, pf.raw)
            tokens = set(mods.split())
            if "static" not in tokens:
                continue
            if "final" not in tokens:
                findings.append(f"{pf.posix}:{node_line(n)}: mutable non-final static field is prohibited")
            else:
                txt = node_text(n, pf.raw)
                if any(f"new {col}" in txt for col in MUTABLE_COLLECTION_TYPES):
                    findings.append(f"{pf.posix}:{node_line(n)}: static mutable collection field is prohibited outside infrastructure owners")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_app_owned_mutable_maps(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(owner in pf.posix for owner in INFRA_COLLECTION_OWNERS):
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "field_declaration":
                continue
            txt = node_text(n, pf.raw)
            if any(f"new {m}" in txt for m in MUTABLE_MAP_TYPES):
                findings.append(f"{pf.posix}:{node_line(n)}: app-owned mutable map field is prohibited; use Registry/Cache/Database or typed in-flight state")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_static_service_locator(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-di" in pf.posix:
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "method_declaration":
                mods = _modifiers_text(n, pf.raw)
                name = _decl_name(n, pf.raw)
                if "static" in mods.split() and name in {"getInstance", "instance", "globalInstance"}:
                    findings.append(f"{pf.posix}:{node_line(n)}: static service locator {name}() is prohibited; bind dependencies via TIDI")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_managed_constructor_injection(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "DependencyAccess" not in pf.text or "tavall-di" in pf.posix:
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "class_declaration":
                continue
            header = node_text(n, pf.raw).split("{", 1)[0]
            if "DependencyAccess" not in header:
                continue
            body = n.child_by_field_name("body")
            if body is None:
                continue
            for ch in body.children:
                if ch.type != "constructor_declaration":
                    continue
                params = ch.child_by_field_name("parameters")
                if params is None:
                    continue
                for p in params.children:
                    if p.type == "formal_parameter":
                        ptype = node_text(p.child_by_field_name("type"), pf.raw) if p.child_by_field_name("type") else ""
                        if re.fullmatch(r"I[A-Z][A-Za-z0-9_]*(?:Service|Handler|Registry|Database|Cache|Router|Resolver|Orchestrator)", ptype):
                            findings.append(f"{pf.posix}:{node_line(ch)}: TIDI DependencyAccess class injects managed dependency {ptype!r} via constructor")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_tidi_provided_dependency(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    matched = [pf for pf in parsed if "@ProvidedDependency" in pf.text]
    if not matched:
        return "NOT_APPLICABLE", ["No @ProvidedDependency declarations in repository"]
    findings: list[str] = []
    for pf in matched:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "class_declaration":
                continue
            mods = _modifiers_text(n, pf.raw)
            if "@ProvidedDependency" not in mods:
                continue
            header = node_text(n, pf.raw).split("{", 1)[0]
            if "IDependencyFactory" in header and re.search(r"IDependencyFactory\s*<\s*Map\b", header):
                findings.append(f"{pf.posix}:{node_line(n)}: @ProvidedDependency factory must return typed capability, not raw Map")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_custom_enum(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    custom = [pf for pf in parsed if "extends CustomEnum" in pf.text]
    if not custom:
        return "NOT_APPLICABLE", ["No CustomEnum subclasses in repository"]
    findings: list[str] = []
    for pf in custom:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "class_declaration":
                continue
            header = node_text(n, pf.raw).split("{", 1)[0]
            if "extends CustomEnum" not in header:
                continue
            cls_name = _decl_name(n, pf.raw)
            body = n.child_by_field_name("body")
            if body is None:
                continue
            for ch in body.children:
                if ch.type == "constructor_declaration" and "public" in _modifiers_text(ch, pf.raw).split():
                    findings.append(f"{pf.posix}:{node_line(ch)}: CustomEnum subclass {cls_name} must not declare a public constructor")
                if ch.type == "method_declaration":
                    mods = _modifiers_text(ch, pf.raw).split()
                    if "static" in mods and _decl_name(ch, pf.raw) in {"valueOf", "values"}:
                        findings.append(f"{pf.posix}:{node_line(ch)}: CustomEnum subclass {cls_name} must not add redundant static valueOf/values forwarder")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_registry_singleton(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-registry" in pf.posix:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if JAVA_STATIC_REGISTRY.search(line.split("//", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: static IRegistry singleton field is prohibited; bind via TIDI generation lifecycle")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_cli_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    cli_files = [pf for pf in parsed if "cli" in pf.posix.casefold() and ("CLICommand" in pf.text or "ICLIBootstrap" in pf.text)]
    if not cli_files:
        return "NOT_APPLICABLE", ["No Java CLICommand/ICLIBootstrap modules in repository"]
    findings: list[str] = []
    for pf in cli_files:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "System.exit(" in code and "Application.java" not in pf.posix and "Main.java" not in pf.posix:
                findings.append(f"{pf.posix}:{lineno}: CLICommand must return typed outcome rather than calling System.exit()")
            if re.search(r"""ProcessBuilder\s*\([^)]*["']tavall["']""", code):
                findings.append(f"{pf.posix}:{lineno}: subprocess CLI-to-CLI invocation of 'tavall' is prohibited; use direct typed Java")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_routes(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    route_files = [pf for pf in parsed if pf.relative.name == "Routes.java"]
    ctrl_files = [pf for pf in parsed if SPRING_MAPPING_LITERAL.search(pf.text) or "@RestController" in pf.text or "@Controller" in pf.text]
    if not route_files and not ctrl_files:
        return "NOT_APPLICABLE", ["No Java Routes.java or Spring controller files in repository"]
    findings: list[str] = []
    route_modules = {pf.relative.parts[0] if len(pf.relative.parts) > 1 else "" for pf in route_files}
    for pf in route_files:
        seen_paths: dict[str, str] = {}
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "field_declaration":
                continue
            mods = set(_modifiers_text(n, pf.raw).split())
            if "final" not in mods:
                findings.append(f"{pf.posix}:{node_line(n)}: Routes.java namespace must not declare mutable state")
            txt = node_text(n, pf.raw)
            m = re.search(r"""String\s+([A-Z0-9_]+)\s*=\s*"([^"]*)"\s*;""", txt)
            if not m:
                continue
            name, val = m.group(1), m.group(2)
            if not val or not val.startswith("/"):
                findings.append(f"{pf.posix}:{node_line(n)}: route constant {name} must start with '/' (got {val!r})")
            if "//" in val:
                findings.append(f"{pf.posix}:{node_line(n)}: route constant {name} contains malformed double slash {val!r}")
            if val in seen_paths:
                findings.append(f"{pf.posix}:{node_line(n)}: duplicate route literal {val!r} in {name} and {seen_paths[val]}")
            else:
                seen_paths[val] = name
    for pf in ctrl_files:
        mod = pf.relative.parts[0] if len(pf.relative.parts) > 1 else ""
        for match in SPRING_MAPPING_LITERAL.finditer(pf.text):
            val = match.group(1)
            if "//" in val:
                findings.append(f"{pf.posix}: malformed double-slash route mapping {val!r}")
            if mod in route_modules and pf.relative.name != "Routes.java":
                findings.append(f"{pf.posix}: inline string route {val!r} in @*Mapping; reference canonical Routes.java constant")
        if ("@RestController" in pf.text or "@Controller" in pf.text) and ("EntityManager" in pf.text or ".executeAtomic(" in pf.text):
            findings.append(f"{pf.posix}: controller must delegate persistence/transactions rather than accessing EntityManager/executeAtomic directly")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_vendor_boundaries(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for match in JAVA_PROCESS_EXEC.finditer(pf.text):
            cmd = Path(match.group(1)).name.casefold()
            owner = OWNED_VENDOR_BINARIES.get(cmd)
            if owner and owner not in pf.posix:
                findings.append(f"{pf.posix}: direct subprocess invocation of {cmd!r} bypasses canonical owner module {owner}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_vendor_imports(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped.startswith("import "):
                continue
            for pkg, owner in OWNED_VENDOR_IMPORTS:
                if pkg in stripped and owner not in pf.posix:
                    findings.append(f"{pf.posix}:{lineno}: direct vendor import {pkg}* bypasses canonical owner {owner}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_db_logging(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        is_db_owner = "tavall-database" in pf.posix
        is_entity = "@Entity" in pf.text
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if not is_db_owner and JAVA_RAW_DB_BYPASS.search(code):
                findings.append(f"{pf.posix}:{lineno}: raw JDBC/EntityManager factory bypass outside tavall-database owner")
            if JAVA_PRINT_STACK_TRACE.search(code):
                findings.append(f"{pf.posix}:{lineno}: printStackTrace() is prohibited; log once via canonical Log")
            if is_entity and line.strip().startswith("import "):
                for bad_pkg in ENTITY_FORBIDDEN_IMPORTS:
                    if bad_pkg in line:
                        findings.append(f"{pf.posix}:{lineno}: @Entity class must not import {bad_pkg}*")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_redis_fs_boundaries(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-filesystem" in pf.posix and JAVA_FS_REDIS_IMPORT.search(pf.text):
            findings.append(f"{pf.posix}: tavall-filesystem must remain Redis-free")
        if "tavall-database-redis" not in pf.posix and "tavall-database" not in pf.posix:
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                if JAVA_RAW_REDIS_CLIENT.search(line.split("//", 1)[0]):
                    findings.append(f"{pf.posix}:{lineno}: raw Redis client instantiation outside tavall-database-redis owner")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_concurrency(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "tavall-concurrency" in pf.posix:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if JAVA_RAW_THREAD_POOL.search(line.split("//", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: raw Thread/Executors/Timer creation bypasses tavall-concurrency")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_networking_boundaries(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.java_files(main_only=True)
        if "tavall-networking" in p.as_posix() and "cloud-networking" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No generic tavall-networking Java sources in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if pf and JAVA_NETWORKING_FORBIDDEN_IMPORT.search(pf.text):
            findings.append(f"{pf.posix}: generic tavall-networking must not import Cloud Node or Minecraft gameplay APIs")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_behavioral_test_hygiene(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap, main_only=False, test_only=True)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "com.tngtech.archunit" in code:
                findings.append(f"{pf.posix}:{lineno}: suspended ArchUnit import is prohibited")
            if ".setAccessible(true)" in code and "tavall-di" not in pf.posix:
                findings.append(f"{pf.posix}:{lineno}: reflective setAccessible(true) in test bypasses behavioral contract")
            if re.search(r"@Disabled\s*(?:\(\s*\))?$", code.strip()):
                findings.append(f"{pf.posix}:{lineno}: @Disabled test requires explicit reason")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_native_interop_safety(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _require_java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "sun.misc.Unsafe" in code:
                findings.append(f"{pf.posix}:{lineno}: sun.misc.Unsafe is prohibited; prefer FFM (java.lang.foreign)")
        if "tavall-native" not in pf.posix and "Native Boundary:" not in pf.text:
            for n in walk_nodes(pf.tree.root_node):
                if n.type == "method_declaration" and "native" in _modifiers_text(n, pf.raw).split():
                    findings.append(f"{pf.posix}:{node_line(n)}: JNI native method requires owning native module or '// Native Boundary:' justification")
    return ("FINDINGS", findings) if findings else ("PASS", [])


JAVA_AST_ENGINES = {
    "java-no-repository-store": check_java_no_repository_or_store,
    "java-no-manager-junk-util": check_java_no_manager_or_junk_util,
    "java-no-non-static-inner": check_java_no_non_static_inner_classes,
    "java-no-empty-marker": check_java_no_empty_marker_interfaces,
    "java-no-var-locals": check_java_no_var_locals,
    "java-no-numbered-vars": check_java_no_numbered_vars,
    "java-no-vague-methods": check_java_no_vague_methods,
    "java-no-forwarding-methods": check_java_no_forwarding_only_methods,
    "java-no-mutable-static": check_java_no_mutable_static_state,
    "java-no-app-mutable-maps": check_java_no_app_owned_mutable_maps,
    "java-no-static-locator": check_java_no_static_service_locator,
    "java-no-managed-ctor-di": check_java_no_managed_constructor_injection,
    "java-tidi-provided-dep": check_java_tidi_provided_dependency,
    "java-custom-enum": check_java_custom_enum,
    "java-registry-singleton": check_java_registry_singleton,
    "java-cli-contract": check_java_cli_contract,
    "java-routes": check_java_routes,
    "java-vendor-boundaries": check_java_vendor_boundaries,
    "java-vendor-imports": check_java_vendor_imports,
    "java-db-logging": check_java_db_logging,
    "java-redis-fs-boundaries": check_java_redis_fs_boundaries,
    "java-concurrency": check_java_concurrency,
    "java-networking-boundaries": check_java_networking_boundaries,
    "java-test-hygiene": check_java_behavioral_test_hygiene,
    "java-native-interop": check_java_native_interop_safety,
}
