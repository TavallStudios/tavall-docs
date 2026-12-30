#!/usr/bin/env python3
"""Read the Tavall Lint rule pack and run 202 deterministic AST/module/wrapped-tool validators in shadow or strict mode."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import time

from check_commit_format import validate_subject, validate_typed_block
from tavall_lint.rules_agent_enforcement import AGENT_ENFORCEMENT_ENGINES
from tavall_lint.rules_data_resilience import DATA_RESILIENCE_ENGINES
from tavall_lint.ast_helpers import RepoSnapshot
from tavall_lint.rules_docs_git_ci import CRLF_TEXT_SUFFIXES, DOCS_GIT_CI_ENGINES, check_commit_range, git_text
from tavall_lint.rules_duplication import DUPLICATION_ENGINES, apply_duplication_fixes
from tavall_lint.rules_extended_coverage import EXTENDED_COVERAGE_ENGINES
from tavall_lint.rules_factory_tools import FACTORY_TOOL_ENGINES
from tavall_lint.rules_java_ast import JAVA_AST_ENGINES
from tavall_lint.rules_module_code_arch import MODULE_CODE_ARCH_ENGINES
from tavall_lint.rules_jvm_features import JVM_FEATURE_ENGINES
from tavall_lint.rules_module_size import MODULE_SIZE_ENGINES
from tavall_lint.rules_org_ai_chat import ORG_AI_CHAT_ENGINES
from tavall_lint.rules_org_invariants import ORG_INVARIANT_ENGINES
from tavall_lint.rules_html_output import OUTPUT_ENGINES
from tavall_lint.rules_pr_output import PR_OUTPUT_ENGINES
from tavall_lint.rules_skills_wave2 import SKILLS_WAVE2_ENGINES
from tavall_lint.rules_subbullets import SUBBULLET_ENGINES
from tavall_lint.rules_subbullets_pack2 import SUBBULLET_PACK2_ENGINES
from tavall_lint.rules_thirdparty import THIRDPARTY_ENGINES
from tavall_lint.rules_neel import NEEL_ENGINES
from tavall_lint.rules_web_db_sec_ops import WEB_DB_SEC_OPS_ENGINES
from tavall_lint.rules_vpc_ops import VPC_OPS_ENGINES
from tavall_lint.rule_model import REPORT_SCHEMA, Rule, RulePack, validate_rule_pack
from tavall_lint.wrappers import RUFF, wrapper_inventory
from verify_docs import repository_root

RULE_ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
EXECUTABLE_LIFECYCLES = frozenset({"shadow", "binding-ready"})
AUTHORITY_POINTER = re.compile(r"https?://|\bdocs/quality(?:/|\b)|(?<!README)\.md\b|§\s*\d", re.IGNORECASE)

SNAPSHOT_ENGINES = {
    **DOCS_GIT_CI_ENGINES,
    **JAVA_AST_ENGINES,
    **WEB_DB_SEC_OPS_ENGINES,
    **ORG_AI_CHAT_ENGINES,
    **ORG_INVARIANT_ENGINES,
    **SKILLS_WAVE2_ENGINES,
    **AGENT_ENFORCEMENT_ENGINES,
    **PR_OUTPUT_ENGINES,
    **OUTPUT_ENGINES,
    **DATA_RESILIENCE_ENGINES,
    **EXTENDED_COVERAGE_ENGINES,
    **SUBBULLET_ENGINES,
    **SUBBULLET_PACK2_ENGINES,
    **MODULE_CODE_ARCH_ENGINES,
    **THIRDPARTY_ENGINES,
    **NEEL_ENGINES,
    **MODULE_SIZE_ENGINES,
    **JVM_FEATURE_ENGINES,
    **FACTORY_TOOL_ENGINES,
    **VPC_OPS_ENGINES,
    **DUPLICATION_ENGINES,
}
SUPPORTED = frozenset({"commit-format", "commit-range", *SNAPSHOT_ENGINES.keys()})


def finding_fingerprint(rule_id: str, finding: str) -> str:
    return sha256(f"{rule_id}::{finding}".encode("utf-8")).hexdigest()


def load_pack(root: Path) -> tuple[RulePack, list[Rule], str]:
    data = (root / "docs/quality/tavall-lint-rules.json").read_bytes()
    pack = json.loads(data)
    if pack.get("schema") != "tavall.lint.rule-pack/1" or pack.get("mode") not in {"shadow", "strict", "dual"}:
        raise ValueError("expected the supported rule-pack schema")
    rules = pack["rules"]
    ids = [rule["id"] for rule in rules]
    if not ids or len(ids) != len(set(ids)) or any(not RULE_ID.fullmatch(key) for key in ids):
        raise ValueError("rules must have unique, stable identifiers")
    inventory = pack["inventory"]
    category_count = inventory["categoryCount"]
    for rule in rules:
        if rule["lifecycle"] in EXECUTABLE_LIFECYCLES and rule["engine"] not in SUPPORTED:
            raise ValueError(f"{rule['id']}: unsupported executable adapter {rule['engine']!r}")
        if rule["engine"] in MODULE_CODE_ARCH_ENGINES:
            remediation = rule.get("remediation")
            if not isinstance(remediation, str) or not remediation.strip():
                raise ValueError(f"{rule['id']}: code-architecture rules require direct remediation")
            if AUTHORITY_POINTER.search(remediation):
                raise ValueError(f"{rule['id']}: remediation must not point to policy documents")
        if rule["lifecycle"] == "binding-ready" and rule["policyStatus"] != "approved":
            raise ValueError(f"{rule['id']}: blocking rules require approved policy")
        categories = rule.get("categories", [])
        if any(type(number) is not int or not 1 <= number <= category_count for number in categories):
            raise ValueError(f"{rule['id']}: category outside the linked inventory")
        if len(categories) != len(set(categories)):
            raise ValueError(f"{rule['id']}: duplicate inventory category")
    validate_inventory(inventory, {rule["id"]: rule for rule in rules})
    pack = validate_rule_pack(pack)
    return pack, rules, sha256(data).hexdigest()


def validate_inventory(inventory: dict, rules: dict[str, dict]) -> None:
    count = inventory["categoryCount"]
    categories = inventory["categories"]
    if type(count) is not int or count < 1:
        raise ValueError("inventory category count must be a positive integer")
    positions = [entry["category"] for entry in categories]
    if any(type(position) is not int for position in positions) or positions != list(range(1, count + 1)):
        raise ValueError("inventory must contain every numbered category exactly once, in order")
    for entry in categories:
        position = entry["category"]
        linked = entry["rules"]
        if len(linked) != len(set(linked)) or any(rule_id not in rules for rule_id in linked):
            raise ValueError(f"category {position}: duplicate or unknown rule link")
        if entry["recovery"] == "unverified-gap":
            if linked:
                raise ValueError(f"category {position}: an unverified source gap cannot claim rule links")
        elif not linked:
            raise ValueError(f"category {position}: recovered inventory requires a rule link")
        elif entry["recovery"] != "grouped-recovered":
            if any(position not in rules[rule_id]["categories"] for rule_id in linked):
                raise ValueError(f"category {position}: individual rule links must be reciprocal")
    for rule_id, rule in rules.items():
        for position in rule["categories"]:
            if rule_id not in categories[position - 1]["rules"]:
                raise ValueError(f"{rule_id}: missing inventory link at category {position}")


def inventory_coverage(inventory: dict, rules: dict[str, dict]) -> dict[str, list[int]]:
    coverage: dict[str, list[int]] = {
        "allMappedChecksBindingReady": [],
        "someMappedChecksBindingReady": [],
        "noMappedChecksBindingReady": [],
        "groupedSourceOnly": [],
        "unverifiedSource": [],
        "otherPolicyStatuses": [],
    }
    for entry in inventory["categories"]:
        if entry["recovery"] == "grouped-recovered":
            status = "groupedSourceOnly"
        elif entry["recovery"] == "unverified-gap":
            status = "unverifiedSource"
        elif entry["policyStatus"] != "approved":
            status = "otherPolicyStatuses"
        else:
            ready = sum(rules[rule_id]["lifecycle"] == "binding-ready" for rule_id in entry["rules"])
            if ready == len(entry["rules"]):
                status = "allMappedChecksBindingReady"
            elif ready:
                status = "someMappedChecksBindingReady"
            else:
                status = "noMappedChecksBindingReady"
        coverage[status].append(entry["category"])
    return coverage


def load_baseline(path: Path) -> tuple[dict, list[dict], str]:
    raw = path.read_bytes()
    data = json.loads(raw)
    if data.get("schema") != "tavall.lint.baseline/1":
        raise ValueError("baseline must use schema tavall.lint.baseline/1")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise ValueError("baseline entries must be a list")
    required = ("id", "ruleId", "path", "finding", "fingerprint", "owner", "issueRef", "reason", "reviewBy")
    seen_ids: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("each baseline entry must be a JSON object")
        for field in required:
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"baseline entry missing required string field {field!r}")
        if entry["id"] in seen_ids:
            raise ValueError(f"duplicate baseline entry id {entry['id']!r}")
        seen_ids.add(entry["id"])
        if entry["fingerprint"] != finding_fingerprint(entry["ruleId"], entry["finding"]):
            raise ValueError(f"baseline entry {entry['id']!r} fingerprint mismatch")
        date.fromisoformat(entry["reviewBy"])
    return data, entries, sha256(raw).hexdigest()


def source_problem(authority_root: Path, rule: dict) -> str | None:
    source = rule["authority"]
    relative = Path(source["path"])
    if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("docs", "quality"):
        return "Invalid authority path"
    path = authority_root / relative
    try:
        revision = source["revision"]
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            return "Invalid authority revision"
        current = path.read_bytes()
        if sha256(current).hexdigest() != source["documentSha256"]:
            return "Authority has drifted from the pinned document; refresh the rule pack"
        historical = subprocess.run(
            ["git", "cat-file", "-e", f"{revision}^{{commit}}"],
            cwd=authority_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if historical.returncode == 0:
            canonical = subprocess.check_output(
                ["git", "show", f"{revision}:{relative.as_posix()}"],
                cwd=authority_root, stderr=subprocess.PIPE,
            )
            if current != canonical:
                return "Pinned document does not match the available policy commit"
        lines = current.decode("utf-8").splitlines(keepends=True)
        start, end = source["startLine"], source["endLine"]
        if not 1 <= start <= end <= len(lines):
            return "Invalid authority section range"
        if lines[start - 1].lstrip("#").strip() != source["section"]:
            return "Pinned section heading does not match"
        block = "".join(lines[start - 1:end])
        if sha256(block.encode()).hexdigest() != source["sectionSha256"]:
            return "Authority section hash does not match the rule pack"
    except (OSError, KeyError, TypeError, UnicodeError, subprocess.CalledProcessError):
        return "Pinned authority could not be read"
    return None


def changed_files(root: Path, git_base: str | None = None) -> list[Path]:
    """Return tracked files modified in the working tree or since git_base."""
    paths: set[str] = set()
    for cmd in (["git", "diff", "--name-only"], ["git", "diff", "--cached", "--name-only"]):
        out = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        if out.returncode == 0:
            paths.update(ln.strip() for ln in out.stdout.splitlines() if ln.strip())
    if git_base:
        out = subprocess.run(["git", "diff", "--name-only", f"{git_base}...HEAD"], cwd=root, capture_output=True, text=True)
        if out.returncode == 0:
            paths.update(ln.strip() for ln in out.stdout.splitlines() if ln.strip())
    return sorted(Path(p) for p in paths)


def apply_safe_fixes(root: Path, files: list[Path]) -> list[str]:
    """Apply strictly safe, deterministic mechanical autofixes (never architecture rewrites)."""
    applied: list[str] = []
    for relative in files:
        path = root / relative
        if not path.is_file():
            continue
        if relative.suffix.casefold() in CRLF_TEXT_SUFFIXES:
            try:
                raw = path.read_bytes()
            except OSError:
                continue
            if b"\r\n" in raw:
                path.write_bytes(raw.replace(b"\r\n", b"\n"))
                applied.append(f"Normalized CRLF -> LF: {relative.as_posix()}")
    py_files = [p for p in files if p.suffix == ".py" and (root / p).is_file()]
    if py_files and RUFF.executable():
        res = RUFF.fix_unused_imports(root, py_files)
        if res.available and "Fixed" in res.stdout:
            applied.append("Removed unused Python imports via tavall-ruff (--fix --select F401)")
    applied.extend(apply_duplication_fixes(root, files))
    return applied


class ScopedSnapshot(RepoSnapshot):
    """RepoSnapshot restricted to a specific file subset (--changed or --module)."""

    def __init__(self, root: Path, subset: list[Path]) -> None:
        super().__init__(root)
        self._files = subset


def evaluate(
    root: Path,
    rule: Rule,
    subject: str | None = None,
    *,
    pr_title: str | None = None,
    git_base: str | None = None,
    git_range: str | None = None,
    authority_root: Path | None = None,
    snapshot: RepoSnapshot | None = None,
) -> tuple[str, list[str]]:
    problem = source_problem(authority_root or root, rule)
    if problem:
        return "INCOMPLETE", [problem]
    if rule["lifecycle"] not in EXECUTABLE_LIFECYCLES:
        return "DEFERRED", [rule["evidence"]]

    engine = rule["engine"]
    if engine == "commit-format":
        if subject is None and pr_title is None:
            return "SKIPPED", ["Supply --subject or --pr-title to check a commit or pull-request title"]
        findings: list[str] = []
        if subject is not None:
            findings.extend(validate_typed_block(subject))
        if pr_title is not None:
            reason = validate_subject(pr_title)
            if reason is not None:
                findings.append(f"PR title {pr_title!r}: {reason}")
        return ("FINDINGS", findings) if findings else ("PASS", [])
    if engine == "commit-range":
        try:
            return check_commit_range(root, git_base, git_range)
        except (OSError, subprocess.CalledProcessError):
            return "INCOMPLETE", ["Commit history could not be inspected"]
    fn = SNAPSHOT_ENGINES.get(engine)
    if fn is not None:
        try:
            return fn(snapshot or RepoSnapshot(root))
        except (OSError, subprocess.CalledProcessError):
            return "INCOMPLETE", [f"Engine {engine!r} could not inspect repository files"]
    return "INCOMPLETE", [f"Unsupported executable engine: {engine}"]


def apply_baseline(
    results: list[dict],
    baseline_entries: list[dict],
    today: date,
) -> tuple[list[dict], list[str], list[str]]:
    by_key: dict[tuple[str, str], dict] = {(e["ruleId"], e["fingerprint"]): e for e in baseline_entries}
    matched_ids: set[str] = set()
    expired_errors: list[str] = []
    evaluated_rule_ids = {r["id"] for r in results if r["status"] in {"PASS", "FINDINGS"}}

    updated: list[dict] = []
    for item in results:
        entry = dict(item)
        if item["status"] != "FINDINGS":
            entry["debtFindings"] = []
            updated.append(entry)
            continue
        new_findings: list[str] = []
        debt_findings: list[dict] = []
        for f in item["findings"]:
            fp = finding_fingerprint(item["id"], f)
            b = by_key.get((item["id"], fp))
            if b is None:
                new_findings.append(f)
                continue
            matched_ids.add(b["id"])
            if today > date.fromisoformat(b["reviewBy"]):
                expired_errors.append(f"EXPIRED_BASELINE {b['id']} ({b['ruleId']}): reviewBy={b['reviewBy']} expired on {today.isoformat()}")
                new_findings.append(f"[EXPIRED BASELINE {b['id']}] {f}")
            else:
                debt_findings.append({
                    "baselineId": b["id"], "finding": f, "owner": b["owner"],
                    "issueRef": b["issueRef"], "reviewBy": b["reviewBy"],
                })
        entry["findings"] = new_findings
        entry["debtFindings"] = debt_findings
        if not new_findings and debt_findings:
            entry["status"] = "DEBT"
        updated.append(entry)

    stale_errors = [
        f"STALE_BASELINE {b['id']} ({b['ruleId']}): baselined violation no longer exists; remove entry"
        for b in baseline_entries
        if b["ruleId"] in evaluated_rule_ids and b["id"] not in matched_ids
    ]
    return updated, expired_errors, stale_errors


def format_sarif(report: dict, known: dict[str, dict]) -> dict:
    """Project a Tavall Lint report to SARIF 2.1.0 for IDE/editor/harness consumption."""
    sarif_rules = []
    sarif_results = []
    seen_rules: set[str] = set()
    for res in report.get("results", []):
        if res["status"] not in {"FINDINGS", "INCOMPLETE"}:
            continue
        rid = res["id"]
        rule = known.get(rid, {})
        if rid not in seen_rules:
            seen_rules.add(rid)
            sarif_rule = {
                "id": rid,
                "shortDescription": {"text": rule.get("title", rid)},
            }
            remediation = rule.get("remediation")
            if remediation:
                sarif_rule["help"] = {"text": remediation, "markdown": remediation}
            sarif_rules.append(sarif_rule)
        level = "error" if res["lifecycle"] == "binding-ready" and res.get("severity") in {"CRITICAL", "ERROR"} else "warning"
        for msg in res.get("findings", []):
            loc_match = re.match(r"^([^:\s]+):(\d+):\s*(.*)$", msg)
            loc = {}
            if loc_match:
                loc = {
                    "physicalLocation": {
                        "artifactLocation": {"uri": loc_match.group(1)},
                        "region": {"startLine": int(loc_match.group(2))},
                    }
                }
            entry: dict = {"ruleId": rid, "level": level, "message": {"text": msg}}
            if rule.get("remediation"):
                entry["properties"] = {"remediation": rule["remediation"]}
            if loc:
                entry["locations"] = [loc]
            sarif_results.append(entry)
    return {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [{
            "tool": {"driver": {"name": "Tavall Lint", "rules": sarif_rules}},
            "results": sarif_results,
        }],
    }


def format_text(report: dict) -> str:
    s = report["summary"]
    bs = s["byStatus"]
    lines = [
        f"Tavall Lint ({report['mode']}): {report['status']} | {s['executableRules']} rules | "
        f"PASS={bs['PASS']} DEBT={bs['DEBT']} NA={bs['NOT_APPLICABLE']} FINDINGS={bs['FINDINGS']} INCOMPLETE={bs['INCOMPLETE']} "
        f"({report.get('totalDurationMs', 0)} ms)",
    ]
    if report.get("fixesApplied"):
        lines.append(f"Fixes applied: {len(report['fixesApplied'])}")
        for fx in report["fixesApplied"]:
            lines.append(f"  * {fx}")
    for r in report.get("results", []):
        if r["status"] in {"FINDINGS", "INCOMPLETE"}:
            title = f": {r['title']}" if r.get("title") else ""
            lines.append(f"[{r['status']}, {r['lifecycle']}] {r['id']}{title} ({len(r['findings'])})")
            if r.get("remediation"):
                lines.append(f"  Fix: {r['remediation']}")
            for f in r["findings"][:10]:
                lines.append(f"  - {f}")
    return "\n".join(lines)


def _category_entry(pack: dict, category: int) -> dict | None:
    for entry in pack.get("inventory", {}).get("categories", []):
        if entry.get("category") == category:
            return entry
    return None


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    list_rules = commands.add_parser("rules")
    list_rules.add_argument("--category", type=int)
    explain = commands.add_parser("explain")
    explain.add_argument("rule")
    commands.add_parser("inventory")
    preflight = commands.add_parser("preflight")
    preflight.add_argument("--target", type=Path)
    preflight.add_argument("--category", type=int)
    check = commands.add_parser("check")
    check.add_argument("--mode", choices=("shadow", "strict"), default="shadow")
    check.add_argument("--target", type=Path, help="Target repository root (defaults to tavall-docs root)")
    check.add_argument("--module", help="Restrict file-scoped analysis to a module subdirectory")
    check.add_argument("--changed", action="store_true", help="Restrict file-scoped analysis to changed files")
    check.add_argument("--category", type=int, help="Run only rules mapped to one playbook category (1-216)")
    check.add_argument("--fix", action="store_true", help="Apply safe deterministic autofixes before checking")
    check.add_argument("--format", choices=("json", "text", "sarif"), default="json")
    check.add_argument("--baseline", type=Path, help="Path to tavall.lint.baseline/1 JSON file")
    check.add_argument("--no-baseline", action="store_true", help="Disable baseline matching")
    check.add_argument("--today", help="Override UTC date (YYYY-MM-DD) for baseline expiry checks")
    check.add_argument("--rule", action="append", default=[])
    check.add_argument("--subject")
    check.add_argument("--pr-title")
    check.add_argument("--git-base")
    check.add_argument("--git-range")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 64 if exc.code != 0 else 0

    authority_root = repository_root()
    try:
        pack, rules, digest = load_pack(authority_root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"mode": getattr(args, "mode", "shadow"), "status": "INCOMPLETE", "error": str(error)}))
        return 2

    known = {rule["id"]: rule for rule in rules}
    mode = getattr(args, "mode", "shadow")
    report: dict = {"mode": mode, "rulePackSha256": digest, "policyRevision": pack["revision"]}
    if args.command in {"inventory", "check"}:
        report["inventoryCoverage"] = inventory_coverage(pack["inventory"], known)
        report["inventoryCoverageMeaning"] = (
            "Mapping and lifecycle coverage only; category links do not prove every documented obligation. "
            "Consult canonical Notion requirements and applicable semantic/runtime evidence for conformance."
        )

    if args.command == "inventory":
        inv = pack["inventory"]
        by_lifecycle: dict[str, int] = {}
        for rule in rules:
            by_lifecycle[rule["lifecycle"]] = by_lifecycle.get(rule["lifecycle"], 0) + 1
        report["inventory"] = {
            "status": inv.get("status"),
            "referencedPasses": inv.get("referencedPasses"),
            "categoryCount": inv.get("categoryCount"),
            "counts": inv.get("counts"),
            "lookup": inv.get("lookup"),
            "ruleCountsByLifecycle": by_lifecycle,
            "totalRules": len(rules),
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    if args.command == "preflight":
        target_root = args.target.resolve() if args.target else authority_root
        sel = list(known)
        if args.category is not None:
            if not 1 <= args.category <= pack["inventory"]["categoryCount"]:
                print("error: category is outside the linked inventory", file=sys.stderr)
                return 64
            crec = _category_entry(pack, args.category)
            sel = list(crec.get("rules", [])) if crec else []
        docs_needed: dict[str, set[str]] = {}
        for rid in sel:
            auth = known[rid]["authority"]
            docs_needed.setdefault(auth["path"], set()).add(f"{auth['section']} (L{auth['startLine']}-L{auth['endLine']})")
        print(json.dumps({
            "schema": "tavall.lint.preflight/1",
            "targetRoot": str(target_root),
            "rulePackSha256": digest,
            "applicableRuleCount": len(sel),
            "governingDocs": {k: sorted(v) for k, v in sorted(docs_needed.items())},
            "rules": [{"id": rid, "title": known[rid]["title"], "severity": known[rid].get("severity"), "authority": known[rid]["authority"]} for rid in sel],
        }, indent=2, ensure_ascii=False))
        return 0

    selected = list(known)
    category_record = None
    if args.command == "explain":
        selected = [args.rule]
    elif args.command == "rules" and args.category is not None:
        if not 1 <= args.category <= pack["inventory"]["categoryCount"]:
            print("error: category is outside the linked inventory", file=sys.stderr)
            return 64
        category_record = _category_entry(pack, args.category)
        selected = list(category_record.get("rules", [])) if category_record is not None else [k for k, r in known.items() if args.category in r.get("categories", [])]
    elif args.command == "check":
        if args.category is not None:
            if not 1 <= args.category <= pack["inventory"]["categoryCount"]:
                print("error: category is outside the linked inventory", file=sys.stderr)
                return 64
            crec = _category_entry(pack, args.category)
            selected = list(crec.get("rules", [])) if crec else []
        if args.rule:
            selected = list(dict.fromkeys(args.rule))

    unknown = set(selected) - known.keys()
    if unknown:
        print("error: unknown rule: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 64

    if args.command == "check":
        t_start = time.monotonic()
        target_root = args.target.resolve() if args.target else authority_root
        try:
            report["sourceRoot"] = str(target_root)
            report["sourceRevision"] = git_text(target_root, "rev-parse", "HEAD")
            report["sourceDirty"] = bool(git_text(target_root, "status", "--porcelain", "--untracked-files=no"))
        except (OSError, subprocess.CalledProcessError):
            report["status"] = "INCOMPLETE"
            report["error"] = "The checked-out source identity could not be read"
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 2

        base_snap = RepoSnapshot(target_root)
        scoped_files = base_snap.files()
        if args.module:
            mod_prefix = Path(args.module).as_posix().rstrip("/") + "/"
            scoped_files = [p for p in scoped_files if p.as_posix().startswith(mod_prefix)]
            report["moduleScope"] = args.module
        if args.changed:
            ch = set(changed_files(target_root, args.git_base))
            scoped_files = [p for p in scoped_files if p in ch]
            report["changedFiles"] = [p.as_posix() for p in scoped_files]
        if args.fix:
            report["fixesApplied"] = apply_safe_fixes(target_root, scoped_files)
            base_snap = RepoSnapshot(target_root)
        snap: RepoSnapshot = ScopedSnapshot(target_root, scoped_files) if (args.module or args.changed) else base_snap

        if args.changed:
            snap.output_changes = tuple(ch)

        baseline_entries: list[dict] = []
        if not args.no_baseline and not args.changed and not args.module:
            baseline_path = args.baseline
            if baseline_path is None:
                default_bl = target_root / pack.get("baselinePath", "docs/quality/tavall-lint-baseline.json")
                if default_bl.is_file():
                    baseline_path = default_bl
            if baseline_path is not None:
                try:
                    _bl_data, baseline_entries, bl_sha = load_baseline(baseline_path)
                    report["baselinePath"] = str(baseline_path)
                    report["baselineSha256"] = bl_sha
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    report["status"] = "INCOMPLETE"
                    report["error"] = f"Invalid baseline file: {exc}"
                    print(json.dumps(report, indent=2, ensure_ascii=False))
                    return 2

        try:
            today = date.fromisoformat(args.today) if args.today else date.today()
        except ValueError:
            print("error: --today must be YYYY-MM-DD", file=sys.stderr)
            return 64

        raw_results: list[dict] = []
        for key in selected:
            rule = known[key]
            r0 = time.monotonic()
            status, findings = evaluate(
                target_root, rule, args.subject,
                pr_title=args.pr_title, git_base=args.git_base, git_range=args.git_range,
                authority_root=authority_root, snapshot=snap,
            )
            item = {
                "id": key, "title": rule["title"], "status": status, "lifecycle": rule["lifecycle"],
                "severity": rule.get("severity", "ERROR"), "engine": rule["engine"],
                "durationMs": round((time.monotonic() - r0) * 1000, 2),
                "findings": findings,
            }
            if rule["engine"] in {**MODULE_CODE_ARCH_ENGINES, **DUPLICATION_ENGINES, **MODULE_SIZE_ENGINES} and status == "FINDINGS":
                item["remediation"] = rule["remediation"]
            raw_results.append(item)

        if mode == "strict":
            binding_ids = {
                key for key in selected
                if known[key]["lifecycle"] == "binding-ready"
                and known[key].get("severity", "ERROR") not in {"WARNING", "INFO", "REVIEW"}
            }
            baseline_entries = [entry for entry in baseline_entries if entry["ruleId"] in binding_ids]
        else:
            binding_ids = set(selected)
        results, expired_errors, stale_errors = apply_baseline(raw_results, baseline_entries, today)
        counts = {"PASS": 0, "DEBT": 0, "FINDINGS": 0, "NOT_APPLICABLE": 0, "SKIPPED": 0, "INCOMPLETE": 0, "DEFERRED": 0}
        verdict_counts = dict(counts)
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            if r["id"] in binding_ids:
                verdict_counts[r["status"]] = verdict_counts.get(r["status"], 0) + 1
        report["schema"] = REPORT_SCHEMA
        report["results"] = results
        report["wrappedTools"] = wrapper_inventory()
        report["baselineIssues"] = {"expired": expired_errors, "stale": stale_errors}
        report["totalDurationMs"] = round((time.monotonic() - t_start) * 1000, 2)
        report["summary"] = {
            "totalEvaluated": len(results),
            "executableRules": sum(1 for r in results if r["lifecycle"] in EXECUTABLE_LIFECYCLES),
            "byStatus": counts,
            "verdictByStatus": verdict_counts,
        }

        has_incomplete = verdict_counts["INCOMPLETE"] > 0
        has_findings = verdict_counts["FINDINGS"] > 0 or bool(expired_errors) or bool(stale_errors)
        if has_incomplete:
            report["status"] = "INCOMPLETE"
            exit_code = 2 if mode == "strict" else 0
        elif has_findings:
            report["status"] = "FINDINGS"
            exit_code = 1 if mode == "strict" else 0
        elif any(verdict_counts[status] for status in ("PASS", "DEBT", "NOT_APPLICABLE")):
            report["status"] = "PASS_WITH_DEBT" if verdict_counts["DEBT"] > 0 else "PASS"
            exit_code = 0
        elif mode == "strict" and selected and all(
            known[key]["lifecycle"] == "binding-ready"
            and known[key].get("severity", "ERROR") in {"WARNING", "INFO", "REVIEW"}
            for key in selected
        ):
            # An advisory-only selection is not required verification evidence.
            report["status"] = "ADVISORY_ONLY"
            exit_code = 0
        else:
            report["status"] = "NO_CHECKS_RUN"
            exit_code = 2 if mode == "strict" else 0

        if args.format == "sarif":
            print(json.dumps(format_sarif(report, known), indent=2, ensure_ascii=False))
        elif args.format == "text":
            print(format_text(report))
        else:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        return exit_code

    # `rules` and `explain` are agent-facing projections. Keep pinned authority
    # internally and expose it only through the explicit `preflight` audit path.
    report["rules"] = [
        {key: value for key, value in known[rid].items() if key != "authority"}
        for rid in selected
    ]
    report["inventory"] = {k: v for k, v in pack["inventory"].items() if k != "categories"}
    if args.command == "rules" and args.category is not None:
        report["category"] = args.category
        if category_record is not None:
            report["categoryRecord"] = category_record
            report["status"] = "UNVERIFIED_GAP" if category_record.get("recovery") == "unverified-gap" else ("MAPPED" if selected else "UNMAPPED")
        else:
            report["status"] = "MAPPED" if selected else "UNMAPPED"
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
