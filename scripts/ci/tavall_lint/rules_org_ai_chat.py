"""Org, Owner Chat/Graphiti Directives, Workflow/Skill, Inference, QA, and Product rules."""
from __future__ import annotations

import json
import re
import subprocess
import sys

from tavall_lint.ast_helpers import RepoSnapshot

OLD_SEEDED_ACCOUNT_RE = re.compile(r"\b8190e181-[0-9a-f-]*\b", re.IGNORECASE)
PAID_MODAL_RUNPOD_RE = re.compile(r"\b(?:modal\s+run|modal\.App\s*\(|runpod\.com|RUNPOD_API_KEY)\b")
HAND_COPIED_JAR_RE = re.compile(r"\b(?:scp|rsync)\b[^\n]*\.jar\b")
POLLING_LOOP_RE = re.compile(r"\b(?:while\s+true\s*;\s*do\s+sleep|gh\s+pr\s+checks[^\n]*--watch)\b")
WORKER_SESSION_RE = re.compile(r"^[a-z0-9][a-z0-9.]*(?:-[a-z0-9][a-z0-9.]*)+-[1-9][0-9]*$")
DARK_PATTERN_RE = re.compile(
    r"\b(?:fake\s+waitlist|artificial\s+scarcity|only\s+\d+\s+spots\s+left\s+today|countdown\s+fake)\b",
    re.IGNORECASE,
)


def check_delegated_ai_qa(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = snap.files()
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
        proc = subprocess.run([sys.executable, "-m", "unittest", str(snap.root / test_file)], cwd=snap.root, capture_output=True, text=True)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()[-1:]
            findings.append(f"{test_file.as_posix()}: delegated Tavall AI governance test failed ({detail[0] if detail else proc.returncode})")
    for shim in qa_shims:
        pf = snap.parse(shim)
        if not pf:
            findings.append(f"{shim.as_posix()}: unreadable qa_task_board.py shim")
            continue
        if "tavall-qa" not in pf.text:
            findings.append(f"{shim.as_posix()}: legacy qa_task_board.py must delegate to typed tavall-qa CLI")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_old_seeded_account(snap: RepoSnapshot) -> tuple[str, list[str]]:
    findings: list[str] = []
    for relative in snap.files():
        if "tavall_lint" in relative.parts or relative.name.startswith("test_"):
            continue
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            low = line.casefold()
            if "old seeded" in low or "never link" in low or "prohibited" in low:
                continue
            if OLD_SEEDED_ACCOUNT_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: retired seeded Account ID 8190e181-* must never be linked (owner Account is 881a7e95-...)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_modal_or_runpod_paid_tests(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if ("test" in p.as_posix().casefold() or p.parts[:1] == (".tavallci",) or p.parts[:2] == ("scripts", "ci"))
        and "tavall_lint" not in p.parts
        and p.name != "test_lint_shadow.py"
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No test or CI script files in repository"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-modal-fixture" in line:
                continue
            if PAID_MODAL_RUNPOD_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: paid Modal/RunPod test execution violates $0 cash owner policy")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_ovh_provider(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.parts[:1] != ("docs",) and "src/test/" not in p.as_posix()
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
        and p.suffix.casefold() in {".java", ".py", ".sh", ".tf", ".yaml", ".yml", ".json", ".toml", ".properties"}
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No non-doc source/infra files to scan for retired OVH"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            low = line.casefold()
            if "retired" in low or "legacy" in low or "historical" in low:
                continue
            if re.search(r"\b(?:api\.ovh\.com|ovhcloud\.com|OVH_APPLICATION_KEY)\b", line, re.IGNORECASE):
                findings.append(f"{pf.posix}:{lineno}: retired OVH provider endpoint/credential reference")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_architecture_atlas_canon(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() == ".md" and "archive" not in {part.casefold() for part in p.parts}
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No Markdown files in repository"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            low = line.casefold()
            if "architecture atlas" not in low:
                continue
            if any(w in low for w in ("not canon", "noncanonical", "historical", "do not follow", "retired", "superseded", "never cite", "prohibited")):
                continue
            findings.append(f"{pf.posix}:{lineno}: Architecture Atlas is NOT canon (owner 2026-12-04); use Notion typed documents")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_hand_copied_jars(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [p for p in snap.files() if p.suffix in {".sh", ".py"} and "tavall_lint" not in p.parts and not p.name.startswith("test_")]
    if not scripts:
        return "NOT_APPLICABLE", ["No deploy/automation scripts in repository"]
    findings: list[str] = []
    for relative in scripts:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if HAND_COPIED_JAR_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: hand-copied jar deploy via scp/rsync is prohibited; deploy via Tavall CI/CD")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_approval_required_background_deepai(snap: RepoSnapshot) -> tuple[str, list[str]]:
    targets = [
        p for p in snap.files()
        if p.suffix.casefold() in {".py", ".json", ".yaml", ".yml", ".js", ".ts"}
        and p.parts[:1] != ("docs",)
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not targets:
        return "NOT_APPLICABLE", ["No workflow/agent config scripts in repository"]
    findings: list[str] = []
    for relative in targets:
        pf = snap.parse(relative)
        if not pf or "deepai" not in pf.text.casefold():
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "approval-required" in line and "reject" not in line.casefold() and "never" not in line.casefold():
                findings.append(f"{pf.posix}:{lineno}: background DeepAI worker must not use runtimeMode 'approval-required' (#204)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_polling_loops(snap: RepoSnapshot) -> tuple[str, list[str]]:
    scripts = [
        p for p in snap.files()
        if p.suffix in {".sh", ".py"} and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not scripts:
        return "NOT_APPLICABLE", ["No automation/CI scripts in repository"]
    findings: list[str] = []
    for relative in scripts:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if POLLING_LOOP_RE.search(line.split("#", 1)[0]):
                findings.append(f"{pf.posix}:{lineno}: polling loop or 'gh pr checks --watch' is prohibited; use event-driven or Durable Jobs cadence")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_prod_on_dev_storage(snap: RepoSnapshot) -> tuple[str, list[str]]:
    manifests = [
        p for p in snap.files()
        if p.suffix.casefold() in {".json", ".yaml", ".yml"}
        and (".tavallcd" in p.parts or "deploy" in p.as_posix().casefold())
        and p.parts[:1] != ("docs",)
    ]
    if not manifests:
        return "NOT_APPLICABLE", ["No deployment target manifests in repository"]
    findings: list[str] = []
    for relative in manifests:
        pf = snap.parse(relative)
        if not pf:
            continue
        low = pf.text.casefold()
        if ("production" in low or '"env": "prod"' in low) and "dev-storage" in low:
            findings.append(f"{pf.posix}: PRODUCTION deployment must never target dev-storage host (owner 2026-11-26)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_test_bloat_guard(snap: RepoSnapshot) -> tuple[str, list[str]]:
    test_files = snap.java_files(main_only=False, test_only=True)
    if not test_files:
        return "NOT_APPLICABLE", ["No Java test files in repository"]
    findings: list[str] = []
    for relative in test_files:
        pf = snap.parse(relative)
        if not pf:
            continue
        test_count = len(re.findall(r"@Test\b", pf.text))
        if test_count > 25:
            findings.append(f"{pf.posix}: contains {test_count} @Test methods (>25 bloat threshold; prune trivial/redundant tests per 2026-12-04 policy)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_worker_session_naming(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and ("worker" in p.name.casefold() or "session" in p.name.casefold())
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No worker session JSON files in repository"]
    findings: list[str] = []
    for relative in files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and isinstance(data.get("sessionName"), str):
            sname = data["sessionName"]
            if not WORKER_SESSION_RE.fullmatch(sname):
                findings.append(f"{relative.as_posix()}: sessionName {sname!r} must match <task>-<model>-<instance>")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_workflow_and_skill_manifest(snap: RepoSnapshot) -> tuple[str, list[str]]:
    skills = [p for p in snap.files() if p.name == "SKILL.md"]
    workflows = [p for p in snap.files() if p.name == "workflow.json"]
    if not skills and not workflows:
        return "NOT_APPLICABLE", ["No SKILL.md or workflow.json manifests in repository"]
    findings: list[str] = []
    for s in skills:
        pf = snap.parse(s)
        if not pf:
            continue
        if not pf.text.startswith("---"):
            findings.append(f"{pf.posix}: SKILL.md missing YAML frontmatter (name, description)")
        else:
            fm = pf.text.split("---", 2)[1]
            if "name:" not in fm or "description:" not in fm:
                findings.append(f"{pf.posix}: SKILL.md frontmatter must declare both name and description")
    for w in workflows:
        try:
            data = json.loads((snap.root / w).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{w.as_posix()}: invalid workflow.json ({exc})")
            continue
        if not isinstance(data, dict):
            findings.append(f"{w.as_posix()}: workflow.json must be a JSON object")
            continue
        for req in ("id", "version"):
            if not data.get(req):
                findings.append(f"{w.as_posix()}: workflow.json missing required field {req!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_no_duplicate_mcp_endpoints(snap: RepoSnapshot) -> tuple[str, list[str]]:
    mcp_files = [
        p for p in snap.files()
        if p.suffix == ".json" and "mcp" in p.name.casefold() and p.parts[:1] != ("docs",)
    ]
    if not mcp_files:
        return "NOT_APPLICABLE", ["No client MCP JSON configuration files in repository"]
    findings: list[str] = []
    for relative in mcp_files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        servers = data.get("mcpServers") if isinstance(data, dict) else None
        if not isinstance(servers, dict):
            continue
        seen_urls: dict[str, str] = {}
        for name, cfg in servers.items():
            if not isinstance(cfg, dict):
                continue
            url = cfg.get("url") or cfg.get("endpoint")
            if isinstance(url, str):
                norm = url.rstrip("/")
                if norm in seen_urls:
                    findings.append(f"{relative.as_posix()}: duplicate MCP endpoint {norm!r} declared by {name!r} and {seen_urls[norm]!r}")
                else:
                    seen_urls[norm] = name
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_inference_margin_and_benchmarks(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and any(k in p.name.casefold() for k in ("inference", "benchmark", "operator-registry", "gpu-operator"))
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No inference benchmark/operator JSON manifests in repository"]
    findings: list[str] = []
    for relative in files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        if isinstance(data, dict):
            margin = data.get("marginFloor")
            if isinstance(margin, (int, float)) and margin < 0:
                findings.append(f"{relative.as_posix()}: negative marginFloor {margin} violates PAYG margin protection")
            if data.get("illustrative") is True and data.get("publishLive") is True:
                findings.append(f"{relative.as_posix()}: illustrative numbers cannot be published live")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_qa_task_and_checkpoint_contract(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and ("checkpoint" in p.name.casefold() or "qa-task" in p.name.casefold())
        and p.parts[:1] != ("docs",)
    ]
    if not files:
        return "NOT_APPLICABLE", ["No QA task or worker checkpoint JSON files in repository"]
    findings: list[str] = []
    for relative in files:
        try:
            data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            findings.append(f"{relative.as_posix()}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            continue
        if "checkpoint" in relative.name.casefold():
            for field in ("actor", "repo", "sha"):
                if not data.get(field):
                    findings.append(f"{relative.as_posix()}: worker checkpoint missing required field {field!r}")
        if data.get("setBy") == "agent" and data.get("status") == "DONE":
            findings.append(f"{relative.as_posix()}: agents must set QA status REVIEW, never DONE (owner sets DONE)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_product_no_dark_patterns(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = [
        p for p in snap.files()
        if p.suffix.casefold() in {".html", ".ftl", ".peb", ".js", ".ts", ".jsx", ".tsx"}
        and "node_modules" not in p.parts and "src/test/" not in p.as_posix()
    ]
    if not files:
        return "NOT_APPLICABLE", ["No product UI files in repository"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if DARK_PATTERN_RE.search(line):
                findings.append(f"{pf.posix}:{lineno}: prohibited fake scarcity / dark pattern copy")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def _iter_json_dicts(data):
    if isinstance(data, dict):
        yield data
        for value in data.values():
            yield from _iter_json_dicts(value)
    elif isinstance(data, list):
        for value in data:
            yield from _iter_json_dicts(value)


def _json_candidates(snap: RepoSnapshot, name_keys: tuple[str, ...], text_keys: tuple[str, ...] = ()) -> list:
    files = [
        p for p in snap.files()
        if p.suffix == ".json" and p.parts[:1] != ("docs",)
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    out = []
    for relative in files:
        low_name = relative.name.casefold()
        if any(k in low_name for k in name_keys):
            out.append(relative)
            continue
        if text_keys:
            try:
                text = (snap.root / relative).read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                continue
            if any(k in text for k in text_keys):
                out.append(relative)
    return out


def _load_json_dicts(snap: RepoSnapshot, relative) -> tuple[list[dict], str | None]:
    try:
        data = json.loads((snap.root / relative).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [], f"{relative.as_posix()}: invalid JSON ({exc})"
    return list(_iter_json_dicts(data)), None


PACING_CEILINGS = {
    "hourlyBurnCeilingPct": 25.0, "hourly_burn_ceiling_pct": 25.0,
    "earlyWindowCeilingPct": 60.0, "early_window_ceiling_pct": 60.0,
    "firstThreeHoursCeilingPct": 60.0, "first_three_hours_ceiling_pct": 60.0,
    "fiveHourPausePct": 75.0, "five_hour_pause_pct": 75.0,
    "weeklyOffloadPct": 80.0, "weekly_offload_pct": 80.0,
    "weeklyPausePct": 90.0, "weekly_pause_pct": 90.0,
    "softThrottlePct": 65.0, "soft_throttle_pct": 65.0,
    "compactPct": 45.0, "compact_pct": 45.0,
}


def check_ai_claude_budget_pacing_thresholds(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = _json_candidates(snap, ("pacing", "budget", "claude"), tuple(PACING_CEILINGS))
    if not files:
        return "NOT_APPLICABLE", ["No Claude budget pacing JSON configs in repository"]
    findings: list[str] = []
    for relative in files:
        dicts, error = _load_json_dicts(snap, relative)
        if error:
            findings.append(error)
            continue
        for record in dicts:
            for key, ceiling in PACING_CEILINGS.items():
                value = record.get(key)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and value > ceiling:
                    findings.append(
                        f"{relative.as_posix()}: {key}={value} exceeds canonical #198 pacing ceiling {ceiling}"
                    )
    return ("FINDINGS", findings) if findings else ("PASS", [])


DISCOVERY_CTX_KEYS = ("maxContextTokens", "max_context_tokens")
DISCOVERY_COMPACT_KEYS = ("autoCompactAtTokens", "auto_compact_at_tokens")


def check_ai_discovery_worker_context_caps(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = _json_candidates(snap, ("worker", "spawn", "delegate", "discovery", "cap"), DISCOVERY_CTX_KEYS + DISCOVERY_COMPACT_KEYS)
    if not files:
        return "NOT_APPLICABLE", ["No worker spawn/delegation JSON configs in repository"]
    findings: list[str] = []
    for relative in files:
        dicts, error = _load_json_dicts(snap, relative)
        if error:
            findings.append(error)
            continue
        for record in dicts:
            ctx = next((record[k] for k in DISCOVERY_CTX_KEYS if isinstance(record.get(k), int) and not isinstance(record.get(k), bool)), None)
            compact = next((record[k] for k in DISCOVERY_COMPACT_KEYS if isinstance(record.get(k), int) and not isinstance(record.get(k), bool)), None)
            if ctx is None and compact is None:
                continue
            provider = str(record.get("providerInstanceId") or record.get("provider") or "")
            model = str(record.get("model") or "")
            deepai_haiku = "deepai" in provider.casefold() and "haiku" in model.casefold()
            ctx_cap, compact_cap = (1_000_000, 850_000) if deepai_haiku else (100_000, 85_000)
            label = f"{provider}/{model}".strip("/") or "worker"
            if ctx is not None and ctx > ctx_cap:
                findings.append(f"{relative.as_posix()}: {label} maxContextTokens={ctx} exceeds #200 cap {ctx_cap}")
            if ctx is not None and compact is None:
                findings.append(f"{relative.as_posix()}: {label} declares maxContextTokens without proactive autoCompactAtTokens")
            if compact is not None and compact > compact_cap:
                findings.append(f"{relative.as_posix()}: {label} autoCompactAtTokens={compact} exceeds #200 cap {compact_cap}")
            if compact is not None and ctx is not None and compact > ctx:
                findings.append(f"{relative.as_posix()}: {label} autoCompactAtTokens={compact} exceeds maxContextTokens={ctx}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


DEEPAI_PROVIDERS = {"deepai", "deepai-code"}
DEEPWAI_ALLOWED_RUNTIME_MODES = {"full-access", "auto", "auto-accept-edits"}


def check_org_deepai_worker_runtime_mode(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = _json_candidates(snap, ("worker", "spawn", "delegate", "deepai"), ('"deepai', "'deepai"))
    if not files:
        return "NOT_APPLICABLE", ["No DeepAI worker spawn/delegation JSON configs in repository"]
    findings: list[str] = []
    for relative in files:
        dicts, error = _load_json_dicts(snap, relative)
        if error:
            findings.append(error)
            continue
        for record in dicts:
            provider = str(record.get("providerInstanceId") or record.get("provider") or "").casefold()
            if provider not in DEEPAI_PROVIDERS:
                continue
            runtime_mode = record.get("runtimeMode", record.get("runtime_mode"))
            interactive = record.get("interactive", record.get("isInteractive"))
            if runtime_mode == "approval-required":
                findings.append(f"{relative.as_posix()}: background DeepAI worker runtimeMode 'approval-required' is rejected (#204)")
            elif interactive is not True and runtime_mode not in DEEPWAI_ALLOWED_RUNTIME_MODES:
                findings.append(
                    f"{relative.as_posix()}: non-interactive DeepAI worker must declare runtimeMode 'full-access' or 'auto' scoped to an isolated worktree (#204)"
                )
    return ("FINDINGS", findings) if findings else ("PASS", [])


CHECKIN_CADENCE_KEYS = ("checkin_interval_minutes", "checkinIntervalMinutes", "checkin_interval", "checkinIntervalMinutes", "cadenceMinutes")
CHECKIN_UNATTENDED_KEYS = ("max_unattended_minutes", "maxUnattendedMinutes", "unattendedSilenceMinutes", "max_unattended_silence_minutes")
CHECKIN_STALE_KEYS = ("stale_alert_minutes", "staleAlertMinutes", "stale_alert_after_minutes")


def _first_number(record: dict, keys: tuple[str, ...]):
    for key in keys:
        value = record.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
    return None


def check_ai_worker_checkin_cadence_bounds(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = _json_candidates(snap, ("worker", "monitor", "checkin", "check-in", "heartbeat", "cadence"), CHECKIN_CADENCE_KEYS + CHECKIN_UNATTENDED_KEYS + CHECKIN_STALE_KEYS)
    if not files:
        return "NOT_APPLICABLE", ["No worker monitor/check-in JSON configs in repository"]
    findings: list[str] = []
    for relative in files:
        dicts, error = _load_json_dicts(snap, relative)
        if error:
            findings.append(error)
            continue
        for record in dicts:
            cadence = _first_number(record, CHECKIN_CADENCE_KEYS)
            unattended = _first_number(record, CHECKIN_UNATTENDED_KEYS)
            stale = _first_number(record, CHECKIN_STALE_KEYS)
            interval_hours = _first_number(record, ("intervalHours", "interval_hours"))
            max_runs = _first_number(record, ("maxRunsPerDay", "max_runs_per_day"))
            if cadence is not None and not 15 <= cadence <= 30:
                findings.append(f"{relative.as_posix()}: check-in cadence {cadence} minutes outside the canonical 15-30 minute band (#199)")
            if unattended is not None and unattended > 60:
                findings.append(f"{relative.as_posix()}: unattended bound {unattended} minutes exceeds the hard 60-minute bound (#199)")
            if cadence is not None and unattended is not None and unattended < cadence:
                findings.append(f"{relative.as_posix()}: unattended bound {unattended} minutes is below the check-in cadence {cadence}")
            if stale is not None and stale > 90:
                findings.append(f"{relative.as_posix()}: stale alert {stale} minutes exceeds the hard 90-minute bound (#199)")
            if unattended is not None and stale is not None and stale <= unattended:
                findings.append(f"{relative.as_posix()}: stale alert {stale} minutes must be strictly above the unattended bound {unattended}")
            low_name = relative.name.casefold()
            if any(k in low_name for k in ("checkin", "check-in", "schedule", "job")):
                if interval_hours is not None and interval_hours < 6:
                    findings.append(f"{relative.as_posix()}: scheduled check-in intervalHours={interval_hours} violates the bounded 6-hour Durable Jobs cadence (#203)")
                if max_runs is not None and max_runs > 4:
                    findings.append(f"{relative.as_posix()}: maxRunsPerDay={max_runs} exceeds the Durable Jobs daily cap of 4 (#203)")
    return ("FINDINGS", findings) if findings else ("PASS", [])


WORKER_ATTRIBUTION_REQUIRED = ("agentRole", "provider", "model", "actingAccountId", "delegatedByAccountId")


def check_ai_worker_attribution_fields(snap: RepoSnapshot) -> tuple[str, list[str]]:
    files = _json_candidates(snap, ("worker", "session", "spawn", "delegate"), ("delegatedByAccountId", "tavall-attribution"))
    if not files:
        return "NOT_APPLICABLE", ["No worker session/spawn JSON manifests in repository"]
    findings: list[str] = []
    for relative in files:
        dicts, error = _load_json_dicts(snap, relative)
        if error:
            findings.append(error)
            continue
        for record in dicts:
            session_name = record.get("sessionName")
            is_worker_record = (
                isinstance(session_name, str)
                or "delegatedByAccountId" in record
                or ("agentRole" in record and any(k in relative.name.casefold() for k in ("worker", "spawn", "delegate")))
            )
            if not is_worker_record:
                continue
            if isinstance(session_name, str) and not WORKER_SESSION_RE.fullmatch(session_name):
                findings.append(f"{relative.as_posix()}: sessionName {session_name!r} must match <task>-<model>-<instance>")
            for field in WORKER_ATTRIBUTION_REQUIRED:
                value = record.get(field)
                if not isinstance(value, str) or not value.strip() or value.strip().casefold() == "anonymous":
                    findings.append(f"{relative.as_posix()}: worker attribution field {field!r} must be non-empty and non-anonymous")
    return ("FINDINGS", findings) if findings else ("PASS", [])


CI_CHECKIN_SECONDS = 300
CI_WAIT_CONTEXT = re.compile(r"(?i)\b(?:ci|tci|gradle|gradlew|test|tests|module[-_]test|build|check|lint|pipeline|deploy)\b")
CI_WAIT_BOUNDS = (
    (re.compile(r"\btimeout\s+(?:-[a-zA-Z]+\s+\S+\s+)*(\d+)(?:s)?\b"), 1),
    (re.compile(r"(?i)\btimeout[_-]?ms\b\s*[:=]\s*(\d+)"), 1000),
    (re.compile(r"(?i)\btimeoutMs\b\s*[:=]\s*(\d+)"), 1000),
    (re.compile(r"(?i)--timeout[= ](\d+)\b"), 1),
    (re.compile(r"\bsleep\s+(\d+)\b"), 1),
)


def check_ci_checkin_within_five_minutes(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Owner 2026-12-10: never let a CI/test/build job run more than 4-5 minutes unchecked.

    A tracked script or agent instruction that waits on CI, tests or builds for longer than
    five minutes in one step must instead check in (progress read, status, partial result)
    at least every five minutes.
    """
    files = [
        p for p in snap.files()
        if p.suffix in {".sh", ".py", ".md", ".yaml", ".yml"}
        and "tavall_lint" not in p.parts and not p.name.startswith("test_")
    ]
    if not files:
        return "NOT_APPLICABLE", ["No scripts or agent instructions in repository"]
    findings: list[str] = []
    for relative in files:
        pf = snap.parse(relative)
        if not pf:
            continue
        for lineno, line in enumerate(pf.text.splitlines(), 1):
            if "lint:allow-long-ci-wait" in line or not CI_WAIT_CONTEXT.search(line):
                continue
            for pattern, divisor in CI_WAIT_BOUNDS:
                match = pattern.search(line)
                if match and int(match.group(1)) / divisor > CI_CHECKIN_SECONDS:
                    findings.append(
                        f"{pf.posix}:{lineno}: CI/test wait of {int(int(match.group(1)) / divisor)}s exceeds the "
                        f"{CI_CHECKIN_SECONDS}s check-in bound; check progress at least every 5 minutes"
                    )
                    break
    return ("FINDINGS", findings) if findings else ("PASS", [])


ORG_AI_CHAT_ENGINES = {
    "org-ci-checkin-5min": check_ci_checkin_within_five_minutes,
    "delegated-ai-qa": check_delegated_ai_qa,
    "org-no-old-account": check_no_old_seeded_account,
    "org-no-modal-runpod-tests": check_no_modal_or_runpod_paid_tests,
    "org-no-ovh-provider": check_no_ovh_provider,
    "org-no-atlas-canon": check_no_architecture_atlas_canon,
    "org-no-hand-copied-jars": check_no_hand_copied_jars,
    "org-no-approval-deepai": check_no_approval_required_background_deepai,
    "org-no-polling-loops": check_no_polling_loops,
    "org-no-prod-on-dev-storage": check_no_prod_on_dev_storage,
    "org-worker-session-naming": check_worker_session_naming,
    "workflow-skill-manifest": check_workflow_and_skill_manifest,
    "workflow-no-dup-mcp": check_no_duplicate_mcp_endpoints,
    "inference-margin-benchmarks": check_inference_margin_and_benchmarks,
    "qa-task-checkpoint": check_qa_task_and_checkpoint_contract,
    "product-no-dark-patterns": check_product_no_dark_patterns,
    "ai-budget-pacing-thresholds": check_ai_claude_budget_pacing_thresholds,
    "ai-discovery-worker-caps": check_ai_discovery_worker_context_caps,
    "org-deepai-runtime-mode": check_org_deepai_worker_runtime_mode,
    "ai-worker-checkin-cadence": check_ai_worker_checkin_cadence_bounds,
    "ai-worker-attribution-fields": check_ai_worker_attribution_fields,
}
