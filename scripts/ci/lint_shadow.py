#!/usr/bin/env python3
"""Read the current Tavall Lint projection and run existing validators in shadow."""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess

from check_commit_format import validate_subject
from verify_docs import (
    repository_root,
    markdown_without_fenced_code,
    tracked_docs,
    validate_markdown_links,
    validate_routing,
    validate_text_integrity,
)

RULE_ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
SUPPORTED = {"commit-format", "docs-integration", "readme-documentation"}
READ_ME_DOCUMENTATION = re.compile(
    r"^ {0,3}#{1,6}[ \t]+(documentation(?:[ \t]+index)?)(?:[ \t]+#+)?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)


def git_text(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True, encoding="utf-8"
    ).strip()


def load_pack(root: Path) -> tuple[dict, list[dict], str]:
    data = (root / "docs/quality/tavall-lint-rules.json").read_bytes()
    pack = json.loads(data)
    if pack["schema"] != "tavall.lint.rule-pack/1" or pack["mode"] != "shadow":
        raise ValueError("expected the supported shadow rule-pack schema")
    rules = pack["rules"]
    ids = [rule["id"] for rule in rules]
    if not ids or len(ids) != len(set(ids)) or any(not RULE_ID.fullmatch(key) for key in ids):
        raise ValueError("rules must have unique, stable identifiers")
    for rule in rules:
        if rule["lifecycle"] == "shadow" and rule["engine"] not in SUPPORTED:
            raise ValueError(f"{rule['id']}: unsupported shadow adapter")
        categories = rule.get("categories", [])
        category_count = pack.get("inventory", {}).get("categoryCount", 0)
        if any(type(number) is not int or not 1 <= number <= category_count for number in categories):
            raise ValueError(f"{rule['id']}: category outside the linked inventory")
        if len(categories) != len(set(categories)):
            raise ValueError(f"{rule['id']}: duplicate inventory category")
    return pack, rules, sha256(data).hexdigest()


def source_problem(root: Path, rule: dict) -> str | None:
    source = rule["authority"]
    relative = Path(source["path"])
    if relative.is_absolute() or ".." in relative.parts or relative.parts[:2] != ("docs", "quality"):
        return "Invalid authority path"
    path = root / relative
    try:
        revision = source["revision"]
        if not re.fullmatch(r"[0-9a-f]{40}", revision):
            return "Invalid authority revision"
        current = path.read_bytes()
        if sha256(current).hexdigest() != source["documentSha256"]:
            return "Authority has drifted from the pinned document; refresh the rule pack"
        # Exact-source runner snapshots can omit the policy commit's historical objects.
        # In that case the committed pack still pins both document and section bytes.
        historical = subprocess.run(
            ["git", "cat-file", "-e", f"{revision}^{{commit}}"],
            cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if historical.returncode == 0:
            canonical = subprocess.check_output(
                ["git", "show", f"{revision}:{relative.as_posix()}"],
                cwd=root, stderr=subprocess.PIPE,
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


def evaluate(root: Path, rule: dict, subject: str | None) -> tuple[str, list[str]]:
    problem = source_problem(root, rule)
    if problem:
        return "INCOMPLETE", [problem]
    if rule["lifecycle"] != "shadow":
        return "DEFERRED", [rule["evidence"]]
    if rule["engine"] == "commit-format":
        if subject is None:
            return "SKIPPED", ["Supply --subject to check a commit or pull-request title"]
        finding = validate_subject(subject)
        return ("FINDINGS", [finding]) if finding else ("PASS", [])
    if rule["engine"] == "readme-documentation":
        try:
            readme = (root / "README.md").read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return "INCOMPLETE", ["Repository README could not be read"]
        headings = {
            " ".join(heading.casefold().split())
            for heading in READ_ME_DOCUMENTATION.findall(markdown_without_fenced_code(readme))
        }
        if {"documentation", "documentation index"} <= headings:
            return "FINDINGS", ["README.md duplicates the Documentation section with a Documentation Index"]
        return "PASS", []
    notes = StringIO()
    try:
        with redirect_stderr(notes):
            paths = tracked_docs(root)
            validate_text_integrity(root, paths)
            validate_markdown_links(root, paths)
            validate_routing(root)
    except SystemExit:
        findings = notes.getvalue().strip()
        return ("FINDINGS", [findings]) if findings else ("INCOMPLETE", ["Validator produced no result"])
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["The Docs validator could not read its exact source"]
    return "PASS", []


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    list_rules = commands.add_parser("rules")
    list_rules.add_argument("--category", type=int)
    explain = commands.add_parser("explain")
    explain.add_argument("rule")
    check = commands.add_parser("check")
    check.add_argument("--rule", action="append", default=[])
    check.add_argument("--subject")
    args = parser.parse_args()

    root = repository_root()
    try:
        pack, rules, digest = load_pack(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"mode": "shadow", "status": "INCOMPLETE", "error": str(error)}))
        return 2
    known = {rule["id"]: rule for rule in rules}
    selected = list(known)
    if args.command == "explain":
        selected = [args.rule]
    elif args.command == "rules" and args.category is not None:
        if not 1 <= args.category <= pack["inventory"]["categoryCount"]:
            parser.error("category is outside the linked inventory")
        selected = [key for key, rule in known.items() if args.category in rule.get("categories", [])]
    elif args.command == "check" and args.rule:
        selected = list(dict.fromkeys(args.rule))
    unknown = set(selected) - known.keys()
    if unknown:
        parser.error("unknown rule: " + ", ".join(sorted(unknown)))
    report = {"mode": "shadow", "rulePackSha256": digest, "policyRevision": pack["revision"]}
    if args.command == "check":
        try:
            report["sourceRevision"] = git_text(root, "rev-parse", "HEAD")
            report["sourceDirty"] = bool(git_text(root, "status", "--porcelain", "--untracked-files=no"))
        except (OSError, subprocess.CalledProcessError):
            report["status"] = "INCOMPLETE"
            report["error"] = "The checked-out source identity could not be read"
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 2
        report["results"] = []
        for key in selected:
            rule = known[key]
            status, findings = evaluate(root, rule, args.subject)
            report["results"].append({
                "id": key, "status": status, "findings": findings,
                "authority": rule["authority"],
            })
        states = {result["status"] for result in report["results"]}
        report["status"] = next(
            (state for state in ("INCOMPLETE", "FINDINGS", "PASS") if state in states),
            "NO_CHECKS_RUN",
        )
    else:
        report["rules"] = [known[key] for key in selected]
        report["inventory"] = pack["inventory"]
        if args.command == "rules" and args.category is not None:
            report["category"] = args.category
            report["status"] = "MAPPED" if selected else "UNMAPPED"
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
