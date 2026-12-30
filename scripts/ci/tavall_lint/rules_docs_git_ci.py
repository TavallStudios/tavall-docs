"""Git, Docs, Typed Doc Structure, Tavall CI, Build/Gradle, and Provenance rules."""
from __future__ import annotations

from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from check_commit_format import validate_git_range
from tavall_lint.ast_helpers import RepoSnapshot
from verify_docs import (
    markdown_without_fenced_code,
    tracked_docs,
    validate_markdown_links,
    validate_routing,
    validate_text_integrity,
    write_evidence,
)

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
LEGACY_PRIMARY_MODULE_TYPE = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?Primary(?:\s+module)?\s+type(?:\*\*)?\s*:\s*`?(LIBRARY|PROVIDER|ADAPTER|INTEGRATION)`?\b",
    re.IGNORECASE | re.MULTILINE,
)
DESCRIPTOR_STATUS_TOKENS = frozenset({"PROPOSED", "REVIEWED", "APPROVED", "NEEDS_OWNER_REVIEW", "STALE"})
TODO_META_REQUIRED_KEYS = ("source:", "repository:", "managed-by:", "format-version:", "source-commit:", "synced-at:")
ROUTINE_GRADLE_CLEAN = re.compile(r"\b(?:\./)?gradlew\s+[^\n]*\bclean\b")
RETIRED_MAVEN_ENV = "TAVALL_PRIVATE_MAVEN_REPOSITORY"
MVN_COMMAND_RE = re.compile(r"(?:^|[\s;&|])(?:\./)?mvnw?(?:\.cmd)?(?:\s|$)", re.IGNORECASE)
RETIRED_INFRA_RE = re.compile(
    r"\b(?:OVHcloud|ovh\.com|maven\.pkg\.github\.com|TAVALL_PRIVATE_MAVEN_REPOSITORY)\b",
    re.IGNORECASE,
)
PROVENANCE_PROVIDERS = frozenset({
    "antigravity-cli", "claude-code", "codex", "devin", "gemini-cli", "human", "ci", "unknown",
})
THREAD_TRAILER_RE = re.compile(r"^Thread:\s*(\S+)\s*$", re.MULTILINE)
HOST_PATH_RE = re.compile(r"^(?:/|~|[A-Za-z]:[\\/])")


def _parse_iso_utc(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _tavallai_roots(snap: RepoSnapshot) -> dict[Path, set[Path]]:
    roots: dict[Path, set[Path]] = {}
    for relative in snap.files():
        if ".tavallai" in relative.parts:
            index = relative.parts.index(".tavallai")
            root = Path(*relative.parts[: index + 1])
            roots.setdefault(root, set()).add(relative)
    return roots


def _provenance_manifest(snap: RepoSnapshot, root: Path) -> tuple[dict | None, str | None]:
    manifest_rel = root / "tavallai.json"
    manifest_pf = snap.parse(manifest_rel)
    if not manifest_pf:
        return None, f"{manifest_rel.as_posix()}: missing or unreadable manifest (incomplete)"
    try:
        manifest = json.loads(manifest_pf.text)
    except json.JSONDecodeError:
        return None, f"{manifest_rel.as_posix()}: invalid JSON manifest (incomplete)"
    if not isinstance(manifest, dict):
        return None, f"{manifest_rel.as_posix()}: manifest must be a JSON object (incomplete)"
    return manifest, None


def check_thread_index_fresh(snap: RepoSnapshot) -> tuple[str, list[str]]:
    roots = _tavallai_roots(snap)
    if not roots:
        return "NOT_APPLICABLE", ["No tracked .tavallai files"]
    findings: list[str] = []
    incomplete: list[str] = []
    now = datetime.now(timezone.utc)
    for root in sorted(roots):
        manifest, problem = _provenance_manifest(snap, root)
        if problem:
            incomplete.append(problem)
            continue
        if manifest.get("directoryType") == "MEMORY_PLANE":
            continue
        index_rel = root / "threads" / "index.json"
        if not (snap.root / index_rel).is_file():
            incomplete.append(f"{index_rel.as_posix()}: thread metadata missing (incomplete); run tavallai start")
            continue
        index_pf = snap.parse(index_rel)
        if not index_pf:
            incomplete.append(f"{index_rel.as_posix()}: unreadable thread index (incomplete)")
            continue
        try:
            data = json.loads(index_pf.text)
        except json.JSONDecodeError:
            incomplete.append(f"{index_rel.as_posix()}: invalid JSON thread index (incomplete)")
            continue
        threads = data.get("threads") if isinstance(data, dict) else None
        if not isinstance(threads, list):
            incomplete.append(f"{index_rel.as_posix()}: threads list missing (incomplete)")
            continue
        by_id: dict[str, dict] = {}
        seen_ids: set[str] = set()
        for entry in threads:
            if not isinstance(entry, dict):
                findings.append(f"{index_rel.as_posix()}: thread entry must be an object")
                continue
            thread_id = entry.get("id")
            if not isinstance(thread_id, str) or not thread_id:
                findings.append(f"{index_rel.as_posix()}: thread entry missing id")
                continue
            if thread_id in seen_ids:
                findings.append(f"{index_rel.as_posix()}: duplicate thread id {thread_id!r}")
            seen_ids.add(thread_id)
            by_id[thread_id] = entry
            provider = entry.get("provider")
            if provider not in PROVENANCE_PROVIDERS:
                findings.append(
                    f"{index_rel.as_posix()}: thread {thread_id!r} provider {provider!r} is not normalized to the canonical provider enum")
            observed = _parse_iso_utc(entry.get("observedAt"))
            if observed is None:
                findings.append(f"{index_rel.as_posix()}: thread {thread_id!r} has invalid observedAt {entry.get('observedAt')!r}")
            elif now - observed > timedelta(days=30):
                findings.append(
                    f"{index_rel.as_posix()}: thread {thread_id!r} observedAt {entry.get('observedAt')} is stale (>30 days); refresh or finalize it")
            ref = entry.get("ref")
            if isinstance(ref, str) and ref and not (snap.root / root / ref).is_file():
                incomplete.append(f"{root.as_posix()}/{ref}: referenced thread record missing (incomplete)")
        try:
            message = subprocess.check_output(
                ["git", "log", "-1", "--format=%B"], cwd=snap.root, stderr=subprocess.DEVNULL, text=True)
            commit_ts = subprocess.check_output(
                ["git", "log", "-1", "--format=%ct"], cwd=snap.root, stderr=subprocess.DEVNULL, text=True).strip()
            commit_date = datetime.fromtimestamp(int(commit_ts), tz=timezone.utc)
        except (OSError, ValueError, subprocess.CalledProcessError):
            message, commit_date = "", None
        for match in THREAD_TRAILER_RE.finditer(message):
            value = match.group(1)
            if ":" not in value:
                findings.append(f"commit trailer Thread: {value!r} is malformed; expected <provider>:<thread-id>")
                continue
            provider, thread_id = value.split(":", 1)
            if provider not in PROVENANCE_PROVIDERS:
                findings.append(f"commit trailer Thread provider {provider!r} is not in the canonical provider enum")
            entry = by_id.get(thread_id)
            if entry is None:
                findings.append(
                    f"{index_rel.as_posix()}: thread {thread_id} from commit trailer is not registered; run tavallai start/update to record it")
                continue
            observed = _parse_iso_utc(entry.get("observedAt"))
            if commit_date is not None and observed is not None and abs(commit_date - observed) > timedelta(days=7):
                findings.append(
                    f"{index_rel.as_posix()}: thread {thread_id} observedAt {entry.get('observedAt')} is older than 7 days from commit date")
    if incomplete:
        return "INCOMPLETE", incomplete + findings
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_run_active_lease(snap: RepoSnapshot) -> tuple[str, list[str]]:
    roots = _tavallai_roots(snap)
    if not roots:
        return "NOT_APPLICABLE", ["No tracked .tavallai files"]
    findings: list[str] = []
    incomplete: list[str] = []
    now = datetime.now(timezone.utc)
    for root in sorted(roots):
        manifest, problem = _provenance_manifest(snap, root)
        if problem:
            incomplete.append(problem)
            continue
        if manifest.get("directoryType") == "MEMORY_PLANE":
            continue
        active_rel = root / "runs" / "active.json"
        if not (snap.root / active_rel).is_file():
            incomplete.append(f"{active_rel.as_posix()}: active run metadata missing (incomplete)")
            continue
        active_pf = snap.parse(active_rel)
        if not active_pf:
            incomplete.append(f"{active_rel.as_posix()}: unreadable active run metadata (incomplete)")
            continue
        try:
            data = json.loads(active_pf.text)
        except json.JSONDecodeError:
            incomplete.append(f"{active_rel.as_posix()}: invalid JSON active run metadata (incomplete)")
            continue
        if not isinstance(data, dict):
            incomplete.append(f"{active_rel.as_posix()}: active run document must be an object (incomplete)")
            continue
        run = data.get("activeRun")
        if run is None:
            continue
        if not isinstance(run, dict):
            incomplete.append(f"{active_rel.as_posix()}: activeRun must be an object or null (incomplete)")
            continue
        run_id = run.get("runId", "<unknown>")
        provider = run.get("provider")
        if provider not in PROVENANCE_PROVIDERS:
            findings.append(
                f"{active_rel.as_posix()}: activeRun {run_id} provider {provider!r} is not normalized to the canonical provider enum")
        started = _parse_iso_utc(run.get("startedAt"))
        heartbeat = _parse_iso_utc(run.get("heartbeatAt"))
        expires = _parse_iso_utc(run.get("expiresAt"))
        if started is None:
            findings.append(
                f"{active_rel.as_posix()}: activeRun {run_id} has no valid startedAt; missing provenance metadata (incomplete)")
            continue
        if heartbeat is None or expires is None:
            findings.append(
                f"provenance.run-active-lease: {active_rel.as_posix()} activeRun {run_id} has been ACTIVE since {run.get('startedAt')} "
                f"with no heartbeat/expiry; expire it with tavallai finalize --status STALE.")
            continue
        stale = (now >= expires or now - heartbeat > timedelta(minutes=30) or now - started > timedelta(hours=24))
        if stale:
            findings.append(
                f"provenance.run-active-lease: {active_rel.as_posix()} activeRun {run_id} has been ACTIVE since {run.get('startedAt')} "
                f"with no fresh heartbeat (heartbeat {run.get('heartbeatAt')}, expires {run.get('expiresAt')}); "
                f"expire it with tavallai finalize --status STALE.")
    if incomplete:
        return "INCOMPLETE", incomplete + findings
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_cloud_ref_logical_path(snap: RepoSnapshot) -> tuple[str, list[str]]:
    roots = _tavallai_roots(snap)
    if not roots:
        return "NOT_APPLICABLE", ["No tracked .tavallai files"]
    cloud_files = [root / "refs" / "cloud.json" for root in sorted(roots)]
    cloud_files = [rel for rel in cloud_files if (snap.root / rel).is_file()]
    if not cloud_files:
        return "NOT_APPLICABLE", ["No tracked .tavallai/refs/cloud.json files"]
    findings: list[str] = []
    incomplete: list[str] = []
    for rel in cloud_files:
        root = rel.parent.parent
        manifest, problem = _provenance_manifest(snap, root)
        if problem:
            incomplete.append(problem)
            continue
        if manifest.get("directoryType") == "MEMORY_PLANE":
            continue
        pf = snap.parse(rel)
        if not pf:
            incomplete.append(f"{rel.as_posix()}: unreadable cloud ref (incomplete)")
            continue
        try:
            data = json.loads(pf.text)
        except json.JSONDecodeError:
            incomplete.append(f"{rel.as_posix()}: invalid JSON cloud ref (incomplete)")
            continue
        if not isinstance(data, dict):
            incomplete.append(f"{rel.as_posix()}: cloud ref must be an object (incomplete)")
            continue
        workspace = data.get("workspace")
        if not isinstance(workspace, str) or not workspace.strip():
            incomplete.append(f"{rel.as_posix()}: workspace field missing (incomplete)")
            continue
        if HOST_PATH_RE.match(workspace.strip()):
            findings.append(
                f"{rel.as_posix()}: 'workspace' must be a logical workspace id or repo-relative path, "
                f"not host path '{workspace}' (ops.nlew-no-conflation-or-host-path)")
    if incomplete:
        return "INCOMPLETE", incomplete + findings
    return ("FINDINGS", findings) if findings else ("PASS", [])


def git_text(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.PIPE, text=True, encoding="utf-8").strip()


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

    failures = validate_git_range(root, f"{merge_base.stdout.strip()}..HEAD")
    return ("FINDINGS", failures) if failures else ("PASS", [])


def check_working_tree_hygiene(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    try:
        files = snap.files()
        porcelain = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=snap.root, stderr=subprocess.PIPE, text=True, encoding="utf-8"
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
            path = snap.root / relative
            try:
                if path.is_file() and b"\r\n" in path.read_bytes():
                    findings.append(f"CRLF line-ending drift in tracked file: {relative.as_posix()}")
            except OSError:
                continue
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_local_ledgers(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    for relative in snap.files():
        if "archive" in {p.casefold() for p in relative.parts[:-1]}:
            continue
        lower = relative.name.casefold()
        if lower in PROHIBITED_LEDGER_EXACT or any(lower.endswith(sfx) for sfx in PROHIBITED_LEDGER_SUFFIXES):
            findings.append(f"Prohibited local orchestration ledger tracked in Git: {relative.as_posix()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_worker_lane_terminology(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [p for p in snap.files() if p.suffix.casefold() == ".md" and p.parts[:2] in {("docs", "quality"), ("docs", "architecture")}]
    if not files:
        return "NOT_APPLICABLE", ["No active quality or architecture docs found"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(markdown_without_fenced_code(pf.text).splitlines(), 1):
            lower = line.casefold()
            if any(tok in lower for tok in ("never use", "not lane", "instead of", "prohibited", "nlew", "workers, not lanes")):
                continue
            if WORKER_AS_LANE.search(line):
                findings.append(f"{pf.posix}:{lineno}: worker-as-lane phrasing violates canonical terminology")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_integration(snap: RepoSnapshot) -> tuple[str, list[str]]:
    if not (snap.root / "docs").is_dir():
        return "NOT_APPLICABLE", ["No docs/ directory in repository"]
    notes = StringIO()
    try:
        with redirect_stderr(notes):
            paths = tracked_docs(snap.root)
            validate_text_integrity(snap.root, paths)
            validate_markdown_links(snap.root, paths)
            validate_routing(snap.root)
            write_evidence("integration", len(paths))
    except SystemExit:
        msg = notes.getvalue().strip()
        return ("FINDINGS", [msg]) if msg else ("INCOMPLETE", ["Validator produced no result"])
    except (OSError, subprocess.CalledProcessError):
        return "INCOMPLETE", ["The Docs validator could not read its exact source"]
    return "PASS", []


def check_readme_duplicate_index(snap: RepoSnapshot) -> tuple[str, list[str]]:
    readme_path = snap.root / "README.md"
    if not readme_path.is_file():
        return "NOT_APPLICABLE", ["No root README.md in repository"]
    try:
        readme = readme_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "INCOMPLETE", ["Repository README could not be read"]
    headings = {" ".join(h.casefold().split()) for h in READ_ME_DOCUMENTATION.findall(markdown_without_fenced_code(readme))}
    if {"documentation", "documentation index"} <= headings:
        return "FINDINGS", ["README.md duplicates the Documentation section with a Documentation Index"]
    return "PASS", []


def check_readme_routing_links(snap: RepoSnapshot) -> tuple[str, list[str]]:
    readme_path = snap.root / "README.md"
    if not readme_path.is_file():
        return "NOT_APPLICABLE", ["No root README.md in repository"]
    try:
        readme = readme_path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "INCOMPLETE", ["Repository README could not be read"]
    findings: list[str] = []
    headings = {" ".join(h.casefold().split()) for h in READ_ME_DOCUMENTATION.findall(markdown_without_fenced_code(readme))}
    if "documentation" not in headings:
        findings.append("README.md is missing a Documentation routing section heading")
    notes = StringIO()
    try:
        with redirect_stderr(notes):
            validate_markdown_links(snap.root, [Path("README.md")])
    except SystemExit:
        msg = notes.getvalue().strip()
        if msg:
            findings.append(msg)
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_readme_module_completeness(snap: RepoSnapshot) -> tuple[str, list[str]]:
    module_readmes = [p for p in snap.files() if p.name == "README.md" and len(p.parts) >= 2 and p.parts[0] != "docs"]
    if not module_readmes:
        return "NOT_APPLICABLE", ["Repository has no sub-module README.md files outside docs/"]
    findings: list[str] = []
    for relative in module_readmes:
        pf = snap.parse(relative)
        if not pf:
            findings.append(f"{relative.as_posix()}: unreadable module README")
            continue
        text = markdown_without_fenced_code(pf.text)
        match = LEGACY_PRIMARY_MODULE_TYPE.search(text)
        if match:
            findings.append(f"{pf.posix}: legacy primary module type {match.group(1)} is a secondary role, not a primary type")
        module_ci = (snap.root / relative).parent / ".tavallci" / "ci.yaml"
        if module_ci.is_file() and ".tavallci/ci.yaml" not in text:
            findings.append(f"{pf.posix}: module has .tavallci/ci.yaml but README does not link it")
        notes = StringIO()
        try:
            with redirect_stderr(notes):
                validate_markdown_links(snap.root, [relative])
        except SystemExit:
            msg = notes.getvalue().strip()
            if msg:
                findings.append(msg)
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_agents_md_policy(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    for relative in snap.files():
        if relative.name.casefold() in {"agent.md", "agents.md"}:
            if len(relative.parts) >= 4 and relative.parts[:3] == ("plugins", "tavall-ai", "agents"):
                continue
            findings.append(f"Prohibited tracked instruction file outside exempt agent definitions: {relative.as_posix()}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


ATLAS_STORAGE_MARKERS = (
    "atlas.tavall.org",
    "Account Files",
    "Tavall Atlas",
    "43238458ddfd817bab11f0948874b6e3",
    "42f38458ddfd81008f59dd8f5cf7c9cb",
)
ATLAS_CHART_ID = re.compile(r"chart-[a-z0-9][a-z0-9-]*")


def check_atlas_storage(snap: RepoSnapshot) -> tuple[str, list[str]]:
    durable: list[Path] = []
    for relative in snap.files():
        if relative.suffix.casefold() != ".md" or relative.name.casefold() == "readme.md":
            continue
        if len(relative.parts) < 2 or relative.parts[0] != "docs":
            continue
        if relative.parts[1] in {"quality", "atlas"}:
            continue
        durable.append(relative)
    if not durable:
        return "NOT_APPLICABLE", ["No durable docs/**/*.md files outside docs/quality and docs/atlas"]
    findings: list[str] = []
    for relative in durable:
        try:
            text = (snap.root / relative).read_text(encoding="utf-8")
        except OSError:
            findings.append(f"{relative.as_posix()}: unreadable durable documentation")
            continue
        if any(marker in text for marker in ATLAS_STORAGE_MARKERS) or ATLAS_CHART_ID.search(text):
            continue
        findings.append(
            f"{relative.as_posix()}: durable documentation must be stored in Tavall Atlas first "
            "and link the Atlas page or a stable chart ID (atlas.storage-first)"
        )
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_uppercase_filenames(snap: RepoSnapshot) -> tuple[str, list[str]]:
    md_docs = [p for p in snap.files() if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".md" and p.name != "README.md"]
    if not md_docs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.md files"]
    findings = [
        f"{p.as_posix()}: documentation filename under docs/ must use uppercase descriptive naming"
        for p in md_docs
        if p.stem != p.stem.upper()
    ]
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_svg_diagrams(snap: RepoSnapshot) -> tuple[str, list[str]]:
    svgs = [p for p in snap.files() if p.parts[:1] == ("docs",) and p.suffix.casefold() == ".svg"]
    if not svgs:
        return "NOT_APPLICABLE", ["No tracked docs/**/*.svg files"]
    findings: list[str] = []
    for relative in svgs:
        try:
            tree = ET.parse(snap.root / relative)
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


def check_todo_projection(snap: RepoSnapshot) -> tuple[str, list[str]]:
    todo_path = snap.root / "TODO.md"
    if not todo_path.is_file():
        return "NOT_APPLICABLE", ["No root TODO.md in repository"]
    ci_yaml = snap.root / ".tavallci" / "ci.yaml"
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


def check_descriptor_integrity(snap: RepoSnapshot) -> tuple[str, list[str]]:
    inv = snap.root / "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md"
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
                findings.append(f"docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md:{lineno}: non-canonical descriptor status token {token!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_design_structure(snap: RepoSnapshot) -> tuple[str, list[str]]:
    design_docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and p.stem.endswith("_DESIGN") and "TEMPLATE" not in p.stem
    ]
    if not design_docs:
        return "NOT_APPLICABLE", ["No *_DESIGN.md documents under docs/"]
    findings: list[str] = []
    for p in design_docs:
        pf = snap.parse(p)
        if not pf:
            continue
        body = markdown_without_fenced_code(pf.text)
        if not re.search(r"^##\s+", body, re.MULTILINE):
            findings.append(f"{pf.posix}: DESIGN document must contain structured ## headings")
        if re.search(r"\bLifecycle:\s*`?FINAL`?\b", body) and re.search(r"\b(?:TBD|FIXME|TODO: fill)\b", body):
            findings.append(f"{pf.posix}: FINAL DESIGN document retains unresolved TBD/FIXME placeholder")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_progression_structure(snap: RepoSnapshot) -> tuple[str, list[str]]:
    prog_docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and p.stem.endswith("_PROGRESSION") and "TEMPLATE" not in p.stem
    ]
    if not prog_docs:
        return "NOT_APPLICABLE", ["No *_PROGRESSION.md documents under docs/"]
    findings: list[str] = []
    for p in prog_docs:
        pf = snap.parse(p)
        if not pf:
            continue
        if not re.search(r"^#\s+", pf.text, re.MULTILINE):
            findings.append(f"{pf.posix}: PROGRESSION document missing top-level H1 heading")
        if not re.search(r"status|timeline|update state|checkpoint|evidence", pf.text, re.IGNORECASE):
            findings.append(f"{pf.posix}: PROGRESSION document missing status/timeline/evidence structure")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_deployment_structure(snap: RepoSnapshot) -> tuple[str, list[str]]:
    dep_docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and p.stem.endswith("_DEPLOYMENT") and "TEMPLATE" not in p.stem
    ]
    if not dep_docs:
        return "NOT_APPLICABLE", ["No *_DEPLOYMENT.md documents under docs/"]
    findings: list[str] = []
    for p in dep_docs:
        pf = snap.parse(p)
        if not pf:
            continue
        if not re.search(r"target|artifact|environment|rollback|state", pf.text, re.IGNORECASE):
            findings.append(f"{pf.posix}: DEPLOYMENT document missing target/artifact/observed-state fields")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_general_article_marketing(snap: RepoSnapshot) -> tuple[str, list[str]]:
    typed_docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and any(p.stem.endswith(s) for s in ("_GENERAL", "_ARTICLE", "_MARKETING", "_PRODUCT", "_UX"))
        and "TEMPLATE" not in p.stem
    ]
    if not typed_docs:
        return "NOT_APPLICABLE", ["No GENERAL/ARTICLE/MARKETING/PRODUCT/UX documents under docs/"]
    findings: list[str] = []
    for p in typed_docs:
        pf = snap.parse(p)
        if not pf:
            continue
        if not re.search(r"^#\s+", pf.text, re.MULTILINE):
            findings.append(f"{pf.posix}: typed document missing H1 title")
        if re.search(r"\b(?:100% guaranteed|fake waitlist|unlimited free gpu)\b", pf.text, re.IGNORECASE):
            findings.append(f"{pf.posix}: prohibited unverified superlative or fake-scarcity claim")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_docs_no_retired_infra(snap: RepoSnapshot) -> tuple[str, list[str]]:
    docs = [
        p for p in snap.files()
        if p.parts[:1] == ("docs",) and p.suffix == ".md"
        and "archive" not in {part.casefold() for part in p.parts}
        and "progression" not in {part.casefold() for part in p.parts}
    ]
    if not docs:
        return "NOT_APPLICABLE", ["No active docs/ Markdown files"]
    findings: list[str] = []
    for p in docs:
        pf = snap.parse(p)
        if not pf:
            continue
        for lineno, line in enumerate(markdown_without_fenced_code(pf.text).splitlines(), 1):
            low = line.casefold()
            if any(w in low for w in ("retired", "historical", "superseded", "prohibited", "forbidden", "no ", "not ", "never", "remove", "migration debt", "replaces", "fallback")):
                continue
            if RETIRED_INFRA_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: active doc references retired OVH or GitHub Packages without historical/retired qualification")
    return ("FINDINGS", findings) if findings else ("PASS", [])


GHA_FORBIDDEN_PATTERNS = (
    (re.compile(r"maven\.pkg\.github\.com", re.IGNORECASE), "publishes to or resolves retired GitHub Packages (maven.pkg.github.com)"),
    (re.compile(r"\b(?:modal\s+(?:run|deploy|app)|runpod(?:ctl)?)\b", re.IGNORECASE), "invokes banned paid Modal/RunPod tests ($0 cash rule)"),
    (re.compile(r"\b(?:scp|rsync)\b[^\n]*\.jar\b|\bssh\b[^\n]*(?:systemctl\s+restart|prod-)", re.IGNORECASE), "bypasses typed Tavall CD to deploy directly to production"),
)


def check_github_actions_boundary(snap: RepoSnapshot) -> tuple[str, list[str]]:
    workflows = [
        p
        for p in snap.files()
        if len(p.parts) >= 3 and p.parts[:2] == (".github", "workflows") and p.suffix.casefold() in {".yml", ".yaml"}
    ]
    if not workflows:
        return "PASS", []
    findings: list[str] = []
    for rel in workflows:
        pf = snap.parse(rel)
        if not pf:
            findings.append(f"{rel.as_posix()}: unreadable GitHub Actions workflow file")
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for pattern, reason in GHA_FORBIDDEN_PATTERNS:
                if pattern.search(line):
                    findings.append(f"{pf.posix}:{lineno}: GitHub Actions workflow {reason}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_tavallci_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ci_files = [p for p in snap.files() if len(p.parts) >= 2 and p.parts[-2] == ".tavallci" and p.name == "ci.yaml"]
    if not ci_files:
        return "NOT_APPLICABLE", ["No tracked .tavallci/ci.yaml files"]
    findings: list[str] = []
    for relative in ci_files:
        pf = snap.parse(relative)
        if not pf:
            findings.append(f"{relative.as_posix()}: unreadable .tavallci/ci.yaml")
            continue
        base_dir = (snap.root / relative).parent.parent
        current_executor: str | None = None
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.split("#", 1)[0].strip()
            if not stripped:
                continue
            if SUSPENDED_ARCH_TOKEN.search(stripped):
                findings.append(f"{pf.posix}:{lineno}: declares suspended architecture-test token")
            if RESERVED_CI_PROP.search(stripped):
                findings.append(f"{pf.posix}:{lineno}: declares reserved Tavall CI property")
            exec_match = re.match(r"^executor:\s*([A-Za-z0-9_-]+)\s*$", stripped)
            if exec_match:
                current_executor = exec_match.group(1)
            if current_executor == "shell" and stripped.startswith("gradleProperties:"):
                findings.append(f"{pf.posix}:{lineno}: shell check cannot declare gradleProperties")
            script_match = re.match(r"^script:\s*['\"]?([^'\"]+)['\"]?\s*$", stripped)
            if script_match:
                if not (base_dir / script_match.group(1).strip()).is_file():
                    findings.append(f"{pf.posix}:{lineno}: declared script does not exist: {script_match.group(1)}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_exact_source_entrypoint(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ci_path = snap.root / ".tavallci" / "ci.yaml"
    if not ci_path.is_file():
        return "NOT_APPLICABLE", ["No root .tavallci/ci.yaml in repository"]
    pf = snap.parse(Path(".tavallci/ci.yaml"))
    if not pf:
        return "INCOMPLETE", [".tavallci/ci.yaml could not be read"]
    text = pf.text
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
        ep = snap.root / rel
        if ep.is_file():
            ep_pf = snap.parse(Path(rel))
            if ep_pf and "TAVALL_CI_EXPECTED_HEAD" not in ep_pf.text:
                findings.append(f"{rel}: must enforce TAVALL_CI_EXPECTED_HEAD exact-source check")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_architecture_test_suspension(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if (len(p.parts) >= 2 and p.parts[-2] == ".tavallci" and p.name == "ci.yaml")
        or p.name in GRADLE_SCRIPT_NAMES
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No .tavallci/ci.yaml or Gradle build scripts in repository"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            stripped = line.split("#", 1)[0].split("//", 1)[0].strip()
            if stripped and SUSPENDED_ARCH_TOKEN.search(stripped):
                findings.append(f"{pf.posix}:{lineno}: reactivating suspended ArchUnit/architectureTest gate is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_tavallai_format(snap: RepoSnapshot) -> tuple[str, list[str]]:
    ai_files = [p for p in snap.files() if ".tavallai" in p.parts]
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
        manifest = snap.root / ai_root / "tavallai.json"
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


def check_build_authority(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    for relative in snap.files():
        if relative.name in MAVEN_FILES or ".mvn" in relative.parts:
            findings.append(f"{relative.as_posix()}: Maven build file is prohibited under Gradle/Tavall Artifact Store policy")
        is_gradle = relative.name in GRADLE_SCRIPT_NAMES
        is_workflow = (
            len(relative.parts) >= 3
            and relative.parts[:2] == (".github", "workflows")
            and relative.suffix.casefold() in {".yml", ".yaml"}
        )
        is_script = (
            (relative.parts[:1] == ("scripts",) or ".tavallci" in relative.parts)
            and (relative.suffix.casefold() in {".sh", ".ps1", ".bash", ".zsh", ".cmd", ".bat"} or not relative.suffix)
        )
        if not (is_gradle or is_workflow or is_script):
            continue
        pf = snap.parse(relative)
        if not pf:
            continue
        if is_gradle:
            if "mavenLocal()" in pf.text:
                findings.append(f"{pf.posix}: mavenLocal() is prohibited as dependency authority")
            if "publishToMavenLocal" in pf.text:
                findings.append(f"{pf.posix}: publishToMavenLocal is prohibited; Maven Local is retired")
        if is_gradle or is_script:
            if "maven.pkg.github.com" in pf.text:
                findings.append(f"{pf.posix}: GitHub Packages (maven.pkg.github.com) is retired as artifact authority")
        if RETIRED_MAVEN_ENV in pf.text:
            findings.append(f"{pf.posix}: {RETIRED_MAVEN_ENV} is retired; Gradle dependency snapshots are the only build authority")
        if is_workflow or is_script:
            if "publishToMavenLocal" in pf.text:
                findings.append(f"{pf.posix}: publishToMavenLocal is prohibited; Maven Local is retired")
            if MVN_COMMAND_RE.search(pf.text):
                findings.append(f"{pf.posix}: Maven CLI (mvn/mvnw) is retired; Gradle is the only build tool")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_gradle_versioning(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.files()
    gradle_scripts = [p for p in files if p.name in GRADLE_SCRIPT_NAMES]
    if not gradle_scripts:
        return "NOT_APPLICABLE", ["No Gradle build scripts in repository"]
    findings: list[str] = []
    tracked_set = {p.as_posix() for p in files}
    if "gradlew" not in tracked_set or "gradle/wrapper/gradle-wrapper.properties" not in tracked_set:
        findings.append("Gradle repository is missing tracked gradlew or gradle/wrapper/gradle-wrapper.properties")
    for relative in gradle_scripts:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            code = line.split("//", 1)[0]
            if DYNAMIC_GRADLE_VERSION.search(code):
                findings.append(f"{pf.posix}:{lineno}: floating/dynamic Gradle dependency version is prohibited")
            if SIBLING_INCLUDE_BUILD.search(code):
                findings.append(f"{pf.posix}:{lineno}: arbitrary sibling ../ includeBuild is prohibited")
    props = snap.root / "gradle.properties"
    if props.is_file():
        pf = snap.parse(Path("gradle.properties"))
        if pf:
            for lineno, line in enumerate(pf.text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("version="):
                    val = stripped.split("=", 1)[1].strip()
                    if val and not CANONICAL_VERSION_RE.fullmatch(val):
                        findings.append(f"gradle.properties:{lineno}: non-canonical version format {val!r}")
    for relative in files:
        if relative.parts[:1] == (".tavallci",) and relative.suffix in {".sh", ".yaml"}:
            pf = snap.parse(relative)
            if pf:
                for lineno, line in enumerate(pf.text.splitlines(), 1):
                    if ROUTINE_GRADLE_CLEAN.search(line.split("#", 1)[0]):
                        findings.append(f"{pf.posix}:{lineno}: routine Gradle 'clean' in CI script is prohibited")
    return ("FINDINGS", findings) if findings else ("PASS", [])


SIMULATION_ATLAS_DOMAINS = frozenset({
    "inference-economics",
    "elastic-load-balancing",
    "chat-hosting-storage",
    "commerce-settlement",
    "cloud-delivery",
    "security-transport",
})
LLM_SIMULATION_DOMAINS = frozenset({
    "inference-economics",
    "elastic-load-balancing",
    "chat-hosting-storage",
})


def check_simulation_atlas_registry(snap: RepoSnapshot) -> tuple[str, list[str]]:
    registry_path = snap.root / "docs/quality/simulation-atlas-registry.json"
    if not registry_path.is_file():
        return "NOT_APPLICABLE", ["No docs/quality/simulation-atlas-registry.json in repository"]
    findings: list[str] = []
    try:
        data = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return "FINDINGS", [f"docs/quality/simulation-atlas-registry.json: invalid JSON ({exc})"]
    if data.get("schemaVersion") != "tavall.simulation-atlas/1":
        findings.append("docs/quality/simulation-atlas-registry.json: schemaVersion must be 'tavall.simulation-atlas/1'")
    authority_rel = data.get("authorityDoc")
    if authority_rel != "docs/quality/SIMULATION_ATLAS.md" or not (snap.root / str(authority_rel)).is_file():
        findings.append("docs/quality/simulation-atlas-registry.json: authorityDoc must point to existing docs/quality/SIMULATION_ATLAS.md")
    visual_rel = data.get("visualHtmlPath")
    visual_text = ""
    if not isinstance(visual_rel, str) or not (snap.root / visual_rel).is_file():
        findings.append("docs/quality/simulation-atlas-registry.json: visualHtmlPath must point to an existing HTML Simulation Atlas")
    else:
        visual_text = (snap.root / visual_rel).read_text(encoding="utf-8")
    simulations = data.get("simulations")
    if not isinstance(simulations, list) or not simulations:
        findings.append("docs/quality/simulation-atlas-registry.json: simulations list must be non-empty")
        return "FINDINGS", findings
    seen_ids: set[str] = set()
    for idx, sim in enumerate(simulations):
        if not isinstance(sim, dict):
            findings.append(f"docs/quality/simulation-atlas-registry.json: simulations[{idx}] must be an object")
            continue
        sim_id = sim.get("id")
        if not isinstance(sim_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", sim_id):
            findings.append(f"docs/quality/simulation-atlas-registry.json: simulations[{idx}].id must be lowercase kebab-case")
            continue
        if sim_id in seen_ids:
            findings.append(f"docs/quality/simulation-atlas-registry.json: duplicate simulation id {sim_id!r}")
        seen_ids.add(sim_id)
        for field in ("name", "repository", "entryPath", "testPath", "authorityDoc"):
            if not isinstance(sim.get(field), str) or not sim[field].strip():
                findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} missing required string field {field}")
        domain = sim.get("domain")
        if domain not in SIMULATION_ATLAS_DOMAINS:
            findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} has invalid domain {domain!r}")
        if sim.get("zeroCashSafe") is not True:
            findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} must declare zeroCashSafe: true")
        if domain in LLM_SIMULATION_DOMAINS:
            if sim.get("tracksPerUserConsumption") is not True:
                findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} must track single-user per-workload consumption")
            if sim.get("supportsProfitableSpeedForcing") is not True:
                findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} must support profitable speed forcing")
            budget = sim.get("reasoningBudgetDefaultTokens")
            if not isinstance(budget, int) or budget < 4096:
                findings.append(f"docs/quality/simulation-atlas-registry.json: {sim_id} must raise reasoningBudgetDefaultTokens >= 4096 for code/agentic work")
        if visual_text and sim_id not in visual_text:
            findings.append(f"{visual_rel}: missing rendered entry for simulation id {sim_id!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


DOCS_GIT_CI_ENGINES = {
    "working-tree-hygiene": check_working_tree_hygiene,
    "no-local-ledgers": check_no_local_ledgers,
    "worker-lane-terminology": check_worker_lane_terminology,
    "docs-integration": check_docs_integration,
    "readme-documentation": check_readme_duplicate_index,
    "readme-links": check_readme_routing_links,
    "readme-module-completeness": check_readme_module_completeness,
    "agents-md-policy": check_agents_md_policy,
    "atlas-storage": check_atlas_storage,
    "docs-uppercase-filenames": check_docs_uppercase_filenames,
    "svg-diagram": check_svg_diagrams,
    "todo-projection": check_todo_projection,
    "descriptor-integrity": check_descriptor_integrity,
    "docs-design-structure": check_docs_design_structure,
    "docs-progression-structure": check_docs_progression_structure,
    "docs-deployment-structure": check_docs_deployment_structure,
    "docs-general-article-marketing": check_docs_general_article_marketing,
    "docs-no-retired-infra": check_docs_no_retired_infra,
    "github-actions-boundary": check_github_actions_boundary,
    "tavallci-contract": check_tavallci_contract,
    "exact-source-entrypoint": check_exact_source_entrypoint,
    "architecture-test-suspension": check_architecture_test_suspension,
    "tavallai-format": check_tavallai_format,
    "thread-index-fresh": check_thread_index_fresh,
    "run-active-lease": check_run_active_lease,
    "nlew-cloud-ref-logical-path": check_cloud_ref_logical_path,
    "build-authority": check_build_authority,
    "gradle-versioning": check_gradle_versioning,
    "simulation-atlas-registry": check_simulation_atlas_registry,
}
