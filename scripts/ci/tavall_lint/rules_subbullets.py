"""Granular sub-bullet lint rules from Tavall Lint Passes 1-10 (Java AST, Web/CSS, Git/CI, Security, DB, Concurrency)."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from tavall_lint.ast_helpers import RepoSnapshot, get_ts_parser, node_line, node_text, walk_nodes

UPPER_SNAKE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
PRIVATE_IP_RE = re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b")
EXTERNAL_FONT_CDN_RE = re.compile(r"https?://fonts\.(?:googleapis|gstatic)\.com", re.IGNORECASE)
TINY_FONT_PX_RE = re.compile(r"font-size\s*:\s*([1-9])px\b", re.IGNORECASE)
URL_WITH_CREDS_RE = re.compile(r"(?:https?|postgres(?:ql)?|redis|amqp)://[^/\s:@\"'<>]+:[^/\s@\"'<>]{4,}@(?!(?:localhost|127\.0\.0\.1|example\.|placeholder|\$\{|\{))", re.IGNORECASE)
CSRF_DISABLE_RE = re.compile(r"\.csrf\s*\(\s*(?:AbstractHttpConfigurer::disable|\w+\s*->\s*\w+\.disable\s*\(\s*\))\s*\)|\.csrf\s*\(\s*\)\s*\.disable\s*\(\s*\)")
PLATFORM_MC_IMPORTS = ("org.bukkit.", "net.minecraft.", "com.velocitypowered.")


def _java_ast(snap: RepoSnapshot, *, main_only: bool = True, test_only: bool = False):
    files = snap.java_files(main_only=main_only, test_only=test_only)
    if not files:
        return None, ("NOT_APPLICABLE", ["No matching Java files in repository"])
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


def check_java_public_mutable_fields(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "field_declaration":
                tokens = set(_mods(n, pf.raw).split())
                if "public" in tokens and "final" not in tokens:
                    findings.append(f"{pf.posix}:{node_line(n)}: public mutable field is prohibited; keep fields private/final")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_constant_casing(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    exempt = {"serialVersionUID", "log", "logger"}
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "field_declaration":
                continue
            tokens = set(_mods(n, pf.raw).split())
            if not ({"static", "final"} <= tokens):
                continue
            t = n.child_by_field_name("type")
            t_txt = node_text(t, pf.raw).strip() if t else ""
            if t_txt not in {"String", "int", "long", "double", "float", "boolean", "Duration", "Pattern"}:
                continue
            for ch in walk_nodes(n):
                if ch.type == "variable_declarator":
                    fname = _name(ch, pf.raw)
                    if fname and fname not in exempt and not UPPER_SNAKE_RE.fullmatch(fname):
                        findings.append(f"{pf.posix}:{node_line(ch)}: static final constant {fname!r} should use UPPER_SNAKE_CASE")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_boolean_method_prefix(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type != "method_declaration":
                continue
            mods = _mods(n, pf.raw)
            if "@Override" in mods:
                continue
            ret = n.child_by_field_name("type")
            if ret is None or node_text(ret, pf.raw).strip() != "boolean":
                continue
            mname = _name(n, pf.raw)
            if re.match(r"^get[A-Z]", mname):
                findings.append(f"{pf.posix}:{node_line(n)}: boolean method {mname!r} should use is/has/can/should prefix rather than get*")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_redundant_constant_alias(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "local_variable_declaration":
                for ch in walk_nodes(n):
                    if ch.type == "variable_declarator":
                        val = ch.child_by_field_name("value")
                        if val is not None and val.type == "identifier" and UPPER_SNAKE_RE.fullmatch(node_text(val, pf.raw)) and len(node_text(val, pf.raw)) >= 3:
                            findings.append(f"{pf.posix}:{node_line(ch)}: redundant local alias for constant {node_text(val, pf.raw)!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_class_role_purity(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        stem = pf.relative.stem
        if stem.endswith("Formatter") and any(k in pf.text for k in ("import java.sql.", "IDatabase", "EntityManager")):
            findings.append(f"{pf.posix}: Formatter class must format only, not load from database")
        if stem.endswith("Viewer") and ("EntityManager" in pf.text or "executeAtomic(" in pf.text):
            findings.append(f"{pf.posix}: Viewer class derives presentation, not domain DB transactions")
        if stem.endswith("Builder") and any(k in pf.text for k in ("implements Runnable", "implements AutoCloseable", "import java.sql.")):
            findings.append(f"{pf.posix}: Builder class constructs values, not runtime lifecycle or DB I/O")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_builder_no_auth_io(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    builders = [pf for pf in parsed if pf.relative.stem.endswith("Builder")]
    if not builders:
        return "NOT_APPLICABLE", ["No *Builder classes in repository"]
    findings: list[str] = []
    for pf in builders:
        if "java.net.http.HttpClient" in pf.text or "DriverManager" in pf.text:
            findings.append(f"{pf.posix}: Builder must perform pure value construction without network/DB I/O")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_test_naming_and_self_mock(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap, main_only=False, test_only=True)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "@Test" not in pf.text:
            continue
        stem = pf.relative.stem
        if not (stem.endswith("Test") or stem.endswith("Tests") or stem.endswith("IT")):
            findings.append(f"{pf.posix}: @Test class {stem!r} should follow ProductionTypeTest naming")
        subject = re.sub(r"Tests?$", "", stem)
        if subject and re.search(rf"\bmock\s*\(\s*{re.escape(subject)}\.class\s*\)", pf.text):
            findings.append(f"{pf.posix}: test must not mock its own production subject {subject!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_custom_enum_exact_case(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    custom = [pf for pf in parsed if "extends CustomEnum" in pf.text]
    if not custom:
        return "NOT_APPLICABLE", ["No CustomEnum subclasses in repository"]
    findings: list[str] = []
    for pf in custom:
        if ".equalsIgnoreCase(" in pf.text:
            findings.append(f"{pf.posix}: CustomEnum lookup/identity must use exact case, not equalsIgnoreCase()")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_platform_neutral_no_mc(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        low = pf.posix.casefold()
        if any(k in low for k in ("minecraft", "mc-", "-mc", "paper", "velocity", "bukkit", "hytale", "kingdom", "crownbound")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.strip().startswith("import ") and any(pkg in line for pkg in PLATFORM_MC_IMPORTS):
                findings.append(f"{pf.posix}:{lineno}: platform-neutral Java module must not import Minecraft/Paper/Velocity APIs")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_http_typed_method(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    ctrls = [pf for pf in parsed if "@RequestMapping" in pf.text]
    if not ctrls:
        return "NOT_APPLICABLE", ["No @RequestMapping annotations in repository"]
    findings: list[str] = []
    for pf in ctrls:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if re.search(r"""@RequestMapping\s*\([^)]*method\s*=\s*["']""", line):
                findings.append(f"{pf.posix}:{lineno}: @RequestMapping method must use typed RequestMethod enum, not string literal")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_no_private_ips(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".html", ".ftl", ".peb", ".js", ".ts", ".jsx", ".tsx", ".css"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No public frontend web assets in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-private-ip" in line:
                continue
            if PRIVATE_IP_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: private RFC1918 IP address leaked in frontend asset")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_svg_stable_ids(snap: RepoSnapshot) -> tuple[str, list[str]]:
    svgs = [p for p in snap.files() if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".svg"]
    if not svgs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.svg files"]
    findings: list[str] = []
    incomplete: list[str] = []
    for relative in svgs:
        try:
            source = (snap.root / relative).read_bytes()
            tree = ET.fromstring(source)
        except OSError:
            incomplete.append(f"{relative.as_posix()}: SVG source could not be read")
            continue
        except ET.ParseError:
            findings.append(f"{relative.as_posix()}: malformed SVG source; correct the XML before accepting the graph")
            continue
        ids: set[str] = set()
        for el in tree.iter():
            local = el.tag.rsplit("}", 1)[-1]
            identifier = el.attrib.get("id", "").strip()
            if identifier:
                if identifier in ids:
                    findings.append(f"{relative.as_posix()}: duplicate SVG id {identifier!r}; use unique stable IDs")
                ids.add(identifier)
            if local in {"linearGradient", "radialGradient", "marker"} and not identifier:
                findings.append(f"{relative.as_posix()}: <{local}> element is missing a stable id attribute")
            if local == "link":
                href = el.attrib.get("href", el.attrib.get("{http://www.w3.org/1999/xlink}href", "")).strip()
                if href and not href.startswith("#"):
                    findings.append(f"{relative.as_posix()}: external stylesheet <link> in SVG is prohibited; use self-contained styles")
            if local == "style" and re.search(r"@import\\b", "".join(el.itertext()), re.IGNORECASE):
                findings.append(f"{relative.as_posix()}: stylesheet @import in SVG is prohibited; use self-contained styles")
        if re.search(rb"<\\?xml-stylesheet\\b", source, re.IGNORECASE):
            findings.append(f"{relative.as_posix()}: external XML stylesheet instruction in SVG is prohibited")
    if incomplete:
        return "INCOMPLETE", incomplete + findings
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_no_external_font_cdn(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".html", ".ftl", ".peb", ".css"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No HTML/CSS files in repository"]
    findings: list[str] = []
    for p in files:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if EXTERNAL_FONT_CDN_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: external Google Fonts CDN is prohibited; self-host licensed fonts")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_css_a11y(snap: RepoSnapshot) -> tuple[str, list[str]]:
    css_files = [
        p for p in snap.files()
        if p.suffix.casefold() == ".css" and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
    ]
    if not css_files:
        return "NOT_APPLICABLE", ["No CSS files in repository"]
    findings: list[str] = []
    for p in css_files:
        pf = snap.parse(p)
        if not pf:
            continue
        if "@keyframes" in pf.text and "prefers-reduced-motion" not in pf.text:
            findings.append(f"{pf.posix}: CSS defines @keyframes animation without @media (prefers-reduced-motion) guardrail")
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if TINY_FONT_PX_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: miniature font-size (<10px) hurts readability/accessibility")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_db_no_swallow_to_empty(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    handlers = [pf for pf in parsed if pf.relative.stem.endswith(("DataHandler", "DataResolver"))]
    if not handlers:
        return "NOT_APPLICABLE", ["No *DataHandler/*DataResolver classes in repository"]
    findings: list[str] = []
    for pf in handlers:
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "catch_clause":
                txt = node_text(n, pf.raw)
                if ("return List.of()" in txt or "return Optional.empty()" in txt) and "Log." not in txt:
                    findings.append(f"{pf.posix}:{node_line(n)}: DB catch block silently returns empty instead of logging/signaling unavailable")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_registry_no_null_put(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if re.search(r"\.(?:createRegistry|register|replace)\s*\(\s*null\b", code):
                findings.append(f"{pf.posix}:{lineno}: registry mutation with null key/value is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_logging_canonical(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if any(k in pf.posix.casefold() for k in ("cli", "bootstrap", "main.java", "application.java", "tavall-logging")):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if line.lstrip().startswith("//"):
                continue
            if "java.util.logging.Logger.getLogger" in line:
                findings.append(f"{pf.posix}:{lineno}: use canonical Tavall Log rather than java.util.logging.Logger")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_interrupt_restoration(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    findings: list[str] = []
    for pf in parsed:
        if "InterruptedException" not in pf.text:
            continue
        for n in walk_nodes(pf.tree.root_node):
            if n.type == "catch_clause":
                txt = node_text(n, pf.raw)
                if "InterruptedException" in txt and "interrupt()" not in txt and "throw " not in txt:
                    findings.append(f"{pf.posix}:{node_line(n)}: catch(InterruptedException) must call Thread.currentThread().interrupt() or rethrow")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_no_csrf_disabled(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    sec_files = [pf for pf in parsed if "SecurityFilterChain" in pf.text or "HttpSecurity" in pf.text]
    if not sec_files:
        return "NOT_APPLICABLE", ["No Spring SecurityFilterChain/HttpSecurity configs in repository"]
    findings: list[str] = []
    for pf in sec_files:
        if "STATELESS" in pf.text or "lint:allow-stateless-csrf" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if CSRF_DISABLE_RE.search(line.split("//", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: disabling CSRF on session-backed web security chain is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_no_stacktrace_response(snap: RepoSnapshot) -> tuple[str, list[str]]:
    parsed, early = _java_ast(snap)
    if early:
        return early
    ctrls = [pf for pf in parsed if "@RestController" in pf.text or "@Controller" in pf.text]
    if not ctrls:
        return "NOT_APPLICABLE", ["No Spring controllers in repository"]
    findings: list[str] = []
    for pf in ctrls:
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if "getStackTrace(" in code or "ExceptionUtils.getStackTrace" in code:
                findings.append(f"{pf.posix}:{lineno}: HTTP controller must not leak exception stack traces in responses")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ci_no_global_git_config(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [
        p for p in snap.files()
        if (p.parts[:1] == (".tavallci",) or p.parts[:1] == ("scripts",))
        and p.suffix in {".sh", ".py", ""}
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not scripts:
        return "NOT_APPLICABLE", ["No CI/automation scripts in repository"]
    findings: list[str] = []
    for p in scripts:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "git config --global" in line.split("#", 1)[0]:
                findings.append(f"{pf.posix}:{lineno}: global 'git config --global' mutation in CI script is prohibited; use per-command -c")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_security_no_creds_in_urls(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",) and "src/test/" not in p.as_posix()
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
        and p.suffix.casefold() in {".java", ".py", ".js", ".ts", ".yaml", ".yml", ".json", ".properties", ".sh", ".toml"}
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No non-test source/config files to scan for URL credentials"]
    findings: list[str] = []
    for p in targets:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-url-creds" in line:
                continue
            if URL_WITH_CREDS_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: embedded credentials inside URL are prohibited; use secret references")
    return ("FINDINGS", findings) if findings else ("PASS", [])


SUBBULLET_ENGINES = {
    "java-public-mutable-fields": check_java_public_mutable_fields,
    "java-constant-casing": check_java_constant_casing,
    "java-boolean-prefix": check_java_boolean_method_prefix,
    "java-redundant-const-alias": check_java_redundant_constant_alias,
    "java-class-role-purity": check_java_class_role_purity,
    "java-builder-no-auth-io": check_java_builder_no_auth_io,
    "java-custom-enum-exact-case": check_java_custom_enum_exact_case,
    "java-platform-neutral-no-mc": check_java_platform_neutral_no_mc,
    "java-http-typed-method": check_java_http_typed_method,
    "web-no-private-ips": check_web_no_private_ips,
    "docs-svg-stable-ids": check_svg_stable_ids,
    "web-no-external-font-cdn": check_web_no_external_font_cdn,
    "web-css-a11y": check_web_css_a11y,
    "java-db-no-swallow-empty": check_java_db_no_swallow_to_empty,
    "java-registry-no-null-put": check_java_registry_no_null_put,
    "java-logging-canonical": check_java_logging_canonical,
    "java-interrupt-restoration": check_java_interrupt_restoration,
    "web-no-csrf-disabled": check_web_no_csrf_disabled,
    "web-no-stacktrace-response": check_web_no_stacktrace_response,
    "ci-no-global-git-config": check_ci_no_global_git_config,
    "security-no-creds-in-urls": check_security_no_creds_in_urls,
}
