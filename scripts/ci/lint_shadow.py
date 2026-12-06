#!/usr/bin/env python3
"""Read the Tavall Lint rule pack and run deterministic validators in shadow mode."""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from check_commit_format import validate_git_range, validate_subject, validate_typed_block
from verify_docs import (
    markdown_without_fenced_code,
    repository_root,
    tracked_docs,
    validate_markdown_links,
    validate_routing,
    validate_text_integrity,
)

RULE_ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
SUPPORTED = {
    "commit-format",
    "commit-range",
    "working-tree-hygiene",
    "docs-integration",
    "readme-documentation",
    "readme-links",
    "agents-md-policy",
    "svg-diagram",
    "github-actions-boundary",
    "tavallci-contract",
    "tavallai-format",
    "build-authority",
}
READ_ME_DOCUMENTATION = re.compile(
    r"^ {0,3}#{1,6}[ \t]+(documentation(?:[ \t]+index)?)(?:[ \t]+#+)?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
SECRET_EXACT_NAMES = frozenset({"id_rsa", "id_ed25519", "id_dsa", ".env"})
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
ENV_ALLOWED_NAMES = frozenset({".env.example", ".env.sample", ".env.template"})
UNMERGED_CODES = frozenset({"UU", "AA", "DD", "AU", "UA", "DU", "UD"})
RESERVED_CI_PROP = re.compile(
    r"\b(?:org\.gradle\.|tavallCi|tavallSource|tavallDependency|tavallArtifact|tavallBuildPolicy)[A-Za-z0-9_.-]*"
)
SUSPENDED_ARCH_TOKEN = re.compile(r"\b(?:architectureTest|architecture-tests|ArchUnit)\b")
GRADLE_SCRIPT_NAMES = frozenset({"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"})
MAVEN_FILES = frozenset({"pom.xml", "mvnw", "mvnw.cmd"})


def git_text(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True, encoding="utf-8"
    ).strip()


def tracked_files(root: Path) -> list[Path]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root, stderr=subprocess.PIPE)
    return [Path(item.decode("utf-8")) for item in output.split(b"\0") if item]


def load_pack(root: Path) -> tuple[dict, list[dict], str]:
    data = (root / "docs/quality/tavall-lint-rules.json").read_bytes()
    pack = json.loads(data)
    if pack["schema"] != "tavall.lint.rule-pack/1" or pack["mode"] != "shadow":
        raise ValueError("expected the supported shadow rule-pack schema")
    rules = pack["rules"]
    ids = [rule["id"] for rule in rules]
    if not ids or len(ids) != len(set(ids)) or any(not RULE_ID.fullmatch(key) for key in ids):
        raise ValueError("rules must have unique, stable identifiers")
    category_count = pack.get("inventory", {}).get("categoryCount", 0)
    for rule in rules:
        if rule["lifecycle"] == "shadow" and rule["engine"] not in SUPPORTED:
            raise ValueError(f"{rule['id']}: unsupported shadow adapter")
        categories = rule.get("categories", [])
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


def _resolve_git_commit(root: Path, ref: str) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
        cwd=root, capture_output=True, text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else None


def check_commit_range(root: Path, git_base: str | None, git_range: str | None) -> tuple[str, list[str]]:
    if git_range:
        if ".." not in git_range:
            return "INCOMPLETE", [f"Invalid git range {git_range!r}; expected <base>..<head>"]
        left, right = git_range.split("..", 1)
        left_sha = _resolve_git_commit(root, left) if left else None
        right_sha = _resolve_git_commit(root, right) if right else None
        if left_sha is None or right_sha is None:
            return "INCOMPLETE", [f"Git range endpoints unavailable in checkout (shallow or missing ref): {git_range}"]
        if git_text(root, "rev-parse", "--is-shallow-repository") == "true":
            return "INCOMPLETE", ["A shallow checkout cannot establish complete commit-range coverage"]
        failures = validate_git_range(root, f"{left_sha}..{right_sha}")
        return ("FINDINGS", failures) if failures else ("PASS", [])

    base_sha = _resolve_git_commit(root, git_base) if git_base else None
    if git_base is None:
        for candidate in ("origin/main", "main"):
            base_sha = _resolve_git_commit(root, candidate)
            if base_sha:
                break
        if base_sha is None:
            return "SKIPPED", ["Supply --git-base or --git-range; no local origin/main or main ref found"]

    if base_sha is None:
        return "INCOMPLETE", [f"Base ref {git_base!r} is missing or unreachable in this checkout"]
    if git_text(root, "rev-parse", "--is-shallow-repository") == "true":
        return "INCOMPLETE", ["A shallow checkout cannot establish complete commit-range coverage"]

    merge_base = subprocess.run(
        ["git", "merge-base", base_sha, "HEAD"],
        cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    if merge_base.returncode != 0 or not merge_base.stdout.strip():
        return "INCOMPLETE", [f"Cannot determine merge-base between {base_sha} and HEAD"]

    range_spec = f"{merge_base.stdout.strip()}..HEAD"
    failures = validate_git_range(root, range_spec)
    return ("FINDINGS", failures) if failures else ("PASS", [])


def check_working_tree_hygiene(root: Path) -> tuple[str, list[str]]:
    findings: list[str] = []
    try:
        files = tracked_files(root)
        porcelain = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, stderr=subprocess.PIPE, text=True, encoding="utf-8"
        )
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Git working tree status could not be inspected"]

    for line in porcelain.splitlines():
        if len(line) >= 2 and line[:2] in UNMERGED_CODES:
            findings.append(f"Unmerged conflict state in index: {line}")

    for relative in files:
        name = relative.name.casefold()
        if name in ENV_ALLOWED_NAMES:
            continue
        if name in SECRET_EXACT_NAMES or name.startswith(".env.") or any(name.endswith(sfx) for sfx in SECRET_SUFFIXES):
            findings.append(f"Prohibited secret/credential filename tracked in Git: {relative.as_posix()}")

    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_readme_duplicate_index(root: Path) -> tuple[str, list[str]]:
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


def check_readme_routing_links(root: Path) -> tuple[str, list[str]]:
    readme_path = root / "README.md"
    try:
        readme = readme_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "INCOMPLETE", ["Repository README could not be read"]
    findings: list[str] = []
    headings = {
        " ".join(heading.casefold().split())
        for heading in READ_ME_DOCUMENTATION.findall(markdown_without_fenced_code(readme))
    }
    if "documentation" not in headings:
        findings.append("README.md is missing a Documentation routing section heading")
    notes = StringIO()
    try:
        with redirect_stderr(notes):
            validate_markdown_links(root, [Path("README.md")])
    except SystemExit:
        msg = notes.getvalue().strip()
        if msg:
            findings.append(msg)
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_agents_md_policy(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    findings: list[str] = []
    for relative in files:
        if relative.name.casefold() in {"agent.md", "agents.md"}:
            parts = relative.parts
            if len(parts) >= 4 and parts[:3] == ("plugins", "tavall-ai", "agents"):
                continue
            findings.append(f"Prohibited tracked instruction file outside exempt agent definitions: {relative.as_posix()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_svg_diagrams(root: Path) -> tuple[str, list[str]]:
    try:
        svgs = [p for p in tracked_files(root) if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".svg"]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked SVG diagrams could not be enumerated"]
    if not svgs:
        return "PASS", []
    findings: list[str] = []
    for relative in svgs:
        path = root / relative
        try:
            tree = ET.parse(path)
        except (OSError, ET.ParseError) as exc:
            findings.append(f"{relative.as_posix()}: invalid SVG XML ({exc})")
            continue
        svg_root = tree.getroot()
        if not svg_root.attrib.get("viewBox"):
            findings.append(f"{relative.as_posix()}: missing viewBox attribute on <svg>")
        if svg_root.attrib.get("role") != "img":
            findings.append(f"{relative.as_posix()}: missing role=\"img\" on <svg>")
        titles = [el for el in svg_root.iter() if el.tag.endswith("}title") or el.tag == "title"]
        descs = [el for el in svg_root.iter() if el.tag.endswith("}desc") or el.tag == "desc"]
        if not any((el.text or "").strip() for el in titles):
            findings.append(f"{relative.as_posix()}: missing non-empty <title>")
        if not any((el.text or "").strip() for el in descs):
            findings.append(f"{relative.as_posix()}: missing non-empty <desc>")
        for el in svg_root.iter():
            local = el.tag.rsplit("}", 1)[-1]
            if local == "script":
                findings.append(f"{relative.as_posix()}: embedded <script> element is prohibited")
            if local == "image":
                href = el.attrib.get("href") or el.attrib.get("{http://www.w3.org/1999/xlink}href") or ""
                if href.startswith(("http://", "https://")):
                    findings.append(f"{relative.as_posix()}: external remote <image> reference {href!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_github_actions_boundary(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    findings = [
        f"GitHub Actions workflow file violates Tavall CI GitHub boundary: {p.as_posix()}"
        for p in files
        if len(p.parts) >= 3 and p.parts[:2] == (".github", "workflows") and p.suffix.casefold() in {".yml", ".yaml"}
    ]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_tavallci_contract(root: Path) -> tuple[str, list[str]]:
    try:
        ci_files = [
            p for p in tracked_files(root)
            if len(p.parts) >= 2 and p.parts[-2] == ".tavallci" and p.name == "ci.yaml"
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked .tavallci/ci.yaml files could not be enumerated"]
    if not ci_files:
        return "PASS", []
    findings: list[str] = []
    for relative in ci_files:
        path = root / relative
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append(f"{relative.as_posix()}: unreadable .tavallci/ci.yaml")
            continue
        base_dir = path.parent.parent
        current_executor: str | None = None
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.split("#", 1)[0].strip()
            if not stripped:
                continue
            if SUSPENDED_ARCH_TOKEN.search(stripped):
                findings.append(f"{relative.as_posix()}:{lineno}: declares suspended architecture-test token")
            if RESERVED_CI_PROP.search(stripped):
                findings.append(f"{relative.as_posix()}:{lineno}: declares reserved Tavall CI property")
            exec_match = re.match(r"^executor:\s*([A-Za-z0-9_-]+)\s*$", stripped)
            if exec_match:
                current_executor = exec_match.group(1)
            if current_executor == "shell" and stripped.startswith("gradleProperties:"):
                findings.append(f"{relative.as_posix()}:{lineno}: shell check cannot declare gradleProperties")
            script_match = re.match(r"^script:\s*['\"]?([^'\"]+)['\"]?\s*$", stripped)
            if script_match:
                script_target = base_dir / script_match.group(1).strip()
                if not script_target.is_file():
                    findings.append(f"{relative.as_posix()}:{lineno}: declared script does not exist: {script_match.group(1)}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_tavallai_format(root: Path) -> tuple[str, list[str]]:
    try:
        ai_files = [p for p in tracked_files(root) if ".tavallai" in p.parts]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked .tavallai files could not be enumerated"]
    if not ai_files:
        return "PASS", []
    findings: list[str] = []
    roots_seen: set[Path] = set()
    for relative in ai_files:
        idx = relative.parts.index(".tavallai")
        ai_root = Path(*relative.parts[: idx + 1])
        roots_seen.add(ai_root)
        if relative.suffix.casefold() != ".json":
            findings.append(f"{relative.as_posix()}: .tavallai state must use JSON exclusively")
    for ai_root in sorted(roots_seen):
        manifest = root / ai_root / "tavallai.json"
        if not manifest.is_file():
            findings.append(f"{ai_root.as_posix()}: missing required tavallai.json discovery entrypoint")
            continue
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{(ai_root / 'tavallai.json').as_posix()}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            findings.append(f"{(ai_root / 'tavallai.json').as_posix()}: discovery entrypoint must be a JSON object")
            continue
        if "schemaVersion" not in data:
            findings.append(f"{(ai_root / 'tavallai.json').as_posix()}: missing required schemaVersion field (legacy untyped root; read-only until migrated)")
        dir_type = data.get("directoryType")
        if dir_type not in {"PROVENANCE", "MEMORY_PLANE"}:
            findings.append(f"{(ai_root / 'tavallai.json').as_posix()}: missing or unknown directoryType (expected PROVENANCE; legacy untyped root is read-only)")
        elif dir_type == "MEMORY_PLANE" and ai_root == Path(".tavallai"):
            findings.append(f"{(ai_root / 'tavallai.json').as_posix()}: repository root .tavallai must be PROVENANCE, not MEMORY_PLANE")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_build_authority(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    findings: list[str] = []
    for relative in files:
        if relative.name in MAVEN_FILES or ".mvn" in relative.parts:
            findings.append(f"{relative.as_posix()}: Maven build file is prohibited under Gradle/Tavall Artifact Store policy")
        if relative.name in GRADLE_SCRIPT_NAMES:
            try:
                text = (root / relative).read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            if "mavenLocal()" in text:
                findings.append(f"{relative.as_posix()}: mavenLocal() is prohibited as dependency authority")
            if "maven.pkg.github.com" in text:
                findings.append(f"{relative.as_posix()}: GitHub Packages (maven.pkg.github.com) is retired as artifact authority")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def evaluate(
    root: Path,
    rule: dict,
    subject: str | None = None,
    *,
    pr_title: str | None = None,
    git_base: str | None = None,
    git_range: str | None = None,
) -> tuple[str, list[str]]:
    problem = source_problem(root, rule)
    if problem:
        return "INCOMPLETE", [problem]
    if rule["lifecycle"] != "shadow":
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
    if engine == "working-tree-hygiene":
        return check_working_tree_hygiene(root)
    if engine == "readme-documentation":
        return check_readme_duplicate_index(root)
    if engine == "readme-links":
        return check_readme_routing_links(root)
    if engine == "agents-md-policy":
        return check_agents_md_policy(root)
    if engine == "svg-diagram":
        return check_svg_diagrams(root)
    if engine == "github-actions-boundary":
        return check_github_actions_boundary(root)
    if engine == "tavallci-contract":
        return check_tavallci_contract(root)
    if engine == "tavallai-format":
        return check_tavallai_format(root)
    if engine == "build-authority":
        return check_build_authority(root)
    if engine == "docs-integration":
        notes = StringIO()
        try:
            with redirect_stderr(notes):
                paths = tracked_docs(root)
                validate_text_integrity(root, paths)
                validate_markdown_links(root, paths)
                validate_routing(root)
        except SystemExit:
            msg = notes.getvalue().strip()
            return ("FINDINGS", [msg]) if msg else ("INCOMPLETE", ["Validator produced no result"])
        except (OSError, subprocess.CalledProcessError):
            return "INCOMPLETE", ["The Docs validator could not read its exact source"]
        return "PASS", []
    return "INCOMPLETE", [f"Unsupported shadow engine: {engine}"]


def _category_entry(pack: dict, category: int) -> dict | None:
    for entry in pack.get("inventory", {}).get("categories", []):
        if entry.get("category") == category:
            return entry
    return None


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    list_rules = commands.add_parser("rules")
    list_rules.add_argument("--category", type=int)
    explain = commands.add_parser("explain")
    explain.add_argument("rule")
    commands.add_parser("inventory")
    check = commands.add_parser("check")
    check.add_argument("--rule", action="append", default=[])
    check.add_argument("--subject")
    check.add_argument("--pr-title")
    check.add_argument("--git-base")
    check.add_argument("--git-range")
    args = parser.parse_args()

    root = repository_root()
    try:
        pack, rules, digest = load_pack(root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"mode": "shadow", "status": "INCOMPLETE", "error": str(error)}))
        return 2

    known = {rule["id"]: rule for rule in rules}
    report = {"mode": "shadow", "rulePackSha256": digest, "policyRevision": pack["revision"]}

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

    selected = list(known)
    category_record = None
    if args.command == "explain":
        selected = [args.rule]
    elif args.command == "rules" and args.category is not None:
        if not 1 <= args.category <= pack["inventory"]["categoryCount"]:
            parser.error("category is outside the linked inventory")
        category_record = _category_entry(pack, args.category)
        if category_record is not None:
            selected = list(category_record.get("rules", []))
        else:
            selected = [key for key, rule in known.items() if args.category in rule.get("categories", [])]
    elif args.command == "check" and args.rule:
        selected = list(dict.fromkeys(args.rule))

    unknown = set(selected) - known.keys()
    if unknown:
        parser.error("unknown rule: " + ", ".join(sorted(unknown)))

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
        counts = {"PASS": 0, "FINDINGS": 0, "SKIPPED": 0, "INCOMPLETE": 0, "DEFERRED": 0}
        for key in selected:
            rule = known[key]
            status, findings = evaluate(
                root,
                rule,
                args.subject,
                pr_title=args.pr_title,
                git_base=args.git_base,
                git_range=args.git_range,
            )
            counts[status] = counts.get(status, 0) + 1
            report["results"].append({
                "id": key,
                "status": status,
                "lifecycle": rule["lifecycle"],
                "engine": rule["engine"],
                "findings": findings,
                "authority": rule["authority"],
            })
        states = {result["status"] for result in report["results"]}
        report["summary"] = {
            "totalEvaluated": len(report["results"]),
            "implementedShadow": sum(1 for r in report["results"] if r["lifecycle"] == "shadow"),
            "byStatus": counts,
        }
        report["status"] = next(
            (state for state in ("INCOMPLETE", "FINDINGS", "PASS") if state in states),
            "NO_CHECKS_RUN",
        )
    else:
        report["rules"] = [known[key] for key in selected]
        report["inventory"] = {
            k: v for k, v in pack["inventory"].items() if k != "categories"
        }
        if args.command == "rules" and args.category is not None:
            report["category"] = args.category
            if category_record is not None:
                report["categoryRecord"] = category_record
                if category_record.get("recovery") == "unverified-gap":
                    report["status"] = "UNVERIFIED_GAP"
                else:
                    report["status"] = "MAPPED" if selected else "UNMAPPED"
            else:
                report["status"] = "MAPPED" if selected else "UNMAPPED"
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
