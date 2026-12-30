"""Database outage resistance engines (owner direction 2026-11-26 and 2026-12-13 P0 Resilience).

Authority: REGISTRIES_CACHES_AND_REPOSITORIES.md "Database Outage Resistance".

- data.operation-classification-fail-closed: authority-critical code (settlement, ownership, credentials,
  permissions, leases, unique claims) never declares an offline-acceptable DataOperationClass, and every
  MutationRecord.builder() chain states its classification.
- runtime.db-outage-non-restarting-health: liveness checks never depend on a database, so an outage
  degrades a service instead of restarting it.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

from tavall_lint.ast_helpers import RepoSnapshot

ALLOW_CLASSIFICATION = "lint:allow-offline-classification"
ALLOW_LIVENESS = "lint:allow-db-liveness"

OFFLINE_CLASS = re.compile(r"\bDataOperationClass\s*\.\s*(LOCALLY_AUTHORITATIVE|APPEND_ONLY|OPTIMISTICALLY_MERGEABLE)\b")
AUTHORITY_CRITICAL = re.compile(
    r"(payment|settle|invoice|billing|payout|refund|wallet|balance|ownership|transfer|passkey|credential"
    r"|permission|authoriz|entitlement|lease|uniqueclaim|unique_claim|reservation)", re.I)
BUILDER_CHAIN = re.compile(r"MutationRecord\s*\.\s*builder\s*\(\s*\)(?P<chain>[^;]*?)\.build\s*\(\s*\)", re.S)
RESILIENCE_DEFINITION = re.compile(r"(^|/)tavall-database-resilience(-api)?/")

LIVENESS_MARKER = re.compile(r"(LivenessState|@Liveness\b|\bclass\s+\w*Liveness\w*|\b(isLive|liveness|livenessCheck)\s*\()")
DATABASE_CALL = re.compile(
    r"(\bDataSource\b|\bgetConnection\s*\(|\bEntityManager\b|\bJdbcTemplate\b|\bIRedisDatabase\b|\bIDatabase\b"
    r"|\.isValid\s*\(|\"jdbc:|\bIAuthorityProbe\b|\bprobe\s*\(\s*\)\s*\.\s*reachable)")
SPRING_CONFIG = re.compile(r"(^|/)application[^/]*\.(ya?ml|properties)$")
DATABASE_INDICATOR = re.compile(r"\b(db|redis|mongo|datasource|database|jdbc|r2dbc)\b", re.I)


def _liveness_database_include(posix: str, text: str) -> int | None:
    """Line of a liveness health-group include that names a database indicator, if any."""
    lines = text.splitlines()
    if posix.endswith(".properties"):
        for number, line in enumerate(lines, 1):
            key, _, value = line.partition("=")
            if "group.liveness.include" in key and DATABASE_INDICATOR.search(value):
                return number
        return None
    liveness_indent: int | None = None
    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        if liveness_indent is not None and indent <= liveness_indent:
            liveness_indent = None
        if line.strip().startswith("liveness:"):
            liveness_indent = indent
            continue
        if liveness_indent is not None and line.strip().startswith("include:") and DATABASE_INDICATOR.search(line.split(":", 1)[1]):
            return number
    return None


def _code(text: str) -> str:
    """Drops // and /* */ comments so prose about classes never counts as a declaration."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def _line(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def check_data_operation_classification(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    applicable = False
    for path in snap.java_files(main_only=False):
        posix = path.as_posix()
        pf = snap.parse(path)
        if pf is None or ("DataOperationClass" not in pf.text and "MutationRecord" not in pf.text):
            continue
        applicable = True
        if RESILIENCE_DEFINITION.search(posix) or ALLOW_CLASSIFICATION in pf.text:
            continue
        code = _code(pf.text)
        identity = PurePosixPath(posix).with_suffix("").as_posix()
        if AUTHORITY_CRITICAL.search(identity):
            for match in OFFLINE_CLASS.finditer(code):
                findings.append(f"{posix}:{_line(code, match.start())}: authority-critical code declares offline-acceptable "
                                f"DataOperationClass.{match.group(1)}; use GLOBALLY_AUTHORITY_REQUIRED (fails closed offline)")
        for match in BUILDER_CHAIN.finditer(code):
            if ".operationClass(" not in re.sub(r"\s+", "", match.group("chain")):
                findings.append(f"{posix}:{_line(code, match.start())}: MutationRecord.builder() chain does not declare "
                                f".operationClass(...); every durable mutation states its classification")
    if not applicable:
        return "NOT_APPLICABLE", ["No DataOperationClass or MutationRecord usage in repository"]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_db_outage_non_restarting_health(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    applicable = False
    for path in snap.java_files(main_only=True):
        pf = snap.parse(path)
        if pf is None:
            continue
        code = _code(pf.text)
        if not LIVENESS_MARKER.search(code):
            continue
        applicable = True
        if ALLOW_LIVENESS in pf.text:
            continue
        database = DATABASE_CALL.search(code)
        if database:
            findings.append(f"{pf.posix}:{_line(code, database.start())}: liveness check depends on a database "
                            f"({database.group(1).strip()}); report outages through readiness/degraded status instead")
    for path in snap.files():
        if not SPRING_CONFIG.search(path.as_posix()):
            continue
        pf = snap.parse(path)
        if pf is None or "liveness" not in pf.text.lower():
            continue
        applicable = True
        if ALLOW_LIVENESS in pf.text:
            continue
        line = _liveness_database_include(pf.posix, pf.text)
        if line is not None:
            findings.append(f"{pf.posix}:{line}: liveness health group includes a database "
                            f"indicator; database outages must not restart the service")
    if not applicable:
        return "NOT_APPLICABLE", ["No liveness checks in repository"]
    return ("FINDINGS", findings) if findings else ("PASS", [])


DATA_RESILIENCE_ENGINES = {
    "data-operation-classification": check_data_operation_classification,
    "db-outage-non-restarting-health": check_db_outage_non_restarting_health,
}
