#!/usr/bin/env python3
"""Read the Tavall Lint rule pack and run deterministic validators in shadow or strict mode."""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

from check_commit_format import validate_git_range, validate_subject, validate_typed_block
from verify_docs import (
    markdown_without_fenced_code,
    repository_root,
    tracked_docs,
    validate_markdown_links,
    validate_routing,
    validate_text_integrity,
    write_evidence,
)

RULE_ID = re.compile(r"[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*)+")
EXECUTABLE_LIFECYCLES = frozenset({"shadow", "binding-ready"})
SUPPORTED = {
    "commit-format",
    "commit-range",
    "working-tree-hygiene",
    "no-local-ledgers",
    "worker-lane-terminology",
    "docs-integration",
    "readme-documentation",
    "readme-links",
    "readme-module-completeness",
    "agents-md-policy",
    "docs-uppercase-filenames",
    "svg-diagram",
    "todo-projection",
    "descriptor-integrity",
    "github-actions-boundary",
    "tavallci-contract",
    "exact-source-entrypoint",
    "architecture-test-suspension",
    "tavallai-format",
    "build-authority",
    "gradle-versioning",
    "secret-literals",
    "java-routes",
    "java-vendor-boundaries",
    "java-vendor-imports",
    "java-db-logging",
    "java-redis-fs-boundaries",
    "java-concurrency",
    "java-networking-boundaries",
    "java-custom-enum",
    "java-registry-singleton",
    "plaintext-tavall-urls",
    "deployment-db-manifests",
    "oxlint",
    "delegated-ai-qa",
}
READ_ME_DOCUMENTATION = re.compile(
    r"^ {0,3}#{1,6}[ \t]+(documentation(?:[ \t]+index)?)(?:[ \t]+#+)?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
SECRET_EXACT_NAMES = frozenset({"id_rsa", "id_ed25519", "id_dsa", ".env"})
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
ENV_ALLOWED_NAMES = frozenset({".env.example", ".env.sample", ".env.template"})
UNMERGED_CODES = frozenset({"UU", "AA", "DD", "AU", "UA", "DU", "UD"})
CRLF_TEXT_SUFFIXES = frozenset({".sh", ".py", ".md", ".yaml", ".yml", ".json", ".kts", ".gradle", ".java"})
PROHIBITED_LEDGER_EXACT = frozenset({"owner-asks.md", "orch-notes.md", "orch-state.md", "backlog.md"})
PROHIBITED_LEDGER_SUFFIXES = ("-brief.md", "-progress.md", "-result.md", "-handoff.md")
WORKER_AS_LANE = re.compile(
    r"\b(?:worker|orchestration|review|ci|execution|agent)\s+lanes?\b|\blane\s+(?:worker|slot|assignment)\b",
    re.IGNORECASE,
)
RESERVED_CI_PROP = re.compile(
    r"\b(?:org\.gradle\.|tavallCi|tavallSource|tavallDependency|tavallArtifact|tavallBuildPolicy)[A-Za-z0-9_.-]*"
)
SUSPENDED_ARCH_TOKEN = re.compile(r"\b(?:architectureTest|architecture-tests|ArchUnit)\b")
GRADLE_SCRIPT_NAMES = frozenset({"build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"})
MAVEN_FILES = frozenset({"pom.xml", "mvnw", "mvnw.cmd"})
DYNAMIC_GRADLE_VERSION = re.compile(r"""['"][^'"]+:(?:\+|latest\.release|latest\.integration)['"]""")
SIBLING_INCLUDE_BUILD = re.compile(r"""includeBuild\s*\(\s*['"]\.\./""")
CANONICAL_VERSION_RE = re.compile(r"^(?:0\.\d+\.\d+-SNAPSHOT|\d+\.\d+\.\d+(?:-(?:ALPHA|BETA|RELEASE)(?:\.\d+)?)?)$")
SECRET_LITERAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private key header", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("GitHub personal access token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("AWS access key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)
SPRING_MAPPING_LITERAL = re.compile(
    r"""@(?:Get|Post|Put|Patch|Delete|Request)Mapping\s*\(\s*(?:(?:value|path)\s*=\s*)?["']([^"']*)["']"""
)
JAVA_ROUTE_CONST = re.compile(r"""public\s+static\s+final\s+String\s+([A-Z0-9_]+)\s*=\s*"([^"]*)"\s*;""")
OWNED_VENDOR_BINARIES: dict[str, str] = {
    "ffmpeg": "tavall-ffmpeg",
    "ffprobe": "tavall-ffmpeg",
    "playwright": "tavall-playwright",
    "chromium": "tavall-chromium",
    "remotion": "tavall-remotion",
}
JAVA_PROCESS_EXEC = re.compile(
    r"""(?:new\s+ProcessBuilder\s*\(|Runtime\.getRuntime\(\)\.exec\s*\()[^;\n"']{0,120}["']([^"']+)["']"""
)
JAVA_RAW_DB_BYPASS = re.compile(r"\b(?:DriverManager\.getConnection|Persistence\.createEntityManagerFactory)\s*\(")
JAVA_PRINT_STACK_TRACE = re.compile(r"\.printStackTrace\s*\(\s*\)")
OWNED_VENDOR_IMPORTS: tuple[tuple[str, str], ...] = (
    ("org.opencv.", "tavall-open-cv"),
    ("org.bytedeco.opencv.", "tavall-open-cv"),
    ("com.microsoft.playwright.", "tavall-playwright"),
    ("net.bramp.ffmpeg.", "tavall-ffmpeg"),
)
JAVA_RAW_REDIS_CLIENT = re.compile(r"\b(?:RedisClient\.create|new\s+Jedis(?:Pool)?\s*\(|StatefulRedisConnection)\b")
JAVA_FS_REDIS_IMPORT = re.compile(r"^\s*import\s+(?:io\.lettuce|redis\.clients|org\.tavall\.database\.redis)\.", re.MULTILINE)
JAVA_RAW_THREAD_POOL = re.compile(r"\b(?:new\s+Thread\s*\(|Executors\.new(?:Fixed|Cached|Single|Scheduled)Thread(?:Pool|Executor)\s*\()")
JAVA_NETWORKING_FORBIDDEN_IMPORT = re.compile(r"^\s*import\s+(?:org\.tavall\.cloud\.node|org\.bukkit|net\.minecraft)\.", re.MULTILINE)
JAVA_CUSTOM_ENUM_DECL = re.compile(r"\bclass\s+([A-Za-z0-9_]+)\s+extends\s+CustomEnum\b")
JAVA_STATIC_REGISTRY = re.compile(r"\bstatic\s+(?:final\s+)?I[A-Za-z0-9_]*Registry\b")
PLAINTEXT_TAVALL_URL = re.compile(r"http://(?:[a-z0-9-]+\.)*tavall\.(?:org|com)\b", re.IGNORECASE)
PLAINTEXT_SCAN_SUFFIXES = frozenset({".java", ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".yaml", ".yml", ".properties", ".toml", ".sh"})
SQL_PRIVILEGE_ESCALATION = re.compile(
    r"\b(?:SUPERUSER|CREATEDB|CREATEROLE)\b",
    re.IGNORECASE,
)
LEGACY_PRIMARY_MODULE_TYPE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?Primary(?:\s+module)?\s+type(?:\*\*)?\s*:\s*`?(LIBRARY|PROVIDER|ADAPTER|INTEGRATION)`?\b",
    re.IGNORECASE | re.MULTILINE,
)
DESCRIPTOR_STATUS_TOKENS = frozenset({"PROPOSED", "REVIEWED", "APPROVED", "NEEDS_OWNER_REVIEW", "STALE"})
JS_TS_SUFFIXES = frozenset({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"})
TODO_META_REQUIRED_KEYS = ("source:", "repository:", "managed-by:", "format-version:", "source-commit:", "synced-at:")


def git_text(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=root, stderr=subprocess.PIPE, text=True, encoding="utf-8"
    ).strip()


def tracked_files(root: Path) -> list[Path]:
    output = subprocess.check_output(["git", "ls-files", "-z"], cwd=root, stderr=subprocess.PIPE)
    return [Path(item.decode("utf-8")) for item in output.split(b"\0") if item]


def finding_fingerprint(rule_id: str, finding: str) -> str:
    return sha256(f"{rule_id}::{finding}".encode("utf-8")).hexdigest()


def load_pack(root: Path) -> tuple[dict, list[dict], str]:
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
        if rule["lifecycle"] == "binding-ready" and rule["policyStatus"] != "approved":
            raise ValueError(f"{rule['id']}: blocking rules require approved policy")
        categories = rule.get("categories", [])
        if any(type(number) is not int or not 1 <= number <= category_count for number in categories):
            raise ValueError(f"{rule['id']}: category outside the linked inventory")
        if len(categories) != len(set(categories)):
            raise ValueError(f"{rule['id']}: duplicate inventory category")
    validate_inventory(inventory, {rule["id"]: rule for rule in rules})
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
        expected_fp = finding_fingerprint(entry["ruleId"], entry["finding"])
        if entry["fingerprint"] != expected_fp:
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
        if name not in ENV_ALLOWED_NAMES:
            if name in SECRET_EXACT_NAMES or name.startswith(".env.") or any(name.endswith(sfx) for sfx in SECRET_SUFFIXES):
                findings.append(f"Prohibited secret/credential filename tracked in Git: {relative.as_posix()}")
        if relative.suffix.casefold() in CRLF_TEXT_SUFFIXES:
            path = root / relative
            try:
                if path.is_file() and b"\r\n" in path.read_bytes():
                    findings.append(f"CRLF line-ending drift in tracked file: {relative.as_posix()}")
            except OSError:
                continue

    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_local_ledgers(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    findings: list[str] = []
    for relative in files:
        if "archive" in {p.casefold() for p in relative.parts[:-1]}:
            continue
        lower = relative.name.casefold()
        if lower in PROHIBITED_LEDGER_EXACT or any(lower.endswith(sfx) for sfx in PROHIBITED_LEDGER_SUFFIXES):
            findings.append(f"Prohibited local orchestration ledger tracked in Git: {relative.as_posix()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_worker_lane_terminology(root: Path) -> tuple[str, list[str]]:
    try:
        files = [
            p for p in tracked_files(root)
            if p.suffix.casefold() == ".md" and p.parts[:2] in {("docs", "quality"), ("docs", "architecture")}
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked documentation files could not be enumerated"]
    if not files:
        return "NOT_APPLICABLE", ["No active quality or architecture docs found"]
    findings: list[str] = []
    for relative in files:
        try:
            text = markdown_without_fenced_code((root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            lower = line.casefold()
            # Exempt lines that explicitly document or prohibit the rule itself, or discuss NLEW/Cloud lane topology
            if any(tok in lower for tok in ("never use", "not lane", "instead of", "prohibited", "nlew", "workers, not lanes")):
                continue
            if WORKER_AS_LANE.search(line):
                findings.append(f"{relative.as_posix()}:{lineno}: worker-as-lane phrasing violates canonical terminology")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_readme_duplicate_index(root: Path) -> tuple[str, list[str]]:
    readme_path = root / "README.md"
    if not readme_path.is_file():
        return "NOT_APPLICABLE", ["No root README.md in repository"]
    try:
        readme = readme_path.read_text(encoding="utf-8")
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
    if not readme_path.is_file():
        return "NOT_APPLICABLE", ["No root README.md in repository"]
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


def check_readme_module_completeness(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    module_readmes = [
        p for p in files
        if p.name == "README.md" and len(p.parts) >= 2 and p.parts[0] != "docs"
    ]
    if not module_readmes:
        return "NOT_APPLICABLE", ["Repository has no sub-module README.md files outside docs/"]
    findings: list[str] = []
    for relative in module_readmes:
        path = root / relative
        try:
            text = markdown_without_fenced_code(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            findings.append(f"{relative.as_posix()}: unreadable module README")
            continue
        match = LEGACY_PRIMARY_MODULE_TYPE.search(text)
        if match:
            findings.append(
                f"{relative.as_posix()}: legacy primary module type {match.group(1)} is a secondary role, not a primary type"
            )
        module_ci = path.parent / ".tavallci" / "ci.yaml"
        if module_ci.is_file() and ".tavallci/ci.yaml" not in text:
            findings.append(f"{relative.as_posix()}: module has .tavallci/ci.yaml but README does not link it")
        notes = StringIO()
        try:
            with redirect_stderr(notes):
                validate_markdown_links(root, [relative])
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


def check_docs_uppercase_filenames(root: Path) -> tuple[str, list[str]]:
    try:
        md_docs = [
            p for p in tracked_files(root)
            if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".md" and p.name != "README.md"
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked docs Markdown files could not be enumerated"]
    if not md_docs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.md files"]
    findings = [
        f"{p.as_posix()}: documentation filename under docs/ must use uppercase descriptive naming"
        for p in md_docs
        if p.stem != p.stem.upper()
    ]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_svg_diagrams(root: Path) -> tuple[str, list[str]]:
    try:
        svgs = [p for p in tracked_files(root) if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".svg"]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked SVG diagrams could not be enumerated"]
    if not svgs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.svg files"]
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


def check_todo_projection(root: Path) -> tuple[str, list[str]]:
    todo_path = root / "TODO.md"
    if not todo_path.is_file():
        return "NOT_APPLICABLE", ["No root TODO.md in repository"]
    # TavallStudios/tavall-docs retains global legacy authority during migration
    ci_yaml = root / ".tavallci" / "ci.yaml"
    if ci_yaml.is_file():
        try:
            if "repository: TavallStudios/tavall-docs" in ci_yaml.read_text(encoding="utf-8"):
                return "PASS", []
        except (OSError, UnicodeError):
            pass
    try:
        text = todo_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "INCOMPLETE", ["Root TODO.md could not be read"]
    findings: list[str] = []
    meta_match = re.search(r"<!--\s*tavall-todo-projection\b(.*?)-->", text, re.DOTALL)
    if not meta_match:
        findings.append("TODO.md: missing required <!-- tavall-todo-projection ... --> metadata block")
    else:
        meta_body = meta_match.group(1)
        for key in TODO_META_REQUIRED_KEYS:
            if key not in meta_body:
                findings.append(f"TODO.md: tavall-todo-projection metadata missing {key}")
    if "## Global authority" not in text:
        findings.append("TODO.md: missing '## Global authority' section pointing to TavallStudios/tavall-docs/TODO.md")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_descriptor_integrity(root: Path) -> tuple[str, list[str]]:
    inv = root / "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md"
    if not inv.is_file():
        return "NOT_APPLICABLE", ["Repository does not contain docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md"]
    try:
        text = markdown_without_fenced_code(inv.read_text(encoding="utf-8"))
    except (OSError, UnicodeError):
        return "INCOMPLETE", ["TAVALL_DESCRIPTOR_INVENTORY.md could not be read"]
    findings: list[str] = []
    status_col: int | None = None
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped.startswith("|"):
            status_col = None
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if all(set(c) <= {"-", ":", " "} and c for c in cells):
            continue
        if any(c.casefold() in {"status", "descriptor status"} for c in cells):
            for idx, c in enumerate(cells):
                if c.casefold() in {"status", "descriptor status"}:
                    status_col = idx
                    break
            continue
        if status_col is not None and status_col < len(cells):
            raw_val = cells[status_col].strip("` ")
            if not raw_val:
                continue
            token = raw_val.split()[0].strip("`*()")
            if token.isupper() and token not in DESCRIPTOR_STATUS_TOKENS:
                findings.append(
                    f"docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md:{lineno}: non-canonical descriptor status token {token!r}"
                )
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
        return "NOT_APPLICABLE", ["No tracked .tavallci/ci.yaml files"]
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


def check_exact_source_entrypoint(root: Path) -> tuple[str, list[str]]:
    ci_path = root / ".tavallci" / "ci.yaml"
    if not ci_path.is_file():
        return "NOT_APPLICABLE", ["No root .tavallci/ci.yaml in repository"]
    try:
        text = ci_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "INCOMPLETE", [".tavallci/ci.yaml could not be read"]
    findings: list[str] = []
    if not re.search(r"^version:\s*2\s*$", text, re.MULTILINE):
        findings.append(".tavallci/ci.yaml: must declare version: 2")
    if not re.search(r"^\s+repository:\s*\S+/\S+\s*$", text, re.MULTILINE):
        findings.append(".tavallci/ci.yaml: missing source.repository (<owner>/<name>)")
    if not re.search(r"^\s+provider:\s*github\s*$", text, re.MULTILINE):
        findings.append(".tavallci/ci.yaml: missing source.provider: github")
    defined_checks = set(re.findall(r"^  ([A-Za-z0-9_-]+):\s*$", text.split("checks:", 1)[1], re.MULTILINE)) if "checks:" in text else set()
    req_block = re.search(r"^requiredChecks:\s*\n((?:\s*-\s*\S+\s*\n?)+)", text, re.MULTILINE)
    if not req_block:
        findings.append(".tavallci/ci.yaml: missing requiredChecks list")
    else:
        for req in re.findall(r"^\s*-\s*([A-Za-z0-9_-]+)\s*$", req_block.group(1), re.MULTILINE):
            if req not in defined_checks:
                findings.append(f".tavallci/ci.yaml: requiredCheck {req!r} is not defined under checks:")
    for rel in ("scripts/ci/verify", "scripts/ci/run"):
        ep = root / rel
        if ep.is_file():
            try:
                ep_text = ep.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                findings.append(f"{rel}: unreadable CI entrypoint")
                continue
            if "TAVALL_CI_EXPECTED_HEAD" not in ep_text:
                findings.append(f"{rel}: must enforce TAVALL_CI_EXPECTED_HEAD exact-source check")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_architecture_test_suspension(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    targets = [
        p for p in files
        if (len(p.parts) >= 2 and p.parts[-2] == ".tavallci" and p.name == "ci.yaml")
        or p.name in GRADLE_SCRIPT_NAMES
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No .tavallci/ci.yaml or Gradle build scripts in repository"]
    findings: list[str] = []
    for relative in targets:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.split("#", 1)[0].split("//", 1)[0].strip()
            if not stripped:
                continue
            if SUSPENDED_ARCH_TOKEN.search(stripped):
                findings.append(
                    f"{relative.as_posix()}:{lineno}: reactivating suspended ArchUnit/architectureTest gate is prohibited"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_tavallai_format(root: Path) -> tuple[str, list[str]]:
    try:
        ai_files = [p for p in tracked_files(root) if ".tavallai" in p.parts]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked .tavallai files could not be enumerated"]
    if not ai_files:
        return "NOT_APPLICABLE", ["No tracked .tavallai files"]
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
            findings.append(
                f"{(ai_root / 'tavallai.json').as_posix()}: missing required schemaVersion field (legacy untyped root; read-only until migrated)"
            )
        dir_type = data.get("directoryType")
        if dir_type not in {"PROVENANCE", "MEMORY_PLANE"}:
            findings.append(
                f"{(ai_root / 'tavallai.json').as_posix()}: missing or unknown directoryType (expected PROVENANCE; legacy untyped root is read-only)"
            )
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


def check_gradle_versioning(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    gradle_scripts = [p for p in files if p.name in GRADLE_SCRIPT_NAMES]
    if not gradle_scripts:
        return "NOT_APPLICABLE", ["No Gradle build scripts in repository"]
    findings: list[str] = []
    tracked_set = {p.as_posix() for p in files}
    if "gradlew" not in tracked_set or "gradle/wrapper/gradle-wrapper.properties" not in tracked_set:
        findings.append("Gradle repository is missing tracked gradlew or gradle/wrapper/gradle-wrapper.properties")
    for relative in gradle_scripts:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if DYNAMIC_GRADLE_VERSION.search(code):
                findings.append(f"{relative.as_posix()}:{lineno}: floating/dynamic Gradle dependency version is prohibited")
            if SIBLING_INCLUDE_BUILD.search(code):
                findings.append(f"{relative.as_posix()}:{lineno}: arbitrary sibling ../ includeBuild is prohibited")
    props = root / "gradle.properties"
    if props.is_file():
        try:
            for lineno, line in enumerate(props.read_text(encoding="utf-8").splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("version="):
                    val = stripped.split("=", 1)[1].strip()
                    if val and not CANONICAL_VERSION_RE.fullmatch(val):
                        findings.append(f"gradle.properties:{lineno}: non-canonical version format {val!r}")
        except (OSError, UnicodeError):
            pass
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_secret_literals(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    findings: list[str] = []
    for relative in files:
        path = root / relative
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw or len(raw) > 2_000_000:
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "lint:allow-secret-fixture" in line:
                continue
            for label, pattern in SECRET_LITERAL_PATTERNS:
                if pattern.search(line):
                    if label == "private key header" and re.search(r"\.(?:contains|replace|startsWith|endsWith|indexOf)\s*\(", line):
                        continue
                    findings.append(f"{relative.as_posix()}:{lineno}: detected hardcoded {label}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_routes(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/test/" not in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java files could not be enumerated"]
    route_files = [p for p in java_files if p.name == "Routes.java"]
    controller_files = []
    for p in java_files:
        try:
            txt = (root / p).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if SPRING_MAPPING_LITERAL.search(txt):
            controller_files.append((p, txt))
    if not route_files and not controller_files:
        return "NOT_APPLICABLE", ["No Java Routes.java or Spring @*Mapping files in repository"]
    findings: list[str] = []
    route_modules = {p.parts[0] if len(p.parts) > 1 else "" for p in route_files}
    for relative in route_files:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        seen_paths: dict[str, str] = {}
        for name, val in JAVA_ROUTE_CONST.findall(text):
            if not val or not val.startswith("/"):
                findings.append(f"{relative.as_posix()}: route constant {name} must start with '/' (got {val!r})")
            if "//" in val:
                findings.append(f"{relative.as_posix()}: route constant {name} contains malformed double slash {val!r}")
            if val in seen_paths:
                findings.append(f"{relative.as_posix()}: duplicate route literal {val!r} in {name} and {seen_paths[val]}")
            else:
                seen_paths[val] = name
    for relative, text in controller_files:
        mod = relative.parts[0] if len(relative.parts) > 1 else ""
        for match in SPRING_MAPPING_LITERAL.finditer(text):
            val = match.group(1)
            if "//" in val:
                findings.append(f"{relative.as_posix()}: malformed double-slash route mapping {val!r}")
            if mod in route_modules and relative.name != "Routes.java":
                findings.append(
                    f"{relative.as_posix()}: inline string route {val!r} in @*Mapping; reference canonical Routes.java constant"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_vendor_boundaries(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for match in JAVA_PROCESS_EXEC.finditer(text):
            cmd = Path(match.group(1)).name.casefold()
            owner = OWNED_VENDOR_BINARIES.get(cmd)
            if owner and owner not in posix:
                findings.append(
                    f"{posix}: direct subprocess invocation of {cmd!r} bypasses canonical owner module {owner}"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_db_logging(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        is_db_owner = "tavall-database" in posix
        for lineno, line in enumerate(text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if not is_db_owner and JAVA_RAW_DB_BYPASS.search(code):
                findings.append(f"{posix}:{lineno}: raw JDBC/EntityManager factory bypass outside tavall-database owner")
            if JAVA_PRINT_STACK_TRACE.search(code):
                findings.append(f"{posix}:{lineno}: printStackTrace() is prohibited; log once via canonical Log")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_deployment_db_manifests(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    deploy_files = [p for p in files if len(p.parts) >= 2 and p.parts[-2] == ".tavallcd" and p.name == "deployment.json"]
    sql_files = [p for p in files if p.suffix.casefold() == ".sql"]
    if not deploy_files and not sql_files:
        return "NOT_APPLICABLE", ["No .tavallcd/deployment.json or .sql manifests in repository"]
    findings: list[str] = []
    for relative in deploy_files:
        try:
            data = json.loads((root / relative).read_text(encoding="utf-8"))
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
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            stmt = line.split("--", 1)[0]
            if ("CREATE ROLE" in stmt.upper() or "ALTER ROLE" in stmt.upper()) and SQL_PRIVILEGE_ESCALATION.search(stmt):
                findings.append(f"{relative.as_posix()}:{lineno}: runtime DB role must not grant SUPERUSER/CREATEDB/CREATEROLE")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_oxlint(root: Path) -> tuple[str, list[str]]:
    try:
        js_files = [
            p for p in tracked_files(root)
            if p.suffix.casefold() in JS_TS_SUFFIXES and "node_modules" not in p.parts
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked JS/TS files could not be enumerated"]
    if not js_files:
        return "NOT_APPLICABLE", ["No tracked JS/TS source files in repository"]
    oxlint_bin = shutil.which("oxlint")
    if not oxlint_bin:
        return "INCOMPLETE", ["JS/TS source files exist but oxlint binary is not installed on PATH"]
    proc = subprocess.run(
        [oxlint_bin, "--format", "unix", *[p.as_posix() for p in js_files]],
        cwd=root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return "PASS", []
    output = (proc.stdout + "\n" + proc.stderr).strip()
    lines = [ln for ln in output.splitlines() if ln.strip()][:50]
    return "FINDINGS", lines or ["oxlint reported violations"]


def check_delegated_ai_qa(root: Path) -> tuple[str, list[str]]:
    try:
        files = tracked_files(root)
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked repository files could not be enumerated"]
    tracked_set = {p.as_posix() for p in files}
    ai_test_candidates = [
        p for p in files
        if p.name in {
            "test_worker_session_name.py",
            "test_agent_identity.py",
            "test_budget_pacing.py",
            "test_worker_monitor.py",
            "test_prompt_contract.py",
        }
    ]
    qa_shims = [p for p in files if p.name == "qa_task_board.py"]
    if not ai_test_candidates and not qa_shims:
        return "NOT_APPLICABLE", ["No Tavall AI governance test suites or qa_task_board.py shim in repository"]
    findings: list[str] = []
    for test_file in ai_test_candidates:
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", str(root / test_file)],
            cwd=root, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()[-1:]
            findings.append(f"{test_file.as_posix()}: delegated Tavall AI governance test failed ({detail[0] if detail else proc.returncode})")
    for shim in qa_shims:
        try:
            text = (root / shim).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            findings.append(f"{shim.as_posix()}: unreadable qa_task_board.py shim")
            continue
        if "tavall-qa" not in text:
            findings.append(f"{shim.as_posix()}: legacy qa_task_board.py must delegate to typed tavall-qa CLI")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_vendor_imports(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped.startswith("import "):
                continue
            for pkg, owner in OWNED_VENDOR_IMPORTS:
                if pkg in stripped and owner not in posix:
                    findings.append(f"{posix}:{lineno}: direct vendor import {pkg}* bypasses canonical owner {owner}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_redis_fs_boundaries(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if "tavall-filesystem" in posix and JAVA_FS_REDIS_IMPORT.search(text):
            findings.append(f"{posix}: tavall-filesystem must remain Redis-free")
        if "tavall-database-redis" not in posix and "tavall-database" not in posix:
            for lineno, line in enumerate(text.splitlines(), 1):
                code = line.split("//", 1)[0]
                if JAVA_RAW_REDIS_CLIENT.search(code):
                    findings.append(f"{posix}:{lineno}: raw Redis client instantiation outside tavall-database-redis owner")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_concurrency(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        if "tavall-concurrency" in posix:
            continue
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if JAVA_RAW_THREAD_POOL.search(code):
                findings.append(f"{posix}:{lineno}: raw Thread/Executors pool creation bypasses tavall-concurrency")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_networking_boundaries(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [
            p for p in tracked_files(root)
            if p.suffix == ".java" and "src/main/java" in p.as_posix()
            and ("tavall-networking" in p.as_posix() and "cloud-networking" not in p.as_posix())
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java networking files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No generic tavall-networking Java sources in repository"]
    findings: list[str] = []
    for relative in java_files:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        if JAVA_NETWORKING_FORBIDDEN_IMPORT.search(text):
            findings.append(f"{relative.as_posix()}: generic tavall-networking must not import Cloud Node or Minecraft gameplay APIs")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_custom_enum(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    custom_enum_files: list[tuple[Path, str, str]] = []
    for relative in java_files:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        match = JAVA_CUSTOM_ENUM_DECL.search(text)
        if match:
            custom_enum_files.append((relative, text, match.group(1)))
    if not custom_enum_files:
        return "NOT_APPLICABLE", ["No CustomEnum subclasses in repository"]
    findings: list[str] = []
    for relative, text, cls_name in custom_enum_files:
        if re.search(rf"\bpublic\s+{re.escape(cls_name)}\s*\(", text):
            findings.append(f"{relative.as_posix()}: CustomEnum subclass {cls_name} must not declare a public constructor")
        if re.search(r"\bpublic\s+static\s+[A-Za-z0-9_<>\[\],\s]+\s+(?:valueOf|values)\s*\(", text):
            findings.append(f"{relative.as_posix()}: CustomEnum subclass {cls_name} must not add redundant static valueOf/values forwarders")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_java_registry_singleton(root: Path) -> tuple[str, list[str]]:
    try:
        java_files = [p for p in tracked_files(root) if p.suffix == ".java" and "src/main/java" in p.as_posix()]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked Java production files could not be enumerated"]
    if not java_files:
        return "NOT_APPLICABLE", ["No Java src/main/java files in repository"]
    findings: list[str] = []
    for relative in java_files:
        posix = relative.as_posix()
        if "tavall-registry" in posix:
            continue
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if JAVA_STATIC_REGISTRY.search(code):
                findings.append(f"{posix}:{lineno}: static IRegistry singleton field is prohibited; bind via TIDI generation lifecycle")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_plaintext_tavall_urls(root: Path) -> tuple[str, list[str]]:
    try:
        files = [
            p for p in tracked_files(root)
            if p.suffix.casefold() in PLAINTEXT_SCAN_SUFFIXES
            and p.parts[:1] != ("docs",)
            and "src/test/" not in p.as_posix()
            and not p.name.startswith("test_")
        ]
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["Tracked source/config files could not be enumerated"]
    if not files:
        return "NOT_APPLICABLE", ["No non-test source/config files to scan for plaintext Tavall URLs"]
    findings: list[str] = []
    for relative in files:
        try:
            text = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "lint:allow-http-fixture" in line:
                continue
            if PLAINTEXT_TAVALL_URL.search(line):
                findings.append(f"{relative.as_posix()}:{lineno}: plaintext http:// Tavall domain URL is prohibited; use https://")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def evaluate(
    root: Path,
    rule: dict,
    subject: str | None = None,
    *,
    pr_title: str | None = None,
    git_base: str | None = None,
    git_range: str | None = None,
    authority_root: Path | None = None,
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
    if engine == "working-tree-hygiene":
        return check_working_tree_hygiene(root)
    if engine == "no-local-ledgers":
        return check_no_local_ledgers(root)
    if engine == "worker-lane-terminology":
        return check_worker_lane_terminology(root)
    if engine == "readme-documentation":
        return check_readme_duplicate_index(root)
    if engine == "readme-links":
        return check_readme_routing_links(root)
    if engine == "readme-module-completeness":
        return check_readme_module_completeness(root)
    if engine == "agents-md-policy":
        return check_agents_md_policy(root)
    if engine == "docs-uppercase-filenames":
        return check_docs_uppercase_filenames(root)
    if engine == "svg-diagram":
        return check_svg_diagrams(root)
    if engine == "todo-projection":
        return check_todo_projection(root)
    if engine == "descriptor-integrity":
        return check_descriptor_integrity(root)
    if engine == "github-actions-boundary":
        return check_github_actions_boundary(root)
    if engine == "tavallci-contract":
        return check_tavallci_contract(root)
    if engine == "exact-source-entrypoint":
        return check_exact_source_entrypoint(root)
    if engine == "architecture-test-suspension":
        return check_architecture_test_suspension(root)
    if engine == "tavallai-format":
        return check_tavallai_format(root)
    if engine == "build-authority":
        return check_build_authority(root)
    if engine == "gradle-versioning":
        return check_gradle_versioning(root)
    if engine == "secret-literals":
        return check_secret_literals(root)
    if engine == "java-routes":
        return check_java_routes(root)
    if engine == "java-vendor-boundaries":
        return check_java_vendor_boundaries(root)
    if engine == "java-vendor-imports":
        return check_java_vendor_imports(root)
    if engine == "java-db-logging":
        return check_java_db_logging(root)
    if engine == "java-redis-fs-boundaries":
        return check_java_redis_fs_boundaries(root)
    if engine == "java-concurrency":
        return check_java_concurrency(root)
    if engine == "java-networking-boundaries":
        return check_java_networking_boundaries(root)
    if engine == "java-custom-enum":
        return check_java_custom_enum(root)
    if engine == "java-registry-singleton":
        return check_java_registry_singleton(root)
    if engine == "plaintext-tavall-urls":
        return check_plaintext_tavall_urls(root)
    if engine == "deployment-db-manifests":
        return check_deployment_db_manifests(root)
    if engine == "oxlint":
        return check_oxlint(root)
    if engine == "delegated-ai-qa":
        return check_delegated_ai_qa(root)
    if engine == "docs-integration":
        if not (root / "docs").is_dir():
            return "NOT_APPLICABLE", ["No docs/ directory in repository"]
        notes = StringIO()
        try:
            with redirect_stderr(notes):
                paths = tracked_docs(root)
                validate_text_integrity(root, paths)
                validate_markdown_links(root, paths)
                validate_routing(root)
                write_evidence("integration", len(paths))
        except SystemExit:
            msg = notes.getvalue().strip()
            return ("FINDINGS", [msg]) if msg else ("INCOMPLETE", ["Validator produced no result"])
        except (OSError, subprocess.CalledProcessError):
            return "INCOMPLETE", ["The Docs validator could not read its exact source"]
        return "PASS", []
    return "INCOMPLETE", [f"Unsupported executable engine: {engine}"]


def apply_baseline(
    results: list[dict],
    baseline_entries: list[dict],
    today: date,
) -> tuple[list[dict], list[str], list[str]]:
    """Reconcile findings against evidenced baseline entries.

    Returns (updated_results, expired_errors, stale_errors).
    """
    by_key: dict[tuple[str, str], dict] = {
        (e["ruleId"], e["fingerprint"]): e for e in baseline_entries
    }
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
            review_by = date.fromisoformat(b["reviewBy"])
            if today > review_by:
                expired_errors.append(
                    f"EXPIRED_BASELINE {b['id']} ({b['ruleId']}): reviewBy={b['reviewBy']} expired on {today.isoformat()}"
                )
                new_findings.append(f"[EXPIRED BASELINE {b['id']}] {f}")
            else:
                debt_findings.append({
                    "baselineId": b["id"],
                    "finding": f,
                    "owner": b["owner"],
                    "issueRef": b["issueRef"],
                    "reviewBy": b["reviewBy"],
                })
        entry["findings"] = new_findings
        entry["debtFindings"] = debt_findings
        if not new_findings and debt_findings:
            entry["status"] = "DEBT"
        updated.append(entry)

    stale_errors: list[str] = []
    for b in baseline_entries:
        if b["ruleId"] in evaluated_rule_ids and b["id"] not in matched_ids:
            stale_errors.append(
                f"STALE_BASELINE {b['id']} ({b['ruleId']}): baselined violation no longer exists; remove entry"
            )
    return updated, expired_errors, stale_errors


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
    check = commands.add_parser("check")
    check.add_argument("--mode", choices=("shadow", "strict"), default="shadow")
    check.add_argument("--target", type=Path, help="Target repository root (defaults to tavall-docs root)")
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
            print("error: category is outside the linked inventory", file=sys.stderr)
            return 64
        category_record = _category_entry(pack, args.category)
        if category_record is not None:
            selected = list(category_record.get("rules", []))
        else:
            selected = [key for key, rule in known.items() if args.category in rule.get("categories", [])]
    elif args.command == "check" and args.rule:
        selected = list(dict.fromkeys(args.rule))

    unknown = set(selected) - known.keys()
    if unknown:
        print("error: unknown rule: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 64

    if args.command == "check":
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

        baseline_entries: list[dict] = []
        if not args.no_baseline:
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
            status, findings = evaluate(
                target_root,
                rule,
                args.subject,
                pr_title=args.pr_title,
                git_base=args.git_base,
                git_range=args.git_range,
                authority_root=authority_root,
            )
            raw_results.append({
                "id": key,
                "status": status,
                "lifecycle": rule["lifecycle"],
                "severity": rule.get("severity", "ERROR"),
                "engine": rule["engine"],
                "findings": findings,
                "authority": rule["authority"],
            })

        results, expired_errors, stale_errors = apply_baseline(raw_results, baseline_entries, today)
        counts = {"PASS": 0, "DEBT": 0, "FINDINGS": 0, "NOT_APPLICABLE": 0, "SKIPPED": 0, "INCOMPLETE": 0, "DEFERRED": 0}
        for r in results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        report["results"] = results
        report["baselineIssues"] = {"expired": expired_errors, "stale": stale_errors}
        report["summary"] = {
            "totalEvaluated": len(results),
            "executableRules": sum(1 for r in results if r["lifecycle"] in EXECUTABLE_LIFECYCLES),
            "byStatus": counts,
        }

        has_incomplete = counts["INCOMPLETE"] > 0
        has_findings = counts["FINDINGS"] > 0 or bool(expired_errors) or bool(stale_errors)
        if has_incomplete:
            report["status"] = "INCOMPLETE"
            exit_code = 2 if mode == "strict" else 0
        elif has_findings:
            report["status"] = "FINDINGS"
            exit_code = 1 if mode == "strict" else 0
        elif counts["PASS"] > 0 or counts["DEBT"] > 0 or counts["NOT_APPLICABLE"] > 0:
            report["status"] = "PASS_WITH_DEBT" if counts["DEBT"] > 0 else "PASS"
            exit_code = 0
        else:
            report["status"] = "NO_CHECKS_RUN"
            exit_code = 2 if mode == "strict" else 0

        print(json.dumps(report, indent=2, ensure_ascii=False))
        return exit_code

    report["rules"] = [known[key] for key in selected]
    report["inventory"] = {k: v for k, v in pack["inventory"].items() if k != "categories"}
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
