"""Owner invariants from 2026-12-10: prod Linux user isolation, media evidence, CI no-regression, version drift."""
from __future__ import annotations

import json
import re
import subprocess

from tavall_lint.ast_helpers import RepoSnapshot

# --- security.prod-service-linux-user-isolation ---------------------------------------------

PROD_HARDENING = ("NoNewPrivileges", "ProtectSystem", "ProtectHome", "PrivateTmp")
CONTROL_IDENTITY = "tavall-cloud"
DEV_ONLY_MARKERS = ("tavall:dev-host", "lint:allow-dev-sudo")
DEV_PATH_HINTS = ("dev-storage", "/dev/", "development", "-dev.", "-dev-", "/dev-")


def _is_dev_unit(posix: str, text: str) -> bool:
    lowered = posix.casefold()
    return any(m in text for m in DEV_ONLY_MARKERS) or any(h in lowered for h in DEV_PATH_HINTS)


def _directive(text: str, key: str) -> str | None:
    match = re.search(rf"(?m)^\s*{key}\s*=\s*(\S.*?)\s*$", text)
    return match.group(1) if match else None


def check_prod_service_linux_isolation(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Prod services run as their own non-root Linux user with a hardened sandbox.

    NLEW_AND_SERVICE_OWNERSHIP.md "Linux-user permission roles": the CONTROL identity
    (tavall-cloud) is never an execution identity for product runtimes; every identity is
    a distinct non-root user. Dev hosts keep operator sudo, so dev-only units are exempt.
    """
    units = [p for p in snap.files() if p.name.endswith((".service", ".service.in", ".service.tmpl"))]
    if not units:
        return "NOT_APPLICABLE", ["No systemd service units in repository"]
    findings: list[str] = []
    for relative in units:
        pf = snap.parse(relative)
        if not pf or "[Service]" not in pf.text or _is_dev_unit(pf.posix, pf.text):
            continue
        if "lint:allow-shared-service-user" in pf.text:
            continue
        user = _directive(pf.text, "User")
        unit_name = relative.name.split(".service")[0].rstrip("@")
        if user is None or user in {"root", "0"}:
            findings.append(f"{pf.posix}: prod service has no dedicated non-root User= (got {user or 'none'})")
        elif user == CONTROL_IDENTITY and not unit_name.startswith(CONTROL_IDENTITY):
            findings.append(
                f"{pf.posix}: product runtime runs as the CONTROL identity '{CONTROL_IDENTITY}'; "
                "give the service its own Linux user (per-service run-as, e.g. User=%i or a drop-in)"
            )
        for key in PROD_HARDENING:
            if _directive(pf.text, key) in {None, "no", "false"}:
                findings.append(f"{pf.posix}: prod service missing hardening {key}=")
    sudoers = [p for p in snap.files() if "sudoers" in p.as_posix()]
    for relative in sudoers:
        pf = snap.parse(relative)
        if not pf or _is_dev_unit(pf.posix, pf.text):
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if re.search(r"^\s*tavall-(?!ci\b|ops\b)[a-z-]+\s+ALL\s*=", line):
                findings.append(f"{pf.posix}:{lineno}: prod service user granted sudo; prod runtimes get no sudo")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- evidence.user-visible-change-media ------------------------------------------------------

MEDIA_REF = re.compile(r"(?i)\.(png|jpe?g|gif|webp|mp4|webm|mov)\b|screenshot|recording|video:")
USER_VISIBLE = re.compile(r"(?i)\b(page|ui|ux|strip|dashboard|landing|chat|screen|dropdown|button|modal|layout|frontend)\b")
DELIVERED = re.compile(r"(?i)\b(DEPLOYED|LIVE|SHIPPED|DELIVERED)\b")


def check_user_visible_change_media(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Owner 2026-12-10: every delivered user-visible change carries a screenshot or video.

    PROGRESSION/DEPLOYMENT sections that claim a user-visible surface DEPLOYED/LIVE must
    cite image/video evidence; agent run records flagged userVisible need mediaEvidence.
    """
    docs = [p for p in snap.files() if p.suffix == ".md" and re.search(r"(?i)progression|deployment", p.name)]
    runs = [p for p in snap.files() if p.suffix == ".json" and ".tavallai" in p.parts and "runs" in p.parts]
    if not docs and not runs:
        return "NOT_APPLICABLE", ["No PROGRESSION/DEPLOYMENT docs or .tavallai run records"]
    findings: list[str] = []
    for relative in docs:
        pf = snap.parse(relative)
        if not pf:
            continue
        sections = re.split(r"(?m)^(?=#{2,4} )", pf.text)
        line_base = 1
        for section in sections:
            heading = section.splitlines()[0] if section else ""
            if (DELIVERED.search(section) and USER_VISIBLE.search(heading or section[:400])
                    and not MEDIA_REF.search(section) and "lint:allow-no-media" not in section):
                findings.append(f"{pf.posix}:{line_base}: user-visible '{heading.strip('# ')[:60]}' claims delivery without screenshot/video evidence")
            line_base += section.count("\n")
    for relative in runs:
        pf = snap.parse(relative)
        if not pf:
            continue
        try:
            record = json.loads(pf.text)
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("userVisible") is True and not record.get("mediaEvidence"):
            findings.append(f"{pf.posix}: userVisible run record has no mediaEvidence (screenshot/video paths or links)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- ci.no-regression-invariants -------------------------------------------------------------

CI_FULL_RERUN = re.compile(r"--rerun-tasks|--no-build-cache|cleanBuildCache|\bgradlew?\s+(?:\S+\s+)*clean\b")
CI_UNSCOPED_TESTS = re.compile(r"(?m)^\s*(?:-\s*)?(?:tests|testScope|scope)\s*:\s*[\"']?(all|full|everything)[\"']?\s*$")


def check_ci_no_regression(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Owner 2026-12-10: CI speed is P0; never retest unchanged modules or repeat builds.

    CI definitions must not force full reruns (--rerun-tasks, --no-build-cache, clean),
    must not declare unscoped "all" test sets, and must not repeat an identical step.
    """
    ci_files = [
        p for p in snap.files()
        if (".tavallci" in p.parts and p.suffix in {".yaml", ".yml", ".json"})
        or (p.parts[:2] == (".github", "workflows") and p.suffix in {".yaml", ".yml"})
    ]
    if not ci_files:
        return "NOT_APPLICABLE", ["No .tavallci or workflow CI definitions"]
    findings: list[str] = []
    for relative in ci_files:
        pf = snap.parse(relative)
        if not pf:
            continue
        seen: dict[str, int] = {}
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-full-ci" in line:
                continue
            if CI_FULL_RERUN.search(line):
                findings.append(f"{pf.posix}:{lineno}: CI forces a full rebuild/rerun; use the build cache and changed-module selection")
            if CI_UNSCOPED_TESTS.search(line):
                findings.append(f"{pf.posix}:{lineno}: unscoped test set; select tests for changed modules and mapped risk only")
            command = re.sub(r"\s+", " ", line.split("run:", 1)[1]).strip() if "run:" in line else ""
            if command and ("gradle" in command or "test" in command or "build" in command):
                if command in seen:
                    findings.append(f"{pf.posix}:{lineno}: repeats step from line {seen[command]} ('{command[:60]}'); build/test once per run")
                else:
                    seen[command] = lineno
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- deployment.version-drift-current-main ---------------------------------------------------

MAX_DRIFT_COMMITS = 20
MAX_DRIFT_SECONDS = 48 * 3600


def _git(snap: RepoSnapshot, *args: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(snap.root), *args], capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return None


def check_version_drift(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Owner 2026-12-10: deployed runtimes stay current with main (no Nov-26 builds on Dec 10).

    ACTIVE runtime lineage recorded in .tavallcd must point at a commit on main's history
    that is within MAX_DRIFT_COMMITS first-parent commits and 48h of HEAD.
    """
    lineage = [p for p in snap.files() if ".tavallcd" in p.parts and p.suffix == ".json"]
    if not lineage:
        return "NOT_APPLICABLE", ["No .tavallcd runtime lineage in repository"]
    head_time = _git(snap, "log", "-1", "--format=%ct", "HEAD")
    findings: list[str] = []
    for relative in lineage:
        pf = snap.parse(relative)
        if not pf:
            continue
        try:
            record = json.loads(pf.text)
        except ValueError:
            continue
        if not isinstance(record, dict) or (record.get("serviceRuntime") or {}).get("traffic") != "ACTIVE":
            continue
        revision = (record.get("source") or {}).get("revision")
        if not revision or not head_time:
            continue
        behind = _git(snap, "rev-list", "--first-parent", "--count", f"{revision}..HEAD")
        rev_time = _git(snap, "log", "-1", "--format=%ct", revision)
        if behind is None or rev_time is None:
            findings.append(f"{pf.posix}: ACTIVE revision {revision[:12]} is not in this repository's history")
            continue
        if int(behind) > MAX_DRIFT_COMMITS and int(head_time) - int(rev_time) > MAX_DRIFT_SECONDS:
            findings.append(
                f"{pf.posix}: ACTIVE revision {revision[:12]} is {behind} commits and "
                f"{(int(head_time) - int(rev_time)) // 3600}h behind HEAD; the Factory must redeploy current main"
            )
    return ("FINDINGS", findings) if findings else ("PASS", [])




# --- agent.no-doc-section-skill-adapters -----------------------------------------------------

DOC_ADAPTER_REFRESH = re.compile(r"Refresh the exact section projection when canonical authority changes")
DOC_ADAPTER_APPLY = re.compile(r"(?m)^description:\s*['\"]?Apply\s+.+?\s+from\s+docs/")
DOC_INDEX_DESC = re.compile(r"(?m)^description:\s*['\"]?Canonical entry and section index for\s+")


def check_no_doc_section_skill_adapters(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """AGENT_ARCHITECTURE.md §6 + owner 2026-12-11: do not produce per-heading doc-section skills.

    The docs agent reads exact sections JIT; always-loaded per-heading skill adapters and
    section-index wrapper skills waste prompt budget and drift from canonical docs.
    """
    skills = [p for p in snap.files() if p.name == "SKILL.md" and "agents" in p.parts]
    if not skills:
        return "NOT_APPLICABLE", ["No agent SKILL.md files in repository"]
    findings: list[str] = []
    for relative in skills:
        pf = snap.parse(relative)
        if not pf or "lint:allow-doc-section-skill" in pf.text:
            continue
        if (
            DOC_ADAPTER_REFRESH.search(pf.text)
            or DOC_INDEX_DESC.search(pf.text)
            or (DOC_ADAPTER_APPLY.search(pf.text) and re.search(r"(?m)^document:\s*docs/", pf.text))
        ):
            findings.append(
                f"{pf.posix}: per-heading doc-section or section-index skill adapter; "
                "remove it, read the section JIT via tavall-docs-agent, and enforce invariants via lint rules"
            )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- agent.registry-projections-identical ----------------------------------------------------

ROOT_REGISTRY = "registry.yaml"
ORCH_REGISTRY = "agents/tavall-orchestrator/skills/tavall-skill-orchestrator/registry.yaml"


def check_registry_projections_identical(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """AGENT_ARCHITECTURE.md §7: plugin registry projections must stay byte-identical."""
    files = {p.as_posix(): p for p in snap.files()}
    has_root = ROOT_REGISTRY in files
    has_orch = ORCH_REGISTRY in files
    if not has_root and not has_orch:
        return "NOT_APPLICABLE", ["No Tavall plugin registry.yaml projections in repository"]
    if not has_root or not has_orch:
        missing = ORCH_REGISTRY if has_root else ROOT_REGISTRY
        return "FINDINGS", [f"{missing}: missing paired registry projection; keep both registry.yaml files byte-identical"]
    root_bytes = (snap.root / ROOT_REGISTRY).read_bytes()
    orch_bytes = (snap.root / ORCH_REGISTRY).read_bytes()
    if root_bytes != orch_bytes:
        return "FINDINGS", [
            f"{ROOT_REGISTRY} and {ORCH_REGISTRY} differ; regenerate projections so both files are byte-identical"
        ]
    return "PASS", []


# --- docs.readme-no-private-infra-leak -------------------------------------------------------

PRIVATE_README_LEAK = re.compile(
    r"(/srv/dev-storage/|/home/ubuntu/|\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})\b|https?://app\.notion\.com/p/)"
)


def check_readme_no_private_infra_leak(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """README_STANDARDS.md Public README Rule: READMEs must not leak private host paths, RFC1918 IPs, or private Notion links."""
    readmes = [p for p in snap.files() if p.name == "README.md"]
    if not readmes:
        return "NOT_APPLICABLE", ["No README.md files in repository"]
    findings: list[str] = []
    for relative in readmes:
        pf = snap.parse(relative)
        if not pf or "lint:allow-private-readme" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-private-readme" in line:
                continue
            m = PRIVATE_README_LEAK.search(line)
            if m:
                findings.append(
                    f"{pf.posix}:{lineno}: README contains private infrastructure reference '{m.group(1)}'; "
                    "curate public orientation and move private operational details to private docs"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- git.no-human-review-gate-block ----------------------------------------------------------

HUMAN_REVIEW_GATE = re.compile(
    r"(?i)(required_approving_review_count\s*:\s*[1-9]|review_gate\s*:\s*['\"]?required['\"]?|wait_for_human_review\s*:\s*true)"
)


def check_git_no_human_review_gate(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """GIT_WORKFLOW.md §4.7: review is advisory and continuous; CI/workflow configs must not block merge on human review gates."""
    configs = [
        p for p in snap.files()
        if (".tavallci" in p.parts and p.suffix in {".yaml", ".yml", ".json"})
        or (".github" in p.parts and p.suffix in {".yaml", ".yml"})
    ]
    if not configs:
        return "NOT_APPLICABLE", ["No .tavallci or .github workflow/settings manifests in repository"]
    findings: list[str] = []
    for relative in configs:
        pf = snap.parse(relative)
        if not pf or "lint:allow-human-review-gate" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-human-review-gate" in line:
                continue
            m = HUMAN_REVIEW_GATE.search(line)
            if m:
                findings.append(
                    f"{pf.posix}:{lineno}: blocking human review gate '{m.group(1)}' violates GIT_WORKFLOW.md §4.7; "
                    "exact-head CI PASS governs merge readiness while review remains advisory"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- arch.single-source-of-truth -------------------------------------------------------------

SSOT_STACKED_RECONCILED = re.compile(
    r"(?i)(reconciled\s+(cluster|legacy|old|prior)\s+(baselines?|outputs?|tables?)|legacy\s+vs\.?\s+(new|fixed)\s+in\s+same\s+chart)"
)


def check_arch_single_source_of_truth(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """AGENT_ARCHITECTURE.md §14: calculators, charts and active pages must have one canonical source of truth; replace inferior versions rather than stacking reconciled outputs."""
    targets = [
        p for p in snap.files()
        if p.suffix in {".html", ".js", ".mjs", ".ts", ".tsx", ".py"}
        and any(part in {"calc", "page", "pages", "charts", "web", "src"} for part in p.parts)
        and "test" not in p.name.lower()
        and "evidence" not in p.parts
        and "archive" not in p.parts
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No active calculator, chart or UI source files in repository"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf or "lint:allow-ssot-comparison" in pf.text:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-ssot-comparison" in line:
                continue
            m = SSOT_STACKED_RECONCILED.search(line)
            if m:
                findings.append(
                    f"{pf.posix}:{lineno}: stacked reconciled/duplicate output '{m.group(1)}' violates "
                    "AGENT_ARCHITECTURE.md §14 (Single Source of Truth — Replace, Never Stack); replace the superseded model in-place"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


ORG_INVARIANT_ENGINES = {
    "ops-prod-linux-user-isolation": check_prod_service_linux_isolation,
    "evidence-user-visible-media": check_user_visible_change_media,
    "ci-no-regression": check_ci_no_regression,
    "deploy-version-drift": check_version_drift,
    "agent-no-doc-section-skills": check_no_doc_section_skill_adapters,
    "agent-registry-projections": check_registry_projections_identical,
    "readme-no-private-infra-leak": check_readme_no_private_infra_leak,
    "git-no-human-review-gate": check_git_no_human_review_gate,
    "arch-single-source-of-truth": check_arch_single_source_of_truth,
}
