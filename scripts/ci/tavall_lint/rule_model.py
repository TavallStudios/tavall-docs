"""Typed model and runtime validators for the Tavall Lint rule pack, lint map and report.

Language-neutral contracts live under `docs/schemas/`:
- `tavall-lint-rule-pack.schema.json` (`tavall.lint.rule-pack/1`)
- `tavall-rules-lint-map.schema.json` (`tavall.rules.lint-map/1`)
- `tavall-lint-report.schema.json` (`tavall.lint.report/1`)

This module is the Python projection used by the lint tool. It stays stdlib-only
so `scripts/ci/lint_shadow.py` runs without third-party packages.
"""

from __future__ import annotations

from typing import Literal, NotRequired, TypedDict

PACK_SCHEMA = "tavall.lint.rule-pack/1"
MAP_SCHEMA = "tavall.rules.lint-map/1"
REPORT_SCHEMA = "tavall.lint.report/1"

Lifecycle = Literal["binding-ready", "shadow", "binding-external", "retired"]
PolicyStatus = Literal["approved", "proposed", "conflict", "suspended", "retired"]
Severity = Literal["CRITICAL", "ERROR", "WARNING", "REVIEW", "HIGH"]
Recovery = Literal["individual-source", "grouped-recovered", "recovered-individual", "unverified-gap"]
ReportStatus = Literal["PASS", "PASS_WITH_DEBT", "FINDINGS", "INCOMPLETE", "NO_CHECKS_RUN"]
ResultStatus = Literal["PASS", "DEBT", "FINDINGS", "NOT_APPLICABLE", "SKIPPED", "INCOMPLETE", "DEFERRED"]

LIFECYCLES: tuple[str, ...] = ("binding-ready", "shadow", "binding-external", "retired")
POLICY_STATUSES: tuple[str, ...] = ("approved", "proposed", "conflict", "suspended", "retired")
SEVERITIES: tuple[str, ...] = ("CRITICAL", "ERROR", "WARNING", "REVIEW", "HIGH")
RECOVERIES: tuple[str, ...] = ("individual-source", "grouped-recovered", "recovered-individual", "unverified-gap")
RESULT_STATUSES: tuple[str, ...] = ("PASS", "DEBT", "FINDINGS", "NOT_APPLICABLE", "SKIPPED", "INCOMPLETE", "DEFERRED")


class Authority(TypedDict):
    path: str
    section: str
    startLine: int
    endLine: int
    revision: str
    documentSha256: str
    sectionSha256: str


class Rule(TypedDict):
    id: str
    title: str
    owner: str
    policyStatus: PolicyStatus
    lifecycle: Lifecycle
    severity: Severity
    engine: str
    scope: str
    exceptions: str
    categories: list[int]
    authority: Authority
    evidence: NotRequired[str]
    remediation: NotRequired[str]
    blocker: NotRequired[str]


InventoryCategory = TypedDict("InventoryCategory", {
    "category": int,
    "pass": int,
    "recovery": Recovery,
    "policyStatus": str,
    "title": str,
    "rules": list[str],
})


class Inventory(TypedDict):
    status: str
    referencedPasses: int
    lookup: str
    categoryCount: int
    counts: dict[str, object]
    note: str
    groupedPasses: list[dict[str, object]]
    categories: list[InventoryCategory]


class RulePack(TypedDict):
    schema: Literal["tavall.lint.rule-pack/1"]
    mode: Literal["shadow", "strict", "dual"]
    supportedModes: list[str]
    revision: str
    canonicalDesign: str
    baselinePath: str
    inventory: Inventory
    rules: list[Rule]
    policyRevision: str


class LintMapEntry(TypedDict):
    lint: NotRequired[list[str]]
    unchecked: NotRequired[str]


class LintMap(TypedDict):
    schema: Literal["tavall.rules.lint-map/1"]
    description: NotRequired[str]
    rules: dict[str, LintMapEntry]


class DebtFinding(TypedDict):
    baselineId: str
    finding: str
    owner: str
    issueRef: str
    reviewBy: str


class RuleResult(TypedDict):
    id: str
    title: str
    status: ResultStatus
    lifecycle: Lifecycle
    severity: Severity
    engine: str
    durationMs: float
    findings: list[str]
    debtFindings: list[DebtFinding]
    remediation: NotRequired[str]


class BaselineIssues(TypedDict):
    expired: list[str]
    stale: list[str]


class ReportSummary(TypedDict):
    totalEvaluated: int
    executableRules: int
    byStatus: dict[str, int]
    verdictByStatus: dict[str, int]


class LintReport(TypedDict):
    schema: Literal["tavall.lint.report/1"]
    mode: Literal["shadow", "strict"]
    rulePackSha256: str
    policyRevision: str
    sourceRoot: str
    sourceRevision: str
    sourceDirty: bool
    inventoryCoverage: dict[str, list[int]]
    moduleScope: NotRequired[str]
    changedFiles: NotRequired[list[str]]
    fixesApplied: NotRequired[list[str]]
    baselinePath: NotRequired[str]
    baselineSha256: NotRequired[str]
    results: list[RuleResult]
    wrappedTools: dict[str, dict[str, object]]
    baselineIssues: BaselineIssues
    totalDurationMs: float
    summary: ReportSummary
    status: ReportStatus


def _require_string(obj: dict, key: str, where: str, *, nonempty: bool = True) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or (nonempty and not value.strip()):
        raise ValueError(f"{where}: `{key}` must be a non-empty string")
    return value


def _require_int(obj: dict, key: str, where: str, *, minimum: int | None = None) -> int:
    value = obj.get(key)
    if type(value) is not int or (minimum is not None and value < minimum):
        suffix = f" >= {minimum}" if minimum is not None else ""
        raise ValueError(f"{where}: `{key}` must be an integer{suffix}")
    return value


def _require_choice(obj: dict, key: str, choices: tuple[str, ...], where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"{where}: `{key}` must be one of {', '.join(choices)}")
    return value


def _validate_authority(authority: object, where: str) -> None:
    if not isinstance(authority, dict):
        raise ValueError(f"{where}: `authority` must be an object")
    for key in ("path", "section", "revision", "documentSha256", "sectionSha256"):
        _require_string(authority, key, f"{where}.authority")
    _require_int(authority, "startLine", f"{where}.authority", minimum=1)
    _require_int(authority, "endLine", f"{where}.authority", minimum=1)
    if len(authority["revision"]) != 40 or any(c not in "0123456789abcdef" for c in authority["revision"]):
        raise ValueError(f"{where}.authority: `revision` must be a 40-character lowercase hex commit")
    for key in ("documentSha256", "sectionSha256"):
        digest = authority[key]
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"{where}.authority: `{key}` must be a 64-character lowercase hex sha256")


def _validate_rule(rule: object, index: int) -> None:
    where = f"rules[{index}]"
    if not isinstance(rule, dict):
        raise ValueError(f"{where}: rule must be an object")
    rule_id = _require_string(rule, "id", where)
    where = f"rule {rule_id!r}"
    for key in ("title", "owner", "engine", "scope", "exceptions"):
        _require_string(rule, key, where)
    _require_choice(rule, "policyStatus", POLICY_STATUSES, where)
    _require_choice(rule, "lifecycle", LIFECYCLES, where)
    _require_choice(rule, "severity", SEVERITIES, where)
    categories = rule.get("categories")
    if not isinstance(categories, list) or any(type(c) is not int for c in categories):
        raise ValueError(f"{where}: `categories` must be a list of integers")
    for key in ("evidence", "remediation", "blocker"):
        if key in rule and not isinstance(rule[key], str):
            raise ValueError(f"{where}: `{key}` must be a string")
    _validate_authority(rule.get("authority"), where)


def validate_rule_pack(pack: object) -> RulePack:
    """Validate the rule pack against the typed contract; raise ValueError on any violation."""
    if not isinstance(pack, dict):
        raise ValueError("rule pack must be a JSON object")
    if pack.get("schema") != PACK_SCHEMA:
        raise ValueError(f"expected the supported rule-pack schema {PACK_SCHEMA!r}")
    if pack.get("mode") not in {"shadow", "strict", "dual"}:
        raise ValueError("rule pack mode must be one of shadow, strict, dual")
    supported_modes = pack.get("supportedModes")
    if not isinstance(supported_modes, list) or any(not isinstance(m, str) for m in supported_modes):
        raise ValueError("rule pack `supportedModes` must be a list of strings")
    for key in ("revision", "canonicalDesign", "baselinePath", "policyRevision"):
        _require_string(pack, key, "rule pack")
    rules = pack.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError("rule pack `rules` must be a non-empty list")
    for index, rule in enumerate(rules):
        _validate_rule(rule, index)
    inventory = pack.get("inventory")
    if not isinstance(inventory, dict):
        raise ValueError("rule pack `inventory` must be an object")
    for key in ("status", "lookup", "note"):
        _require_string(inventory, key, "inventory")
    _require_int(inventory, "categoryCount", "inventory", minimum=1)
    _require_int(inventory, "referencedPasses", "inventory", minimum=0)
    if not isinstance(inventory.get("counts"), dict):
        raise ValueError("inventory: `counts` must be an object")
    if not isinstance(inventory.get("groupedPasses"), list):
        raise ValueError("inventory: `groupedPasses` must be a list")
    categories = inventory.get("categories")
    if not isinstance(categories, list):
        raise ValueError("inventory: `categories` must be a list")
    for index, entry in enumerate(categories):
        where = f"inventory.categories[{index}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: category must be an object")
        _require_int(entry, "category", where, minimum=1)
        _require_int(entry, "pass", where, minimum=0)
        _require_choice(entry, "recovery", RECOVERIES, where)
        _require_string(entry, "policyStatus", where)
        _require_string(entry, "title", where)
        linked = entry.get("rules")
        if not isinstance(linked, list) or any(not isinstance(item, str) for item in linked):
            raise ValueError(f"{where}: `rules` must be a list of rule ids")
    return pack  # type: ignore[return-value]


def validate_lint_map(mapping: object) -> LintMap:
    """Validate a Workflow lint-map against `tavall.rules.lint-map/1`; raise ValueError on violation."""
    if not isinstance(mapping, dict):
        raise ValueError("lint map must be a JSON object")
    if mapping.get("schema") != MAP_SCHEMA:
        raise ValueError(f"schema must be {MAP_SCHEMA!r} with a `rules` object")
    entries = mapping.get("rules")
    if not isinstance(entries, dict):
        raise ValueError(f"schema must be {MAP_SCHEMA!r} with a `rules` object")
    for key, entry in entries.items():
        where = f"mapping {key!r}"
        if not isinstance(key, str) or not key:
            raise ValueError("mapping keys must be non-empty rule keys")
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: entry must be an object")
        unknown = set(entry) - {"lint", "unchecked"}
        if unknown:
            raise ValueError(f"{where}: unknown field(s) {', '.join(sorted(unknown))}")
        if "lint" in entry:
            lint = entry["lint"]
            if not isinstance(lint, list) or any(not isinstance(item, str) or not item for item in lint):
                raise ValueError(f"{where}: `lint` must be a list of rule ids")
        if "unchecked" in entry and not isinstance(entry["unchecked"], str):
            raise ValueError(f"{where}: `unchecked` must be a string reason")
    return mapping  # type: ignore[return-value]
