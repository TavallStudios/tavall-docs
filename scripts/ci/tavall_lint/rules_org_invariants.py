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


ORG_INVARIANT_ENGINES = {
    "ops-prod-linux-user-isolation": check_prod_service_linux_isolation,
    "evidence-user-visible-media": check_user_visible_change_media,
    "ci-no-regression": check_ci_no_regression,
    "deploy-version-drift": check_version_drift,
}
