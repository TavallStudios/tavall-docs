"""Wave 2 skills-to-lint deterministic engines.

Owner direction 2026-12-11: replace standing skill invariants with machine-checked
Tavall Lint rules anchored to governing docs/quality/ sections.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot


# --- 1. java.test-no-self-mock-subject -------------------------------------------------------

TEST_FILE_SUFFIX = re.compile(r"([A-Z][A-Za-z0-9_]*)Test\.java$")


def check_java_test_no_self_mock(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """TESTING_AND_GIT.md Real Behavior First: never mock the concrete class under test."""
    test_files = [
        p for p in snap.files()
        if p.suffix == ".java" and "src/test/" in p.as_posix() and TEST_FILE_SUFFIX.search(p.name)
    ]
    if not test_files:
        return "NOT_APPLICABLE", ["No Java *Test.java files under src/test/"]
    findings: list[str] = []
    for relative in test_files:
        m = TEST_FILE_SUFFIX.search(relative.name)
        if not m:
            continue
        subject = m.group(1)
        if subject.endswith("Simulation"):
            subject = subject[: -len("Simulation")]
        if not subject:
            continue
        pf = snap.parse(relative)
        if not pf or "lint:allow-self-mock" in pf.text:
            continue
        mock_call = re.compile(rf"\b(?:Mockito\.)?mock\s*\(\s*{re.escape(subject)}\.class\b")
        mock_annot = re.compile(rf"@Mock(?:\([^)]*\))?\s+(?:private|protected|public)?\s*(?:final\s+)?{re.escape(subject)}\b")
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if mock_call.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: {relative.name} mocks its own subject `{subject}`; "
                    "instantiate the real production class instead"
                )
        for m_ann in mock_annot.finditer(pf.text):
            lineno = pf.text.count("\n", 0, m_ann.start()) + 1
            findings.append(
                f"{pf.posix}:{lineno}: @Mock field mocks test subject `{subject}`; "
                "exercise the real production class with real collaborators"
            )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 2. ci.no-gha-cd-deploy-or-check-bypass --------------------------------------------------

GHA_CD_BYPASS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\btavall\s+service\s+(?:deploy|cd)\b"), "must not invoke Tavall CD deployment directly from GitHub Actions"),
    (re.compile(r"\bsystemctl\s+(?:restart|reload|start|stop)\s+tavall-"), "must not mutate Tavall systemd services from GitHub Actions"),
    (re.compile(r"\bgh\s+api\b[^\n]*/check-runs\b"), "must not synthesize Tavall CI GitHub Check runs outside Tavall GitHub Bot"),
)


def check_ci_no_gha_cd_bypass(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """CI_CD.md GitHub boundary: GitHub Actions is extra build/test compute only, never CD/Check authority."""
    workflows = [
        p for p in snap.files()
        if len(p.parts) >= 3 and p.parts[:2] == (".github", "workflows") and p.suffix.casefold() in {".yml", ".yaml"}
    ]
    if not workflows:
        return "NOT_APPLICABLE", ["No .github/workflows/ files in repository"]
    findings: list[str] = []
    for relative in workflows:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for pat, reason in GHA_CD_BYPASS_PATTERNS:
                if pat.search(line):
                    findings.append(f"{pf.posix}:{lineno}: GitHub Actions workflow {reason}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 3. ops.nlew-no-conflation-or-host-path --------------------------------------------------

NLEW_HOST_PATH = re.compile(r"(?:/srv/dev-storage/|/srv/storage-\d+/|/home/[a-zA-Z0-9_-]+/)")
NLEW_LANE_PARENT = re.compile(r"\b(?:parentLaneId|laneParentId|setParentLane|lane_parent_id)\b")


def check_ops_nlew_no_conflation(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """NLEW_AND_SERVICE_OWNERSHIP.md Prohibited Anti-Patterns: no /srv host paths in env defs or lane-as-env-parent."""
    candidates = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and (
            ".tavallcd" in p.parts
            or (
                p.suffix.casefold() in {".yaml", ".yml", ".json", ".java"}
                and re.search(r"(?:nlew|environment[-_]?def|env[-_]?def)", p.as_posix(), re.I)
            )
        )
    ]
    if not candidates:
        return "NOT_APPLICABLE", ["No NLEW/environment definition or .tavallcd manifests in repository"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if not pf or "lint:allow-nlew-host-path" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue
            if NLEW_HOST_PATH.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: host-leaking path in environment definition; "
                    "use logical volume names managed by Tavall Cloud Nodes"
                )
            if NLEW_LANE_PARENT.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: lane must not be modeled as parent of an environment; "
                    "keep Node, Lane, Environment, and Workspace distinct with explicit typed references"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 4. ops.no-prod-to-dev-fallback ----------------------------------------------------------

PROD_CONTEXT = re.compile(r"\bPRODUCTION\b|\"environment\"\s*:\s*\"prod|environment:\s*prod", re.I)
DEV_FALLBACK = re.compile(
    r"(?:fallback(?:Environment|Target|Slot|Env)?|secondaryTarget)\s*[:=]\s*['\"]?(?:DEVELOPMENT|dev-storage|dev)\b",
    re.I,
)


def check_ops_no_prod_to_dev_fallback(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md §3.2 + Service Router policy: PRODUCTION never falls back to DEVELOPMENT."""
    candidates = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and p.suffix.casefold() in {".yaml", ".yml", ".json", ".properties", ".toml", ".java"}
        and (
            ".tavallcd" in p.parts
            or re.search(r"(?:router|fallback|deploy|service[-_]?route|production|prod)", p.as_posix(), re.I)
        )
    ]
    if not candidates:
        return "NOT_APPLICABLE", ["No deployment/router/fallback manifests in repository"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if not pf or "lint:allow-dev-fallback" in pf.text:
            continue
        if not PROD_CONTEXT.search(pf.text):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or stripped.startswith("//"):
                continue
            if DEV_FALLBACK.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: PRODUCTION deployment/router config must never fall back to DEVELOPMENT"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 5. db.no-app-runtime-schema-owner-role --------------------------------------------------

APP_DB_OWNER_ROLE = re.compile(
    r"(?:DB_USER|POSTGRES_USER|spring\.datasource\.username|datasource\.username)\s*[:=]\s*['\"]?"
    r"(?:postgres|[a-z0-9_-]+_(?:owner|migrator|admin|superuser))\b",
    re.I,
)


def check_db_no_app_schema_owner_role(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md §4.2: app runtimes never use schema-owner/migration DB roles."""
    candidates = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and not re.search(r"(?:migrat|flyway|liquibase|schema[-_]?init|ddl)", p.as_posix(), re.I)
        and (
            p.name.startswith("application")
            or p.suffix.casefold() in {".service", ".conf", ".properties", ".yml", ".yaml"}
            or p.name.endswith(".env.example")
        )
    ]
    if not candidates:
        return "NOT_APPLICABLE", ["No application runtime database config files in repository"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if not pf or "lint:allow-migration-role" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if APP_DB_OWNER_ROLE.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: application runtime config uses schema-owner/superuser DB role; "
                    "use least-privilege <service>_<environment> runtime role"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 6. db.expand-contract-blue-green-migrations ---------------------------------------------

BREAKING_DDL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bDROP\s+TABLE\b", re.I), "DROP TABLE breaks running blue/green generation"),
    (re.compile(r"\bDROP\s+COLUMN\b", re.I), "DROP COLUMN breaks running blue/green generation"),
    (re.compile(r"\bRENAME\s+(?:TABLE|COLUMN)\b", re.I), "RENAME TABLE/COLUMN breaks running blue/green generation"),
    (re.compile(r"\bALTER\s+COLUMN\b[^\n;]*\b(?:SET\s+DATA\s+)?TYPE\b", re.I), "ALTER COLUMN TYPE breaks running blue/green generation"),
    (re.compile(r"\bADD\s+COLUMN\b(?![^\n;]*\bDEFAULT\b)[^\n;]*\bNOT\s+NULL\b", re.I), "ADD COLUMN NOT NULL without DEFAULT breaks running blue/green generation"),
)


def check_db_expand_contract_migrations(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md §6.2: SQL migrations must preserve expand/contract blue/green compatibility."""
    migrations = [
        p for p in snap.files()
        if p.suffix.casefold() == ".sql"
        and "src/test/" not in p.as_posix()
        and (
            "migration" in p.as_posix().casefold()
            or re.match(r"^V\d+__", p.name)
        )
    ]
    if not migrations:
        return "NOT_APPLICABLE", ["No SQL migration files in repository"]
    findings: list[str] = []
    for relative in migrations:
        pf = snap.parse(relative)
        if not pf or "lint:allow-contract-phase" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("--", 1)[0].strip()
            if not code:
                continue
            for pat, reason in BREAKING_DDL_PATTERNS:
                if pat.search(code):
                    findings.append(
                        f"{pf.posix}:{lineno}: {reason}; split into expand/promote/contract phases "
                        "(or mark verified drain-phase contract migration with `-- lint:allow-contract-phase`)"
                    )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 7. db.pre-mutation-backup-guard ---------------------------------------------------------

PROD_DB_MUTATION = re.compile(
    r"(?:\bpsql\b[^\n]*(?:ALTER|DROP|UPDATE|DELETE|TRUNCATE|INSERT)\b|\bpg_restore\b|\bflyway\s+migrate\b)",
    re.I,
)
PROD_DB_TARGET = re.compile(r"(?:_production\b|\bprod(?:uction)?\b)", re.I)
BACKUP_GUARD = re.compile(r"(?:\bpg_dump\b|tavall-db-backup|backup_before_mutate|lint:backup-verified-upstream|lint:allow-read-only-db)", re.I)


def check_db_pre_mutation_backup_guard(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """DATABASE_AND_PERSISTENCE_SEPARATION_DESIGN.md §7.1: no production DB mutation script without pre-mutation backup."""
    scripts = [
        p for p in snap.files()
        if p.suffix.casefold() == ".sh"
        and p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
    ]
    if not scripts:
        return "NOT_APPLICABLE", ["No shell scripts in repository"]
    findings: list[str] = []
    for relative in scripts:
        pf = snap.parse(relative)
        if not pf:
            continue
        if not PROD_DB_TARGET.search(pf.text):
            continue
        if BACKUP_GUARD.search(pf.text):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if PROD_DB_MUTATION.search(line):
                findings.append(
                    f"{pf.posix}:{lineno}: production database mutation script lacks pg_dump pre-mutation backup guard"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 8. db.redis-fenced-lease-and-api-boundary -----------------------------------------------

JEDIS_IMPORT = re.compile(r"^\s*import\s+redis\.clients\.jedis\.")
REDIS_EVICTION_POLICY = re.compile(r"^\s*maxmemory-policy\s+(\S+)", re.I)


def check_db_redis_fenced_lease_boundary(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """REGISTRIES_CACHES_AND_REPOSITORIES.md Redis and Distributed State: Redis API/filesystem/noeviction boundaries."""
    files = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and (
            p.suffix == ".java"
            or p.name in {"build.gradle", "build.gradle.kts"}
            or (p.suffix == ".conf" and "redis" in p.name.casefold())
        )
    ]
    if not files:
        return "NOT_APPLICABLE", ["No Java, Gradle, or Redis config files in repository"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        posix_cf = pf.posix.casefold()
        if "tavall-filesystem" in posix_cf:
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                if re.search(r"\b(?:tavall-database-redis|redis\.clients\.jedis|io\.lettuce\.core|IRedisDatabase)\b", line):
                    findings.append(
                        f"{pf.posix}:{lineno}: tavall-filesystem must never depend on Redis"
                    )
        if relative.suffix == ".java" and "tavall-database-redis" not in posix_cf:
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                if JEDIS_IMPORT.match(line):
                    findings.append(
                        f"{pf.posix}:{lineno}: direct Jedis import outside tavall-database-redis; "
                        "compile against tavall-database-redis-api (IRedisDatabase) instead"
                    )
        if relative.suffix == ".conf" and "redis" in relative.name.casefold() and re.search(r"(?:lease|fenc|lock|coord)", pf.text, re.I):
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                m = REDIS_EVICTION_POLICY.match(line)
                if m and m.group(1).casefold() != "noeviction":
                    findings.append(
                        f"{pf.posix}:{lineno}: Redis lease/fencing config must set `maxmemory-policy noeviction` (got `{m.group(1)}`)"
                    )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 9. security.mcp-server-side-account-owner-check -----------------------------------------

MCP_CALLER_OWNED_PARAM = re.compile(
    r"""(?:getParameter|argument|args\.get|request\.get|arguments\[)\s*\(\s*["'](?:accountId|ownerAccountId|workspaceRoot|repoPath)["']"""
    r"""|["'](?:accountId|ownerAccountId|workspaceRoot)["']\s*:\s*\{[^}]*"type"\s*:\s*"string" """,
    re.VERBOSE,
)
PATH_TRAVERSAL_API = re.compile(r"\.resolve\s*\(\s*(?:hint|sourceHint|relPath|filePath|userPath)\b")


def check_security_mcp_account_owner_check(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """WEB_ARCHITECTURE.md Security Consumers: MCP handlers derive Account identity server-side and guard path traversal."""
    candidates = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and p.suffix.casefold() in {".java", ".py", ".ts", ".js"}
        and re.search(r"(?:mcp|code[-_]?help)", p.as_posix(), re.I)
    ]
    if not candidates:
        return "NOT_APPLICABLE", ["No MCP handler/tool source files in repository"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if not pf or "lint:allow-mcp-param" in pf.text:
            continue
        has_norm_guard = ".normalize()" in pf.text and ".startsWith(" in pf.text
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0].split("#", 1)[0]
            if MCP_CALLER_OWNED_PARAM.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: MCP tool/handler must not accept caller-supplied accountId/workspaceRoot; "
                    "derive Account identity and repository checkout server-side"
                )
            if PATH_TRAVERSAL_API.search(code) and not has_norm_guard:
                findings.append(
                    f"{pf.posix}:{lineno}: MCP path resolution lacks .normalize() + .startsWith() traversal guard"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 10. mc.platform-layer-isolation ---------------------------------------------------------

BUKKIT_PAPER_IMPORT = re.compile(r"^\s*import\s+(?:org\.bukkit|io\.papermc|net\.minecraft)\.")
VELOCITY_IMPORT = re.compile(r"^\s*import\s+com\.velocitypowered\.")


def check_mc_platform_layer_isolation(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """MODULE_SEPARATION.md §3: keep Paper, Velocity, and shared Minecraft API/framework layers strictly isolated."""
    mc_java = [
        p for p in snap.files()
        if p.suffix == ".java"
        and "src/test/" not in p.as_posix()
        and re.search(r"(?:velocity|paper|bukkit|minecraft-api|mc-api|mc-framework)", p.as_posix(), re.I)
    ]
    if not mc_java:
        return "NOT_APPLICABLE", ["No Paper/Velocity/Minecraft platform-layered Java modules in repository"]
    findings: list[str] = []
    for relative in mc_java:
        pf = snap.parse(relative)
        if not pf:
            continue
        posix_cf = pf.posix.casefold()
        is_velocity = "velocity" in posix_cf
        is_paper = "paper" in posix_cf or "bukkit" in posix_cf
        is_shared_api = any(tok in posix_cf for tok in ("minecraft-api", "mc-api", "mc-framework"))
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if is_velocity and not is_paper and BUKKIT_PAPER_IMPORT.match(line):
                findings.append(f"{pf.posix}:{lineno}: Velocity module must not import Bukkit/Paper APIs")
            if is_paper and not is_velocity and VELOCITY_IMPORT.match(line):
                findings.append(f"{pf.posix}:{lineno}: Paper/Bukkit module must not import Velocity APIs")
            if is_shared_api and not is_paper and not is_velocity:
                if BUKKIT_PAPER_IMPORT.match(line) or VELOCITY_IMPORT.match(line):
                    findings.append(f"{pf.posix}:{lineno}: shared Minecraft API/framework must stay platform-neutral")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 11. mc.no-blocking-io-on-main-thread ----------------------------------------------------

MAIN_THREAD_ENTRY = re.compile(r"(?:@EventHandler\b|\bvoid\s+on(?:Enable|Disable)\s*\(|\brunTask\s*\()")
BLOCKING_IO_CALL = re.compile(
    r"(?:\bDriverManager\.getConnection\s*\(|\bHttpClient\b[^\n]*\.send\s*\(|\.openConnection\s*\(|\bThread\.sleep\s*\()"
)


def check_mc_no_blocking_io_main_thread(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """VALIDATION_FALLBACKS_AND_ANTI_PATTERNS.md Direct Thread Ownership Pattern: no blocking I/O on Paper/Bukkit main thread."""
    mc_java = [
        p for p in snap.files()
        if p.suffix == ".java" and "src/test/" not in p.as_posix()
    ]
    bukkit_files = []
    for relative in mc_java:
        pf = snap.parse(relative)
        if pf and BUKKIT_PAPER_IMPORT.search(pf.text):
            bukkit_files.append(pf)
    if not bukkit_files:
        return "NOT_APPLICABLE", ["No Bukkit/Paper Java files in repository"]
    findings: list[str] = []
    for pf in bukkit_files:
        if "lint:allow-main-thread-io" in pf.text:
            continue
        lines = pf.text.splitlines()
        in_main_block = False
        brace_depth = 0
        seen_open_brace = False
        for lineno, line in enumerate(lines, 1):
            code = line.split("//", 1)[0]
            if not in_main_block and MAIN_THREAD_ENTRY.search(code):
                in_main_block = True
                brace_depth = 0
                seen_open_brace = False
            if in_main_block:
                opens = code.count("{")
                closes = code.count("}")
                if opens:
                    seen_open_brace = True
                brace_depth += opens - closes
                if BLOCKING_IO_CALL.search(code):
                    findings.append(
                        f"{pf.posix}:{lineno}: blocking I/O or Thread.sleep on Paper/Bukkit main thread; "
                        "offload storage/network work asynchronously"
                    )
                if seen_open_brace and brace_depth <= 0:
                    in_main_block = False
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 12. agent.plugin-agent-schema-contract --------------------------------------------------

FRONTMATTER_NAME = re.compile(r"(?m)^name:\s*\S+")
FRONTMATTER_DESC = re.compile(r"(?m)^description:\s*\S+")


def check_agent_plugin_schema_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """AGENT_ARCHITECTURE.md §7: validate plugin agent.json id match and SKILL.md YAML frontmatter."""
    agent_files = [
        p for p in snap.files()
        if len(p.parts) >= 3 and p.parts[0] == "agents" and (p.name == "agent.json" or p.name == "SKILL.md")
    ]
    if not agent_files:
        return "NOT_APPLICABLE", ["No Tavall plugin agents/*/agent.json or SKILL.md files in repository"]
    findings: list[str] = []
    for relative in agent_files:
        pf = snap.parse(relative)
        if not pf:
            findings.append(f"{relative.as_posix()}: unreadable plugin metadata file")
            continue
        if relative.name == "agent.json" and len(relative.parts) == 3:
            expected_id = relative.parts[1]
            try:
                data = json.loads(pf.text)
            except json.JSONDecodeError as exc:
                findings.append(f"{pf.posix}: invalid agent.json ({exc})")
                continue
            valid_ids = {expected_id}
            if expected_id.startswith("third-party-"):
                valid_ids.add(expected_id[len("third-party-"):])
            if not isinstance(data, dict) or data.get("id") not in valid_ids:
                findings.append(
                    f"{pf.posix}: agent.json `id` ({data.get('id') if isinstance(data, dict) else None!r}) "
                    f"must match directory name `{expected_id}`"
                )
        elif relative.name == "SKILL.md":
            if not pf.text.startswith("---\n"):
                findings.append(f"{pf.posix}: SKILL.md missing required YAML frontmatter")
                continue
            end_idx = pf.text.find("\n---", 4)
            if end_idx == -1:
                findings.append(f"{pf.posix}: SKILL.md has unterminated YAML frontmatter")
                continue
            fm = pf.text[4:end_idx]
            if not FRONTMATTER_NAME.search(fm):
                findings.append(f"{pf.posix}: SKILL.md frontmatter missing `name`")
            if not FRONTMATTER_DESC.search(fm):
                findings.append(f"{pf.posix}: SKILL.md frontmatter missing `description`")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 13. thirdparty.plugin-package-provenance ------------------------------------------------

PROVENANCE_KEYS = ("source", "vendor", "upstream", "repository", "version", "homepage")


def check_thirdparty_plugin_provenance(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """THIRD_PARTY_TOOL_BOUNDARIES.md Canonical Wrapper Rule: third-party plugin units keep provenance and no Tavall-owned skills."""
    tp_files = [
        p for p in snap.files()
        if len(p.parts) >= 2 and p.parts[0] == "agents" and p.parts[1].startswith("third-party-")
    ]
    if not tp_files:
        return "NOT_APPLICABLE", ["No agents/third-party-* packages in repository"]
    findings: list[str] = []
    units = sorted({p.parts[1] for p in tp_files})
    for unit in units:
        unit_files = [p for p in tp_files if p.parts[1] == unit]
        # 1. Forbid misplaced Tavall-owned skills inside third-party packages
        for p in unit_files:
            if p.name == "SKILL.md" and len(p.parts) >= 2 and p.parts[-2].startswith("tavall-"):
                findings.append(
                    f"{p.as_posix()}: Tavall-owned skill `{p.parts[-2]}` must not live inside third-party package `{unit}`"
                )
        # 2. Require provenance metadata in agent.json or package/package.json
        prov_found = False
        for meta_rel in (Path("agents") / unit / "agent.json", Path("agents") / unit / "package" / "package.json"):
            meta_abs = snap.root / meta_rel
            if meta_abs.is_file():
                try:
                    data = json.loads(meta_abs.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if isinstance(data, dict) and any(k in data and data[k] for k in PROVENANCE_KEYS):
                    prov_found = True
                    break
        if not prov_found:
            findings.append(
                f"agents/{unit}: third-party package missing vendor/source/version provenance metadata in agent.json or package/package.json"
            )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 14. security.no-disabled-auth-bypass ----------------------------------------------------

AUTH_BYPASS_FLAG = re.compile(
    r"(?:\b(?:DISABLE_AUTH|SKIP_AUTH|AUTH_DISABLED|BYPASS_AUTH)\s*[:=]\s*['\"]?true\b"
    r"|\bverifyToken\s*=\s*false\b)",
    re.I,
)
STAFF_PERMIT_ALL = re.compile(
    r"""(?:requestMatchers|antMatchers)\s*\([^)]*["']/(?:api/)?(?:staff|admin)\b[^)]*\)\s*\.permitAll\s*\(""",
    re.I,
)


def check_security_no_disabled_auth_bypass(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """WEB_ARCHITECTURE.md Security Consumers: never disable auth checks or permitAll() on staff/admin routes."""
    candidates = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",)
        and "src/test/" not in p.as_posix()
        and p.suffix.casefold() in {".java", ".yaml", ".yml", ".json", ".properties", ".ts", ".js", ".env"}
    ]
    if not candidates:
        return "NOT_APPLICABLE", ["No production source or config files in repository"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if not pf or "lint:allow-test-auth-bypass" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0].split("#", 1)[0]
            if AUTH_BYPASS_FLAG.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: auth-bypass flag is prohibited in production source/config; "
                    "use authorized development identity fixtures instead"
                )
            if STAFF_PERMIT_ALL.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: staff/admin endpoint must not use permitAll(); "
                    "enforce Tavall Account authorization"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- 15. web.no-standalone-product-web-jar ---------------------------------------------------

STANDALONE_WEB_JAR = re.compile(
    r"""(?:\bid\s*\(\s*["'](?:application|org\.springframework\.boot|com\.github\.johnrengelman\.shadow|com\.gradleup\.shadow)["']\s*\)"""
    r"""|\b(?:bootJar|shadowJar)\s*\{)""",
)


def check_web_no_standalone_product_jar(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """MODULE_SEPARATION.md §8.4: product Web modules compose inside shared tavall-web-app, never standalone Web JARs."""
    gradle_files = [
        p for p in snap.files()
        if p.name in {"build.gradle", "build.gradle.kts"}
        and re.search(r"(?:-web-frontend\b|tavall-web-[a-z0-9-]+)", p.as_posix(), re.I)
        and not re.search(r"tavall-web-(?:app|runtime)\b", p.as_posix(), re.I)
    ]
    if not gradle_files:
        return "NOT_APPLICABLE", ["No product Web frontend Gradle modules in repository"]
    findings: list[str] = []
    for relative in gradle_files:
        pf = snap.parse(relative)
        if not pf or "lint:allow-standalone-web-jar" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if STANDALONE_WEB_JAR.search(code):
                findings.append(
                    f"{pf.posix}:{lineno}: product Web module must not package a standalone executable JAR; "
                    "mount inside shared tavall-web-app composition"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


SKILLS_WAVE2_ENGINES = {
    "java-test-no-self-mock": check_java_test_no_self_mock,
    "ci-no-gha-cd-bypass": check_ci_no_gha_cd_bypass,
    "ops-nlew-no-conflation": check_ops_nlew_no_conflation,
    "ops-no-prod-to-dev-fallback": check_ops_no_prod_to_dev_fallback,
    "db-no-app-schema-owner-role": check_db_no_app_schema_owner_role,
    "db-expand-contract-migrations": check_db_expand_contract_migrations,
    "db-pre-mutation-backup-guard": check_db_pre_mutation_backup_guard,
    "db-redis-fenced-lease-boundary": check_db_redis_fenced_lease_boundary,
    "security-mcp-account-owner-check": check_security_mcp_account_owner_check,
    "mc-platform-layer-isolation": check_mc_platform_layer_isolation,
    "mc-no-blocking-io-main-thread": check_mc_no_blocking_io_main_thread,
    "agent-plugin-schema-contract": check_agent_plugin_schema_contract,
    "thirdparty-plugin-provenance": check_thirdparty_plugin_provenance,
    "security-no-disabled-auth-bypass": check_security_no_disabled_auth_bypass,
    "web-no-standalone-product-jar": check_web_no_standalone_product_jar,
}
