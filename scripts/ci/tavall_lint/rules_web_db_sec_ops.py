"""Web, Forge, HTML Accessibility, DB, Security, Crypto, and Operational rules."""
from __future__ import annotations

import json
import re

from tavall_lint.ast_helpers import RepoSnapshot, get_ts_parser, node_line, node_text, walk_nodes

JS_TS_SUFFIXES = frozenset({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"})
HTML_SUFFIXES = frozenset({".html", ".htm", ".ftl", ".peb"})
CODE_SUFFIXES = frozenset({".java", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".yaml", ".yml", ".properties", ".toml", ".sh"})
SECRET_LITERAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key header", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("GitHub personal access token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)
PLAINTEXT_TAVALL_URL = re.compile(r"http://(?:[a-z0-9-]+\.)*tavall\.(?:org|com)\b", re.IGNORECASE)
WEAK_CRYPTO_RE = re.compile(
    r"""(?:MessageDigest\.getInstance\s*\(\s*["'](?:MD5|SHA-1|SHA1)["']|Cipher\.getInstance\s*\(\s*["'](?:DES|DESede|RC4|AES/ECB)|SSLContext\.getInstance\s*\(\s*["']TLSv1(?:\.0|\.1)?["']|hashlib\.(?:md5|sha1)\s*\()"""
)
OAUTH_TLS_BYPASS_RE = re.compile(
    r"""(?:grant_type\s*=\s*["']?password|response_type\s*=\s*["']?token\b|code_challenge_method\s*=\s*["']?plain|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*["']?0|verify\s*=\s*False|TrustAll|X509TrustManager)"""
)
SHELL_INJECTION_PY_RE = re.compile(r"\bsubprocess\.[A-Za-z_]+\s*\([^)]*shell\s*=\s*True")
JS_EVAL_RE = re.compile(r"\b(?:eval\s*\(|new\s+Function\s*\()")
LOG_SECRET_RE = re.compile(
    r"""(?:Log\.(?:info|warn|error|debug|critical)|logger\.(?:info|warn|warning|error|debug))\s*\([^;\n]*(?:Authorization|Bearer\s|sessionId|password|clientSecret|accessToken|refreshToken)""",
    re.IGNORECASE,
)
SQL_PRIVILEGE_ESCALATION = re.compile(r"\b(?:SUPERUSER|CREATEDB|CREATEROLE)\b", re.IGNORECASE)
BIND_ALL_INTERNAL = re.compile(r"(?:0\.0\.0\.0:(?:6379|5432|2049)|bind\s+0\.0\.0\.0)")
CURL_PIPE_SH = re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:ba)?sh\b")
FIND_ROOT = re.compile(r"\bfind\s+/\s")
PREVIEW_OPERATOR_LEAK = re.compile(r"""href\s*=\s*["'](?:/admin|/internal|/operator)""", re.IGNORECASE)


def check_web_html_accessibility(snap: RepoSnapshot) -> tuple[str, list[str]]:
    html_files = [
        p for p in snap.files()
        if p.suffix.casefold() in HTML_SUFFIXES and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
    ]
    if not html_files:
        return "NOT_APPLICABLE", ["No HTML template files in repository"]
    parser = get_ts_parser("html")
    findings: list[str] = []
    for relative in html_files:
        pf = snap.parse(relative, "html" if parser else None)
        if not pf:
            continue
        if pf.tree is not None:
            has_body = False
            has_main = False
            for n in walk_nodes(pf.tree.root_node):
                if n.type == "start_tag":
                    tag_txt = node_text(n, pf.raw)
                    low = tag_txt.casefold()
                    if low.startswith("<img") and "alt=" not in low:
                        findings.append(f"{pf.posix}:{node_line(n)}: <img> element missing alt attribute")
                    if low.startswith("<html") and "lang=" not in low:
                        findings.append(f"{pf.posix}:{node_line(n)}: <html> element missing lang attribute")
                    if low.startswith("<body"):
                        has_body = True
                    if low.startswith("<main") or 'role="main"' in low:
                        has_main = True
                    if "javascript:" in low:
                        findings.append(f"{pf.posix}:{node_line(n)}: prohibited javascript: URI in HTML")
            if has_body and not has_main:
                findings.append(f"{pf.posix}: HTML document with <body> is missing <main> landmark")
        else:
            if "<img" in pf.text and "alt=" not in pf.text:
                findings.append(f"{pf.posix}: <img> element missing alt attribute")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_forge_composition(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if ("web" in p.as_posix().casefold() or p.suffix.casefold() in HTML_SUFFIXES)
        and "node_modules" not in p.parts
        and "src/test/" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No web frontend/product modules in repository"]
    findings: list[str] = []
    for p in files:
        posix = p.as_posix()
        if p.name.endswith((".generated.ts", ".generated.css", ".generated.js")):
            pf = snap.parse(p)
            if pf and "AUTO-GENERATED" not in pf.text and "Generated" not in pf.text[:250]:
                findings.append(f"{posix}: generated frontend asset appears hand-edited without generator header")
        if p.suffix.casefold() in HTML_SUFFIXES and "tavall-web-frontend" not in posix and "forge" not in posix.casefold() and "docs/" not in posix:
            pf = snap.parse(p)
            if pf and "<!DOCTYPE html>" in pf.text and "Forge" not in pf.text:
                findings.append(f"{posix}: product module redefines HTML document shell outside tavall-web-frontend / Forge.page")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_web_preview_honesty(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in (HTML_SUFFIXES | JS_TS_SUFFIXES)
        and "node_modules" not in p.parts
        and "src/test/" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No public web templates or JS/TS files in repository"]
    findings: list[str] = []
    for p in files:
        if "admin" in p.as_posix().casefold() or "operator" in p.as_posix().casefold():
            continue
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if PREVIEW_OPERATOR_LEAK.search(line):
                findings.append(f"{pf.posix}:{lineno}: public web page exposes privileged operator/admin link")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_deployment_db_manifests(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.files()
    deploy_files = [p for p in files if len(p.parts) >= 2 and p.parts[-2] == ".tavallcd" and p.name == "deployment.json"]
    sql_files = [p for p in files if p.suffix.casefold() == ".sql"]
    if not deploy_files and not sql_files:
        return "NOT_APPLICABLE", ["No .tavallcd/deployment.json or .sql manifests in repository"]
    findings: list[str] = []
    for relative in deploy_files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            findings.append(f"{relative.as_posix()}: deployment lineage manifest must be a JSON object")
            continue
        for field in ("artifactDigest", "sourceRevision", "generation", "environment"):
            if not data.get(field):
                findings.append(f"{relative.as_posix()}: missing required lineage field {field!r}")
    for relative in sql_files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stmt = line.split("--", 1)[0]
            if ("CREATE ROLE" in stmt.upper() or "ALTER ROLE" in stmt.upper()) and SQL_PRIVILEGE_ESCALATION.search(stmt):
                findings.append(f"{pf.posix}:{lineno}: runtime DB role must not grant SUPERUSER/CREATEDB/CREATEROLE")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_db_environment_naming(snap: RepoSnapshot) -> tuple[str, list[str]]:
    sql_files = [p for p in snap.files() if p.suffix.casefold() == ".sql"]
    if not sql_files:
        return "NOT_APPLICABLE", ["No .sql files in repository"]
    findings: list[str] = []
    for relative in sql_files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stmt = line.split("--", 1)[0]
            m = re.search(r"\bCREATE\s+DATABASE\s+([A-Za-z0-9_]+)", stmt, re.IGNORECASE)
            if m:
                db_name = m.group(1).casefold()
                if not db_name.endswith(("_development", "_staging", "_production", "_test")):
                    findings.append(f"{pf.posix}:{lineno}: database name {db_name!r} must include environment suffix (_development/_staging/_production)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_firewall_loopback(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ops_files = [
        p for p in snap.files()
        if (p.suffix.casefold() in {".service", ".conf", ".cfg", ".yaml", ".yml", ".toml"} or "systemd" in p.as_posix())
        and p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
    ]
    if not ops_files:
        return "NOT_APPLICABLE", ["No service/systemd/config manifests in repository"]
    findings: list[str] = []
    for relative in ops_files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.split("#", 1)[0].strip()
            if not stripped:
                continue
            if relative.suffix == ".service" and re.fullmatch(r"User\s*=\s*root", stripped):
                findings.append(f"{pf.posix}:{lineno}: systemd service must use non-login dedicated user, not User=root")
            if "NOPASSWD: ALL" in stripped or "NOPASSWD:ALL" in stripped:
                findings.append(f"{pf.posix}:{lineno}: blanket NOPASSWD: ALL is prohibited")
            if BIND_ALL_INTERNAL.search(stripped):
                findings.append(f"{pf.posix}:{lineno}: internal Redis/PostgreSQL/NFS service must not bind 0.0.0.0")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_ops_backup_manifest(snap: RepoSnapshot) -> tuple[str, list[str]]:
    manifests = [
        p for p in snap.files()
        if p.suffix == ".json" and "backup" in p.name.casefold()
        and (".tavallcd" in p.parts or "backups" in p.parts)
    ]
    if not manifests:
        return "NOT_APPLICABLE", ["No backup manifest JSON files in repository"]
    findings: list[str] = []
    for relative in manifests:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            findings.append(f"{relative.as_posix()}: backup manifest must be a JSON object")
            continue
        for field in ("id", "consistencyMode", "createdAt", "entries"):
            if field not in data:
                findings.append(f"{relative.as_posix()}: backup manifest missing required field {field!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_secret_literals(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    for relative in snap.files():
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-secret-fixture" in line:
                continue
            for label, pattern in SECRET_LITERAL_PATTERNS:
                if pattern.search(line):
                    if label == "private key header" and re.search(r"\.(?:contains|replace|startsWith|endsWith|indexOf)\s*\(", line):
                        continue
                    findings.append(f"{pf.posix}:{lineno}: detected hardcoded {label}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_plaintext_tavall_urls(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in CODE_SUFFIXES
        and p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source/config files to scan for plaintext Tavall URLs"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-http-fixture" in line:
                continue
            if PLAINTEXT_TAVALL_URL.search(line):
                findings.append(f"{pf.posix}:{lineno}: plaintext http:// Tavall domain URL is prohibited; use https://")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_weak_crypto(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".java", ".py", ".js", ".ts"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "tavall_lint" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source files to scan for weak crypto"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-legacy-crypto" in line:
                continue
            if WEAK_CRYPTO_RE.search(line.split("//", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: weak/broken cryptographic algorithm (MD5/SHA-1/DES/RC4/AES-ECB/TLSv1.0-1.1) is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_oauth_and_tls_guards(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".java", ".py", ".js", ".ts", ".sh", ".yaml", ".yml"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "tavall_lint" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source/config files to scan for OAuth/TLS bypasses"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-tls-fixture" in line:
                continue
            code = line.split("//", 1)[0]
            if OAUTH_TLS_BYPASS_RE.search(code):
                findings.append(f"{pf.posix}:{lineno}: prohibited OAuth implicit/password/plain-PKCE flow or TLS verification bypass")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_shell_injection_and_eval(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "tavall_lint" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No Python/JS/TS source files to scan for shell=True or eval()"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("#", 1)[0] if relative.suffix == ".py" else line.split("//", 1)[0]
            if relative.suffix == ".py" and SHELL_INJECTION_PY_RE.search(code):
                findings.append(f"{pf.posix}:{lineno}: subprocess(..., shell=True) is prohibited; pass explicit argv list")
            if relative.suffix in JS_TS_SUFFIXES and JS_EVAL_RE.search(code):
                findings.append(f"{pf.posix}:{lineno}: eval() / new Function() is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_privacy_no_secret_logs(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".java", ".py", ".js", ".ts"}
        and "src/test/" not in p.as_posix()
        and not p.name.startswith("test_")
        and "tavall_lint" not in p.parts
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source files to scan for secret logging"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "redact" in line.casefold() or "lint:allow-log-fixture" in line:
                continue
            if LOG_SECRET_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: logging sensitive auth/session/secret token is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_release_manifest_signing(snap: RepoSnapshot) -> tuple[str, list[str]]:
    manifests = [
        p for p in snap.files()
        if p.suffix == ".json" and ("release-manifest" in p.name.casefold() or "artifact-manifest" in p.name.casefold())
    ]
    if not manifests:
        return "NOT_APPLICABLE", ["No release/artifact manifest JSON files in repository"]
    findings: list[str] = []
    for relative in manifests:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            findings.append(f"{relative.as_posix()}: release manifest must be a JSON object")
            continue
        for field in ("id", "digest", "sourceRevision", "signature"):
            if not data.get(field):
                findings.append(f"{relative.as_posix()}: release manifest missing required signed field {field!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_dependency_licensing(snap: RepoSnapshot) -> tuple[str, list[str]]:
    pkg_files = [p for p in snap.files() if p.name == "package.json" and "node_modules" not in p.parts]
    if not pkg_files:
        return "NOT_APPLICABLE", ["No package.json files in repository"]
    findings: list[str] = []
    for relative in pkg_files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        for dep_section in ("dependencies", "devDependencies"):
            deps = data.get(dep_section) or {}
            if isinstance(deps, dict):
                for pkg_name, ver in deps.items():
                    if isinstance(ver, str) and ver.strip() in {"*", "latest"}:
                        findings.append(f"{relative.as_posix()}: unpinned wildcard dependency {pkg_name!r}: {ver!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_api_schema_version_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    schemas = [p for p in snap.files() if p.name.endswith(".schema.json")]
    if not schemas:
        return "NOT_APPLICABLE", ["No *.schema.json contract files in repository"]
    findings: list[str] = []
    for relative in schemas:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON schema ({exc})")
            continue
        if not isinstance(data, dict) or "$schema" not in data:
            findings.append(f"{relative.as_posix()}: JSON schema must declare $schema")
        if isinstance(data, dict) and not (data.get("$id") or data.get("title")):
            findings.append(f"{relative.as_posix()}: JSON schema must declare $id or title contract identity")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_shell_scripts_safety(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [
        p for p in snap.files()
        if (p.suffix == ".sh" or (len(p.parts) >= 3 and p.parts[:2] == ("scripts", "ci") and p.suffix == ""))
    ]
    if not scripts:
        return "NOT_APPLICABLE", ["No shell scripts in repository"]
    findings: list[str] = []
    for relative in scripts:
        pf = snap.parse(relative)
        if not pf or not pf.text.startswith("#!"):
            continue
        if "sh" not in pf.text.splitlines()[0]:
            continue
        if not re.search(r"^\s*set\s+-[A-Za-z]*e[A-Za-z]*u", pf.text, re.MULTILINE):
            findings.append(f"{pf.posix}: shell script must enable fail-fast 'set -eu' or 'set -euo pipefail'")
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("#", 1)[0]
            if CURL_PIPE_SH.search(code):
                findings.append(f"{pf.posix}:{lineno}: piping curl/wget directly to shell is prohibited")
            if FIND_ROOT.search(code):
                findings.append(f"{pf.posix}:{lineno}: unbounded 'find /' is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


SECRET_ENV_KEY = re.compile(
    r"^(?:export\s+)?(?:Environment\s*=\s*\"?)?([A-Z][A-Z0-9_]*(?:SECRET|PASSWORD|PASSWD|TOKEN|API_KEY|APIKEY|PRIVATE_KEY|ACCESS_KEY))\s*=\s*(.*)$"
)
SECRET_ENV_PLACEHOLDER = re.compile(r"^[\"']?(?:|/[^\s\"']*|<[^>]*>|\$\{[^}]*\}|\$[A-Z_][A-Z0-9_]*|\*+|x+|changeme|redacted|REDACTED|example[-_a-z]*|placeholder[-_a-z]*|dummy[-_a-z]*|unset|none|null)[\"']?\s*(?:#.*)?$", re.IGNORECASE)
SECRET_ENV_FILE_SUFFIXES = (".env", ".service", ".conf", ".socket", ".target")


def _secret_env_candidate(relative) -> bool:
    name = relative.name
    posix = relative.as_posix()
    if "src/test/" in posix or "/fixtures/" in posix or name.startswith("test_"):
        return False
    return (
        name.endswith(SECRET_ENV_FILE_SUFFIXES)
        or ".env." in name
        or name == ".env"
        or ".service.d/" in posix
        or posix.startswith(".tavallcd/")
    )


def check_secret_env_plaintext(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Secrets reach services only as systemd encrypted credentials (owner 2026-12-10).

    A tracked env file, systemd unit/drop-in or CD manifest that assigns a literal value to a
    secret-named key ships a plaintext secret. Placeholders, ${VAR} references and absolute paths to
    secret files are allowed.
    """
    files = [p for p in snap.files() if _secret_env_candidate(p)]
    if not files:
        return "NOT_APPLICABLE", ["No tracked env files, systemd units or CD manifests"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "lint:allow-secret-fixture" in line:
                continue
            match = SECRET_ENV_KEY.match(stripped)
            if match and not SECRET_ENV_PLACEHOLDER.match(match.group(2).strip()):
                findings.append(
                    f"{pf.posix}:{lineno}: {match.group(1)} is a plaintext secret; seal it with systemd-creds and "
                    "load it with LoadCredentialEncrypted="
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


CLOUD_PRIVATE_TRAFFIC_SUFFIXES = frozenset({
    ".java", ".kt", ".py", ".sh", ".bash", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".json", ".yaml", ".yml", ".toml", ".properties", ".conf", ".cfg", ".service", ".env", ".xml",
})
CLOUD_TAVALL_PRIVATE_PATH_PATTERN = (
    r"/(?:node-enrollment|control|internal|"
    r"api/(?:cloud|internal|admin|staff|control|node|executor|agent|artifact|deploy|db|database|gateway)|"
    r"artifact|deploy|deployment|db|database|rpc|grpc|mesh|tunnel|broker|executor|agent|transfer|sync|gateway)(?:/|\b)"
)
CLOUD_TAVALL_PRIVATE_URL_RE = re.compile(
    r"https?://cloud\.tavall\.org" + CLOUD_TAVALL_PRIVATE_PATH_PATTERN,
    re.IGNORECASE,
)
CLOUD_TAVALL_PRIVATE_ASSIGN_RE = re.compile(
    r"(?:ENROLL_BASE|enrollment|control(?:Url|Endpoint|Host)|transport(?:Url|Endpoint)|"
    r"artifact(?:Url|Endpoint)|deployment(?:Url|Endpoint)|dbProxy|gateway(?:Url|Endpoint)|"
    r"executor(?:Url|Endpoint)|agent(?:Url|Endpoint)|mesh(?:Url|Endpoint)|publicBaseUrl)"
    r"[^\n]*cloud\.tavall\.org",
    re.IGNORECASE,
)
CLOUD_TAVALL_VHOST_RE = re.compile(r"\b(?:ServerName|server_name)\s+cloud\.tavall\.org\b", re.IGNORECASE)
CLOUD_TAVALL_PROXY_PASS_RE = re.compile(
    r"^\s*(?:ProxyPass|ProxyPassReverse|proxy_pass)\s+" + CLOUD_TAVALL_PRIVATE_PATH_PATTERN,
    re.IGNORECASE,
)


def check_no_cloud_tavall_private_traffic(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Prohibit routing private/internal Tavall traffic through public cloud.tavall.org (owner 2026-12-25)."""
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in CLOUD_PRIVATE_TRAFFIC_SUFFIXES
        and p.parts[:1] not in {("docs",), ("evidence",), (".tavallai",)}
        and "node_modules" not in p.parts
        and "src/test/" not in p.as_posix()
        and "src/e2e/" not in p.as_posix()
        and not p.name.startswith("test_")
        and not p.name.endswith("Test.java")
    ]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source/config files to scan for cloud.tavall.org private traffic"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf or "cloud.tavall.org" not in pf.text.casefold():
            continue
        is_cloud_vhost = relative.suffix.casefold() in {".conf", ".cfg"} and bool(CLOUD_TAVALL_VHOST_RE.search(pf.text))
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//", "*", "/*")) or "lint:allow-cloud-tavall-public-surface" in line:
                continue
            code = line.split("#", 1)[0] if relative.suffix.casefold() in {".sh", ".bash", ".py", ".conf", ".cfg", ".yaml", ".yml", ".toml", ".properties", ".env", ".service"} else line
            if CLOUD_TAVALL_PRIVATE_URL_RE.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: cloud.tavall.org must not handle private/internal traffic; "
                    "route over Tavall VPC, Nebula overlay, custom gateway, or Ephemeral PQ Transport"
                )
            elif CLOUD_TAVALL_PRIVATE_ASSIGN_RE.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: cloud.tavall.org cannot serve private control, enrollment or transport. "
                    "use Tavall VPC, Nebula overlay, or custom gateway endpoints"
                )
            elif is_cloud_vhost and CLOUD_TAVALL_PROXY_PASS_RE.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: cloud.tavall.org vhost must not reverse-proxy private/internal path; "
                    "restrict to private VPC/overlay gateways"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


WEB_DB_SEC_OPS_ENGINES = {
    "web-html-a11y": check_web_html_accessibility,
    "web-forge-composition": check_web_forge_composition,
    "web-preview-honesty": check_web_preview_honesty,
    "deployment-db-manifests": check_deployment_db_manifests,
    "db-env-naming": check_db_environment_naming,
    "ops-firewall-loopback": check_ops_firewall_loopback,
    "ops-backup-manifest": check_ops_backup_manifest,
    "secret-literals": check_secret_literals,
    "secret-env-plaintext": check_secret_env_plaintext,
    "plaintext-tavall-urls": check_plaintext_tavall_urls,
    "security-no-cloud-tavall-private-traffic": check_no_cloud_tavall_private_traffic,
    "weak-crypto": check_weak_crypto,
    "oauth-tls-guards": check_oauth_and_tls_guards,
    "shell-injection-eval": check_shell_injection_and_eval,
    "privacy-no-secret-logs": check_privacy_no_secret_logs,
    "release-manifest-signing": check_release_manifest_signing,
    "dependency-licensing": check_dependency_licensing,
    "api-schema-contract": check_api_schema_version_contract,
    "shell-scripts-safety": check_shell_scripts_safety,
}
