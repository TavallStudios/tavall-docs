"""Pack 2: Notion-sole-authority rule + 50 granular sub-bullet rules across Docs, Java AST, Ops, Security, Commerce, Browser, AI, Workflows, Inference, and Git."""
from __future__ import annotations

import json
import re

from tavall_lint.ast_helpers import RepoSnapshot, get_ts_parser, node_line, node_text, walk_nodes
from verify_docs import markdown_without_fenced_code, parse_routing

NOTION_OVERRIDDEN_BY_GH_RE = re.compile(
    r"\b(?:github\s+(?:is|remains)\s+the\s+(?:sole|primary|canonical)\s+doc(?:umentation)?\s+authority|tavall-docs\s+overrides\s+notion|bidirectional\s+doc(?:umentation)?\s+sync\s+is\s+(?:enabled|required|active))\b",
    re.IGNORECASE,
)
ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
GENERIC_PKG_RE = re.compile(r"^\s*package\s+[a-z0-9_.]+\.(?:core\.utils?|common\.utils?|misc)\s*;", re.MULTILINE)
DECORATIVE_FACTORY_RE = re.compile(r"(?:ServiceFactory|^GenericCrud|^BaseCrud|^AbstractCrud)")
NESTED_GETTERS_RE = re.compile(r"\.get[A-Z][A-Za-z0-9_]*\(\)\s*\.get[A-Z][A-Za-z0-9_]*\(\)\s*\.get[A-Z][A-Za-z0-9_]*\(\)\s*\.get[A-Z][A-Za-z0-9_]*\(\)")
MAGIC_TIMEOUT_RE = re.compile(r"\.(?:orTimeout|await|get)\s*\(\s*[1-9][0-9]{3,}\s*,\s*TimeUnit\.")
RAW_COLLECTION_FIELD_RE = re.compile(r"\b(?:private|protected|public)\s+(?:final\s+)?(?:List|Map|Set)\s+[a-z][A-Za-z0-9_]*\s*[;=]")
MUTABLE_RETURN_RE = re.compile(r"\bpublic\s+(?:HashMap|ConcurrentHashMap|ArrayList|HashSet)\s*<")
HARDCODED_JWT_HMAC_RE = re.compile(r"""(?:jwtSecret|hmacSecret|signingKey|JWT_SECRET|HMAC_SECRET)\s*[:=]\s*["'][A-Za-z0-9+/=_-]{12,}["']""")
EMAIL_AUTH_GRANT_RE = re.compile(r"""email\.(?:endsWith|equalsIgnoreCase)\s*\(\s*["']@?[^"']+["']\s*\)""")
OPEN_REDIRECT_RE = re.compile(r"""["']redirect:["']\s*\+\s*(?:request\.getParameter|param|next|returnUrl)""")
UNSAFE_DOM_RE = re.compile(r"\.(?:innerHTML|outerHTML)\s*=|\bdocument\.write\s*\(|dangerouslySetInnerHTML")
FORCE_PUSH_MAIN_RE = re.compile(r"\bgit\s+push\b[^\n]*(?:--force|-f)\b[^\n]*\b(?:main|master)\b")
CHMOD_SECRET_RE = re.compile(r"\bchmod\s+(?:777|666|644|a\+r|o\+r)\b[^\n]*(?:\.key|\.pem|\.secret|credentials|id_rsa)")
DDL_AUTO_MUTATE_RE = re.compile(r"ddl-auto\s*[:=]\s*(?:update|create|create-drop)\b", re.IGNORECASE)
DOCKER_LATEST_RE = re.compile(r"^\s*(?:FROM|image:)\s+[a-z0-9._/-]+:latest\b", re.IGNORECASE | re.MULTILINE)
AGE_ONLY_DELETE_RE = re.compile(r"\bfind\b[^\n]*(?:artifact|release|backup)[^\n]*-mtime[^\n]*-delete")


def _java_ast(snap: RepoSnapshot):
    files = snap.java_files(main_only=True)
    if not files:
        return None, ("NOT_APPLICABLE", ["No Java src/main/java files in repository"])
    if get_ts_parser("java") is None:
        return None, ("INCOMPLETE", ["Java files exist but tree-sitter Java parser is unavailable"])
    parsed = [pf for p in files if (pf := snap.parse(p, "java")) is not None and pf.tree is not None]
    return parsed, None


def _mods(node, raw: bytes) -> str:
    for ch in node.children:
        if ch.type == "modifiers":
            return node_text(ch, raw)
    return ""


def _name(node, raw: bytes) -> str:
    n = node.child_by_field_name("name")
    return node_text(n, raw) if n else ""


# === Group 1: Notion Sole Authority & Documentation Sub-Bullets (8) ===

def check_notion_sole_authority_github_backup(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() in {".md", ".py", ".sh", ".yaml", ".yml", ".json"}
        and "archive" not in {part.casefold() for part in p.parts}
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No active docs or configs in repository"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        text = markdown_without_fenced_code(pf.text) if p.suffix == ".md" else pf.text
        for lineno, line in enumerate(text.splitlines(), 1):
            low = line.casefold()
            if any(w in low for w in ("superseded", "historical", "not ", "never", "prohibited", "retired", "formerly")):
                continue
            if NOTION_OVERRIDDEN_BY_GH_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: Notion is sole authored documentation authority; tavall-docs/GitHub is backup only")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_no_double_lifecycle_suffix(snap: RepoSnapshot) -> tuple[str, list[str]]:
    md_docs = [p for p in snap.files() if p.parts[:1] == ("docs",) and p.suffix == ".md"]
    if not md_docs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.md files"]
    findings: list[str] = []
    for p in md_docs:
        stem = p.stem
        if ("FINAL_DRAFT" in stem and stem.endswith("_FINAL")) or stem.endswith("_TYPE"):
            findings.append(f"{p.as_posix()}: contradictory lifecycle suffix or non-canonical _TYPE filename")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_no_walls_of_text(snap: RepoSnapshot) -> tuple[str, list[str]]:
    docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and "archive" not in {part.casefold() for part in p.parts}
        and "progression" not in {part.casefold() for part in p.parts}
        and "TAVALL_DESCRIPTOR_INVENTORY" not in p.name
    ]
    if not docs:
        return "NOT_APPLICABLE", ["No active docs/**/*.md files"]
    findings: list[str] = []
    for p in docs:
        pf = snap.parse(p)
        if not pf:
            continue
        text = markdown_without_fenced_code(pf.text)
        para_len = 0
        para_start = 1
        for lineno, line in enumerate(text.splitlines(), 1):
            s = line.strip()
            if not s or s.startswith(("#", "-", "*", "|", ">", "<")) or re.match(r"^\d+\.\s", s):
                if para_len > 1400:
                    findings.append(f"{pf.posix}:{para_start}: wall-of-text paragraph ({para_len} chars > 1400); split into short sections or bullets")
                para_len = 0
                para_start = lineno + 1
            else:
                if para_len == 0:
                    para_start = lineno
                para_len += len(s) + 1
        if para_len > 1400:
            findings.append(f"{pf.posix}:{para_start}: wall-of-text paragraph ({para_len} chars > 1400); split into short sections or bullets")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_progression_evidence_required(snap: RepoSnapshot) -> tuple[str, list[str]]:
    progs = [p for p in snap.files() if p.parts[:1] == ("docs",) and p.suffix == ".md" and p.stem.endswith("_PROGRESSION") and "TEMPLATE" not in p.stem]
    if not progs:
        return "NOT_APPLICABLE", ["No *_PROGRESSION.md documents under docs/"]
    findings: list[str] = []
    for p in progs:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(markdown_without_fenced_code(pf.text).splitlines(), 1):
            if re.search(r"\bStatus:\s*DEPLOYED\b", line) and not re.search(r"(?:#\d+|[0-9a-f]{7,40}|https?://|evidence|receipt)", line, re.IGNORECASE):
                findings.append(f"{pf.posix}:{lineno}: PROGRESSION claims Status: DEPLOYED without commit SHA, PR, or evidence link")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_update_state_collapsed(snap: RepoSnapshot) -> tuple[str, list[str]]:
    docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and p.stem.endswith(("_DESIGN", "_TECHNICAL")) and "TEMPLATE" not in p.stem
    ]
    if not docs:
        return "NOT_APPLICABLE", ["No *_DESIGN.md or *_TECHNICAL.md docs"]
    findings: list[str] = []
    for p in docs:
        pf = snap.parse(p)
        if not pf:
            continue
        if "Documentation Update State" in pf.text and "<details>" not in pf.text and "<toggle>" not in pf.text and "## Documentation Update State" not in pf.text:
            findings.append(f"{pf.posix}: Documentation Update State should use a collapsed <details> block or canonical section")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_routing_coverage(snap: RepoSnapshot) -> tuple[str, list[str]]:
    routing = snap.root / "docs/quality/DOCUMENT_ROUTING.yml"
    if not routing.is_file():
        return "NOT_APPLICABLE", ["No docs/quality/DOCUMENT_ROUTING.yml in repository"]
    _routes, documents, _matching = parse_routing(routing)
    routed = {doc for docs_list in documents.values() for doc in docs_list}
    findings: list[str] = []
    for doc_path in sorted(routed):
        if not (snap.root / doc_path).is_file():
            findings.append(f"docs/quality/DOCUMENT_ROUTING.yml: routed target {doc_path!r} does not exist")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_machine_json_utc_timestamps(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix == ".json" and (".tavallai" in p.parts or ".tavallcd" in p.parts or p.name.endswith(".receipt.json"))
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No machine provenance/deployment/receipt JSON files"]
    findings: list[str] = []
    ts_keys = {"observedAt", "createdAt", "syncedAt", "updatedAt", "startedAt", "finishedAt"}
    def walk_obj(obj, posix):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ts_keys and isinstance(v, str) and v and not ISO_UTC_RE.fullmatch(v):
                    findings.append(f"{posix}: timestamp field {k}={v!r} must be ISO-8601 with explicit Z/offset")
                else:
                    walk_obj(v, posix)
        elif isinstance(obj, list):
            for it in obj:
                walk_obj(it, posix)
    for p in targets:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        walk_obj(data, p.as_posix())
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_worker_no_prod_deploy(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if ("docs" in p.name.casefold() and p.suffix in {".sh", ".py"})
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No documentation automation scripts in repository"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("#", 1)[0]
            if re.search(r"\b(?:tavall\s+service\s+deploy|systemctl\s+(?:restart|stop|start))\b", code):
                findings.append(f"{pf.posix}:{lineno}: documentation script must not execute production deploy/systemctl mutations")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# === Group 2: Java AST Deep Sub-Bullets (16) ===

def check_java_no_generic_core_utils_pkg(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings = [f"{pf.posix}: generic core.utils/common.utils/misc package is prohibited; place under owning domain" for pf in parsed if GENERIC_PKG_RE.search(pf.text)]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_wildcard_imports(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "import_declaration" and any(ch.type == "asterisk" for ch in n.children):
                findings.append(f"{pf.posix}:{node_line(n)}: wildcard import {node_text(n, pf.raw).strip()!r} is prohibited; use explicit imports")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_god_class(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        line_count = len(pf.text.splitlines())
        if line_count > 800 and "Generated" not in pf.text[:250]:
            findings.append(f"{pf.posix}: production Java file has {line_count} lines (>800 god-class limit); split by cohesive role")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_excessive_params(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "method_declaration":
                params = n.child_by_field_name("parameters")
                if params is None:
                    continue
                cnt = sum(1 for ch in params.children if ch.type in {"formal_parameter", "spread_parameter"})
                if cnt > 7:
                    findings.append(f"{pf.posix}:{node_line(n)}: method {_name(n, pf.raw)!r} has {cnt} parameters (>7); pass a typed Request/Config record")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_reflection_bypass(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(k in pf.posix for k in ("tavall-di", "reflection", "tavall-java-tools")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if re.search(r"\b(?:Class\.forName|\.getDeclaredField|\.getDeclaredMethod|\.setAccessible)\s*\(", line):
                findings.append(f"{pf.posix}:{lineno}: reflection bypass prohibited outside explicit reflection/DI owner")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_inline_new_managed(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        low = pf.posix.casefold()
        if any(k in low for k in ("bootstrap", "factory", "application.java", "main.java", "tavall-di")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            m = re.search(r"\bnew\s+([A-Z][A-Za-z0-9_]*(?:Service|Orchestrator|DataHandler|Router))\s*\(", line)
            if m:
                findings.append(f"{pf.posix}:{lineno}: inline 'new {m.group(1)}(...)' bypasses TIDI dependency management")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_decorative_factory(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type in {"class_declaration", "interface_declaration"}:
                cname = _name(n, pf.raw)
                if DECORATIVE_FACTORY_RE.search(cname):
                    findings.append(f"{pf.posix}:{node_line(n)}: decorative {cname!r} factory/CRUD wrapper is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_nested_getters(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and NESTED_GETTERS_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: deep 4+ chained getter expression violates Law of Demeter; outline typed intermediate")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_magic_timeouts(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and MAGIC_TIMEOUT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: raw magic timeout literal; use named constant or Duration")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_raw_collections(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and RAW_COLLECTION_FIELD_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: raw unparameterized collection field; declare explicit generic type arguments")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_mutable_collection_return(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and MUTABLE_RETURN_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: public method exposes concrete mutable collection type; return immutable Map/List/Set interface")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_hidden_init_in_getters(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "method_declaration":
                continue
            mname = _name(n, pf.raw)
            if not re.match(r"^get[A-Z]", mname):
                continue
            body = n.child_by_field_name("body")
            if body is None:
                continue
            btxt = node_text(body, pf.raw)
            if re.search(r"\.(?:save|saveAll|delete|deleteById|executeNamedMutation)\s*\(", btxt):
                findings.append(f"{pf.posix}:{node_line(n)}: getter {mname}() performs persistence mutation; getters must remain read-only")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_silent_async_swallow(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and re.search(r"\.exceptionally\s*\(\s*[a-zA-Z0-9_]+\s*->\s*null\s*\)", line):
                findings.append(f"{pf.posix}:{lineno}: .exceptionally(e -> null) silently discards async failure")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_system_out(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(k in pf.posix.casefold() for k in ("cli", "main.java", "application.java", "tavall-logging")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and re.search(r"\bSystem\.(?:out|err)\.print", line):
                findings.append(f"{pf.posix}:{lineno}: System.out/err.print prohibited in production code; use canonical Log")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_no_mutable_native_enum(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "enum_declaration":
                body = n.child_by_field_name("body")
                if body is None:
                    continue
                for ch in walk_nodes(body):
                    if ch.type == "field_declaration" and "final" not in _mods(ch, pf.raw).split():
                        findings.append(f"{pf.posix}:{node_line(ch)}: native enum {_name(n, pf.raw)!r} declares mutable field; closed enums must be immutable")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_module_suffix_matches_type(snap: RepoSnapshot) -> tuple[str, list[str]]:
    readmes = [p for p in snap.files() if p.name == "README.md" and len(p.parts) >= 2 and p.parts[0] != "docs"]
    if not readmes:
        return "NOT_APPLICABLE", ["No sub-module README.md files in repository"]
    findings: list[str] = []
    for p in readmes:
        mod_dir = p.parent.name
        pf = snap.parse(p)
        if not pf:
            continue
        m = re.search(r"Primary(?:\s+module)?\s+type\s*:\s*`?([A-Z_]+)`?", pf.text, re.IGNORECASE)
        if not m:
            continue
        declared = m.group(1).upper()
        if mod_dir.endswith("-system") and declared != "SYSTEM":
            findings.append(f"{pf.posix}: directory {mod_dir!r} uses -system suffix but declares primary type {declared}")
        if mod_dir.endswith("-runtime") and declared != "RUNTIME":
            findings.append(f"{pf.posix}: directory {mod_dir!r} uses -runtime suffix but declares primary type {declared}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# === Group 3: Networking, Storage, Cloud, Deployment & Recovery Sub-Bullets (9) ===

def check_ops_no_public_internal_ports(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix in {".yml", ".yaml", ".tf"} and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No compose/k8s/Terraform manifests in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if re.search(r"""["']?0\.0\.0\.0:(?:6379|5432|2049|6443|2379):""", line):
                findings.append(f"{pf.posix}:{lineno}: internal Redis/PG/NFS/K8s port exposed publicly on 0.0.0.0")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_world_readable_secrets(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if (p.suffix == ".sh" or p.name == "Dockerfile") and "tavall_lint" not in p.parts]
    if not files:
        return "NOT_APPLICABLE", ["No shell scripts or Dockerfiles in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if CHMOD_SECRET_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: overly permissive chmod on secret/key file; restrict to owner-only (600)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_ca_key_in_bundle(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings = [
        f"{p.as_posix()}: CA private key file must never be bundled or tracked in repository"
        for p in snap.files()
        if p.name.casefold() in {"ca.key", "root-ca.key", "ca-private.pem"}
    ]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_iptables_flush_all(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [p for p in snap.files() if p.suffix in {".sh", ".py"} and "tavall_lint" not in p.parts and not p.name.startswith("test_")]
    if not scripts:
        return "NOT_APPLICABLE", ["No operational scripts in repository"]
    findings: list[str] = []
    for p in scripts:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("#", 1)[0]
            if re.search(r"\b(?:iptables\s+-F\b|nft\s+flush\s+ruleset)\b", code):
                findings.append(f"{pf.posix}:{lineno}: global firewall flush prohibited; mutate only owned chains with automatic rollback")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_startup_auto_migration(snap: RepoSnapshot) -> tuple[str, list[str]]:
    cfgs = [
        p for p in snap.files()
        if p.name.startswith("application") and p.suffix in {".yml", ".yaml", ".properties"}
        and "src/test/" not in p.as_posix()
    ]
    if not cfgs:
        return "NOT_APPLICABLE", ["No Spring application config files in repository"]
    findings: list[str] = []
    for p in cfgs:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if DDL_AUTO_MUTATE_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: Hibernate ddl-auto update/create prohibited; migrate before activate")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_restart_loop(snap: RepoSnapshot) -> tuple[str, list[str]]:
    units = [p for p in snap.files() if p.suffix == ".service"]
    if not units:
        return "NOT_APPLICABLE", ["No systemd .service unit files in repository"]
    findings: list[str] = []
    for p in units:
        pf = snap.parse(p)
        if not pf:
            continue
        if "Restart=always" in pf.text and "RestartSec=" not in pf.text:
            findings.append(f"{pf.posix}: Restart=always requires explicit RestartSec= backoff to prevent restart loops")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_untrusted_forwarded_host(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and 'getHeader("X-Forwarded-Host")' in line:
                findings.append(f"{pf.posix}:{lineno}: trusting raw X-Forwarded-Host header is prohibited for creator/tenant domain routing")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_docker_latest(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.name == "Dockerfile" or "compose" in p.name.casefold() and p.suffix in {".yml", ".yaml"}]
    if not files:
        return "NOT_APPLICABLE", ["No Dockerfile or compose manifests in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if pf and DOCKER_LATEST_RE.search(pf.text):
            findings.append(f"{pf.posix}: floating :latest container tag is prohibited; pin immutable version or digest")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_no_age_only_gc(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [p for p in snap.files() if p.suffix in {".sh", ".py"} and "tavall_lint" not in p.parts and not p.name.startswith("test_")]
    if not scripts:
        return "NOT_APPLICABLE", ["No scripts in repository"]
    findings: list[str] = []
    for p in scripts:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if AGE_ONLY_DELETE_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: age-only artifact/backup deletion prohibited; verify active reference graph before GC")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# === Group 4: Security, Privacy, Identity, Commerce & Browser Sub-Bullets (10) ===

def check_security_no_hardcoded_jwt_hmac(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix in {".java", ".py", ".js", ".ts", ".yaml", ".yml", ".properties"}
        and p.parts[:1] != ("docs",) and "src/test/" not in p.as_posix()
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source/config files"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-secret-fixture" in line:
                continue
            if HARDCODED_JWT_HMAC_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: hardcoded JWT/HMAC signing secret literal is prohibited; use secret reference")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_auth_by_email(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "auth" not in pf.posix.casefold() and "security" not in pf.posix.casefold() and "login" not in pf.posix.casefold():
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and EMAIL_AUTH_GRANT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: do not authorize or grant entitlements by email address; use canonical Account ID")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_dcr_enabled(snap: RepoSnapshot) -> tuple[str, list[str]]:
    cfgs = [p for p in snap.files() if p.suffix in {".yml", ".yaml", ".properties", ".json"} and p.parts[:1] != ("docs",) and "src/test/" not in p.as_posix()]
    if not cfgs:
        return "NOT_APPLICABLE", ["No runtime config files in repository"]
    findings: list[str] = []
    for p in cfgs:
        pf = snap.parse(p)
        if not pf:
            continue
        if re.search(r"(?:dynamicClientRegistration\s*[:=]\s*true|DCR_ENABLED\s*=\s*true)", pf.text, re.IGNORECASE):
            findings.append(f"{pf.posix}: OAuth Dynamic Client Registration (DCR) must remain disabled")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_open_redirect(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if not line.lstrip().startswith("//") and OPEN_REDIRECT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: unvalidated redirect URL concatenation risks open redirect")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_unsafe_dom(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix() and "build" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No frontend JS/TS files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-dom-html" in line or line.lstrip().startswith("//"):
                continue
            if UNSAFE_DOM_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: unsafe DOM HTML sink (.innerHTML/document.write/dangerouslySetInnerHTML)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_creds_in_prompt_context(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix in {".java", ".py", ".js", ".ts"}
        and any(k in p.as_posix().casefold() for k in ("prompt", "context", "agent"))
        and "src/test/" not in p.as_posix() and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not files:
        return "NOT_APPLICABLE", ["No prompt/context builder source files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if re.search(r"""context\.(?:put|add|append)\s*\([^)]*(?:apiKey|accessToken|refreshToken|clientSecret|password)""", line, re.IGNORECASE):
                findings.append(f"{pf.posix}:{lineno}: credentials/tokens must never be injected into AI model context")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_silent_prompt_training(snap: RepoSnapshot) -> tuple[str, list[str]]:
    cfgs = [p for p in snap.files() if p.suffix in {".json", ".yaml", ".yml"} and p.parts[:1] != ("docs",)]
    if not cfgs:
        return "NOT_APPLICABLE", ["No config files in repository"]
    findings: list[str] = []
    for p in cfgs:
        pf = snap.parse(p)
        if pf and re.search(r'"?(?:allowPromptTraining|trainOnUserData)"?\s*:\s*true', pf.text, re.IGNORECASE):
            findings.append(f"{pf.posix}: silent training on private prompts/user data is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_commerce_webhook_and_price_integrity(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    commerce_files = [pf for pf in parsed if any(k in pf.posix.casefold() for k in ("stripe", "paypal", "webhook", "checkout")) and "commerce" in pf.posix.casefold()]
    if not commerce_files:
        return "NOT_APPLICABLE", ["No commerce webhook/checkout classes in repository"]
    findings: list[str] = []
    for pf in commerce_files:
        if "webhook" in pf.posix.casefold() and not any(tok in pf.text for tok in ("Signature", "verify", "Verify", "hmac", "HMAC")):
            findings.append(f"{pf.posix}: Stripe/PayPal webhook handler must verify webhook signature")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_browser_no_retired_chatgpt_bridge(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",) and "tavall_lint" not in p.parts and not p.name.startswith("test_")
        and p.suffix in {".java", ".py", ".js", ".ts", ".json", ".yaml", ".yml"}
    ]
    if not files:
        return "NOT_APPLICABLE", ["No source/config files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if re.search(r"\b(?:chatgpt-browser-bridge|nativeChatGptBridge)\b", line, re.IGNORECASE):
                findings.append(f"{pf.posix}:{lineno}: retired native ChatGPT browser bridge is prohibited; use Stagehand/Cloud CONTROL")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_browser_no_shared_profile_dir(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if any(k in p.as_posix().casefold() for k in ("browser", "playwright", "stagehand"))
        and p.suffix in {".java", ".py", ".js", ".ts", ".json", ".yaml", ".yml"}
        and "src/test/" not in p.as_posix() and "tavall_lint" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No browser profile source/config files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if pf and re.search(r"""["']?userDataDir["']?\s*[:=]\s*["'](?:/tmp/chrome|/shared)""", pf.text):
            findings.append(f"{pf.posix}: shared browser userDataDir prohibited; profiles must be per-user isolated and encrypted")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# === Group 5: AI Attribution, Budgets, Workflows, Inference & Git Sub-Bullets (8) ===

def check_ai_attribution_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix == ".json" and "attribution" in p.name.casefold() and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No attribution JSON records in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{p.as_posix()}: invalid attribution JSON ({exc})")
            continue
        if isinstance(data, dict):
            for field in ("agentRole", "provider", "model", "actingAccountId"):
                val = data.get(field)
                if not isinstance(val, str) or not val.strip() or val.strip().casefold() == "anonymous":
                    findings.append(f"{p.as_posix()}: attribution field {field!r} must be non-empty and non-anonymous")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ai_orchestrator_concurrency_bounds(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix == ".json" and ("orchestrat" in p.name.casefold() or "pacing" in p.name.casefold()) and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No orchestrator/pacing JSON configs in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            if isinstance(data.get("maxConcurrentOpusOrchestrators"), int) and data["maxConcurrentOpusOrchestrators"] > 1:
                findings.append(f"{p.as_posix()}: single main Claude orchestration session required (maxConcurrentOpusOrchestrators <= 1)")
            if isinstance(data.get("maxConcurrentGeminiMedium"), int) and data["maxConcurrentGeminiMedium"] > 2:
                findings.append(f"{p.as_posix()}: delegated Gemini Medium concurrency cap is 2")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ai_worker_timeout_bounds(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix == ".json" and ("worker" in p.name.casefold() or "monitor" in p.name.casefold()) and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No worker monitor JSON configs in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            unattended = data.get("unattendedSilenceMinutes")
            if isinstance(unattended, (int, float)) and unattended > 60:
                findings.append(f"{p.as_posix()}: unattendedSilenceMinutes={unattended} exceeds hard 60-minute bound (#199)")
            stale = data.get("staleAlertMinutes")
            if isinstance(stale, (int, float)) and stale > 90:
                findings.append(f"{p.as_posix()}: staleAlertMinutes={stale} exceeds hard 90-minute bound (#199)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_workflow_no_implicit_spend_or_grants(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.name == "workflow.json"]
    if not files:
        return "NOT_APPLICABLE", ["No workflow.json manifests in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            for bad_flag in ("autoPublish", "unboundedSpend", "autoUpgradeGrants"):
                if data.get(bad_flag) is True:
                    findings.append(f"{p.as_posix()}: workflow.json prohibits {bad_flag}=true")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_workflow_no_runtime_git_dep(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.name == "workflow.json"]
    if not files:
        return "NOT_APPLICABLE", ["No workflow.json manifests in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if pf and "git clone" in pf.text:
            findings.append(f"{pf.posix}: published workflow must be source-control-agnostic, not run 'git clone' at runtime")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_inference_no_speed_degrade_or_fake_savings(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix == ".json" and "inference" in p.name.casefold() and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No inference config JSON files in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            if data.get("degradeSelectedTokPerSec") is True:
                findings.append(f"{p.as_posix()}: never lower a user's selected tok/s under demand (add slots / yield spot instead)")
            if data.get("countCreditsAsCash") is True:
                findings.append(f"{p.as_posix()}: unverified provider credits must not be counted as cash savings")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def _inference_config_entries(data):
    if isinstance(data, dict):
        yield "", data
        for key in ("configurations", "configs", "inferenceConfigurations"):
            entries = data.get(key)
            if isinstance(entries, list):
                for index, entry in enumerate(entries):
                    if isinstance(entry, dict):
                        yield f"[{key}:{index}]", entry
    elif isinstance(data, list):
        for index, entry in enumerate(data):
            if isinstance(entry, dict):
                yield f"[{index}]", entry


def _is_deploy_ready(cfg: dict) -> bool:
    if cfg.get("deployReady") is True:
        return True
    for key in ("status", "deployStatus", "readiness"):
        value = cfg.get(key)
        if isinstance(value, str) and value.strip().casefold() in {
            "deploy-ready", "deploy_ready", "ready-to-deploy", "ready_to_deploy",
        }:
            return True
    return False


def _clears_margin_floor(cfg: dict) -> bool:
    if cfg.get("marginFloorPass") is True or cfg.get("marginClearsFloor") is True:
        return True
    floor = cfg.get("marginFloor")
    margin = cfg.get("fullCycleMargin")
    return isinstance(floor, (int, float)) and isinstance(margin, (int, float)) and margin >= floor


def _has_benchmark_source(cfg: dict) -> bool:
    urls: list[str] = []

    def collect(value):
        if isinstance(value, str):
            urls.append(value)
        elif isinstance(value, dict):
            for url_key in ("url", "sourceUrl", "benchmarkUrl"):
                if isinstance(value.get(url_key), str):
                    urls.append(value[url_key])
        elif isinstance(value, list):
            for item in value:
                collect(item)

    for key in ("benchmarkSourceUrl", "benchmarkSourceUrls", "benchmarkSources", "publishedBenchmarkUrl", "publishedBenchmarkUrls"):
        if key in cfg:
            collect(cfg[key])
    return any(url.strip().casefold().startswith(("http://", "https://")) for url in urls)


def _hard_blockers(cfg: dict) -> list[str]:
    blockers: list[str] = []
    for key in ("hardBlockers", "hardBlocker", "blockers", "blocker"):
        value = cfg.get(key)
        if isinstance(value, list):
            blockers.extend(str(item) for item in value if item not in (None, "", False))
        elif value not in (None, "", False):
            blockers.append(str(value))
    if cfg.get("testbedOnly") is True:
        blockers.append("testbedOnly")
    if cfg.get("missingPrice") is True or cfg.get("priceMissing") is True:
        blockers.append("missing-price")
    for key in ("hourlyPrice", "pricePerHour", "price"):
        if key in cfg and cfg[key] is None:
            blockers.append(f"{key}=null (missing price)")
    return blockers


def check_inference_deploy_ready_gate(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix == ".json" and "inference" in p.name.casefold() and p.parts[:1] != ("docs",)]
    if not files:
        return "NOT_APPLICABLE", ["No inference config JSON files in repository"]
    findings: list[str] = []
    for p in files:
        try:
            data = json.loads((snap.root / p).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        for label, cfg in _inference_config_entries(data):
            where = f"{p.as_posix()}{label}"
            if cfg.get("skipSimulationGate") is True:
                findings.append(f"{where}: skipSimulationGate=true violates simulation-before-hardware rule (owner 2026-12-09)")
            if not _is_deploy_ready(cfg):
                continue
            if not _clears_margin_floor(cfg):
                findings.append(f"{where}: deploy-ready config must clear the margin floor (full-cycle margin >= marginFloor)")
            if not _has_benchmark_source(cfg):
                findings.append(f"{where}: deploy-ready config must cite at least one published benchmark source URL")
            for blocker in _hard_blockers(cfg):
                findings.append(f"{where}: deploy-ready config has hard blocker {blocker!r} (testbed-only / missing price / declared blocker)")
            if (cfg.get("hardwareRun") is True or cfg.get("runOnHardware") is True) and cfg.get("simulationCompleted") is not True:
                findings.append(f"{where}: hardware run requires completed simulation first (simulationCompleted=true)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_git_no_force_push_main(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [p for p in snap.files() if p.suffix in {".sh", ".py"} and "tavall_lint" not in p.parts and not p.name.startswith("test_")]
    if not scripts:
        return "NOT_APPLICABLE", ["No automation scripts in repository"]
    findings: list[str] = []
    for p in scripts:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if FORCE_PUSH_MAIN_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: force-push to main/master is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


SUBBULLET_PACK2_ENGINES = {
    "docs-notion-sole-authority": check_notion_sole_authority_github_backup,
    "docs-no-double-lifecycle": check_docs_no_double_lifecycle_suffix,
    "docs-no-walls-of-text": check_docs_no_walls_of_text,
    "docs-progression-evidence": check_docs_progression_evidence_required,
    "docs-update-state-collapsed": check_docs_update_state_collapsed,
    "docs-routing-coverage": check_docs_routing_coverage,
    "machine-json-utc-ts": check_machine_json_utc_timestamps,
    "docs-worker-no-prod-deploy": check_docs_worker_no_prod_deploy,
    "java-no-generic-core-utils": check_java_no_generic_core_utils_pkg,
    "java-no-wildcard-imports": check_java_no_wildcard_imports,
    "java-no-god-class": check_java_no_god_class,
    "java-no-excessive-params": check_java_no_excessive_params,
    "java-no-reflection-bypass": check_java_no_reflection_bypass,
    "java-no-inline-new-managed": check_java_no_inline_new_managed,
    "java-no-decorative-factory": check_java_no_decorative_factory,
    "java-no-nested-getters": check_java_no_nested_getters,
    "java-no-magic-timeouts": check_java_no_magic_timeouts,
    "java-no-raw-collections": check_java_no_raw_collections,
    "java-no-mutable-col-return": check_java_no_mutable_collection_return,
    "java-no-hidden-init-getter": check_java_no_hidden_init_in_getters,
    "java-no-silent-async-swallow": check_java_no_silent_async_swallow,
    "java-no-system-out": check_java_no_system_out,
    "java-no-mutable-enum": check_java_no_mutable_native_enum,
    "module-suffix-matches-type": check_module_suffix_matches_type,
    "ops-no-public-internal-ports": check_ops_no_public_internal_ports,
    "ops-no-world-readable-secrets": check_ops_no_world_readable_secrets,
    "ops-no-ca-key-bundle": check_ops_no_ca_key_in_bundle,
    "ops-no-iptables-flush": check_ops_no_iptables_flush_all,
    "ops-no-startup-auto-migration": check_ops_no_startup_auto_migration,
    "ops-no-restart-loop": check_ops_no_restart_loop,
    "ops-no-forwarded-host": check_ops_no_untrusted_forwarded_host,
    "ops-no-docker-latest": check_ops_no_docker_latest,
    "ops-no-age-only-gc": check_ops_no_age_only_gc,
    "security-no-jwt-hmac-literal": check_security_no_hardcoded_jwt_hmac,
    "security-no-auth-by-email": check_security_no_auth_by_email,
    "security-no-dcr-enabled": check_security_no_dcr_enabled,
    "security-no-open-redirect": check_security_no_open_redirect,
    "security-no-unsafe-dom": check_security_no_unsafe_dom,
    "security-no-creds-in-prompt": check_security_no_creds_in_prompt_context,
    "security-no-silent-training": check_security_no_silent_prompt_training,
    "commerce-webhook-integrity": check_commerce_webhook_and_price_integrity,
    "browser-no-chatgpt-bridge": check_browser_no_retired_chatgpt_bridge,
    "browser-no-shared-profile": check_browser_no_shared_profile_dir,
    "ai-attribution-contract": check_ai_attribution_contract,
    "ai-orchestrator-bounds": check_ai_orchestrator_concurrency_bounds,
    "ai-worker-timeout-bounds": check_ai_worker_timeout_bounds,
    "workflow-no-implicit-spend": check_workflow_no_implicit_spend_or_grants,
    "workflow-no-runtime-git": check_workflow_no_runtime_git_dep,
    "inference-no-speed-degrade": check_inference_no_speed_degrade_or_fake_savings,
    "inference-deploy-ready-gate": check_inference_deploy_ready_gate,
    "git-no-force-push-main": check_git_no_force_push_main,
}
