"""NEEL Multi-Level Dynamic Containers and per-layer isolation-tool attachment rules."""
from __future__ import annotations

import json
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot

REGISTRY_SCHEMA = "tavall.security.sandbox-providers/1"
SANDBOX_HINTS = ("cleanroom", "sandbox", "tavall-security", "security")


def _registry(snap: RepoSnapshot) -> tuple[dict | None, list[str]]:
    path = snap.root / "thirdparty" / "sandboxes.json"
    if not path.is_file():
        return None, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, [f"thirdparty/sandboxes.json: invalid JSON: {exc}"]
    if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
        return None, [f"thirdparty/sandboxes.json: schema must be {REGISTRY_SCHEMA}"]
    if not isinstance(data.get("providers"), list) or not data["providers"]:
        return None, ["thirdparty/sandboxes.json: providers must be a non-empty list"]
    return data, []


def check_neel_dynamic_containers_required(snap: RepoSnapshot) -> tuple[str, list[str]]:
    has_registry = (snap.root / "thirdparty" / "sandboxes.json").is_file()
    has_nlew = any(
        "nlew" in p.as_posix().casefold() and p.suffix in {".py", ".java", ".js", ".ts", ".md", ".json"}
        for p in snap.files()
    )
    if not has_registry and not has_nlew:
        return "NOT_APPLICABLE", ["No NEEL implementation or isolation-tool registry in repository"]
    registry, errors = _registry(snap)
    findings = list(errors)
    if registry is None and not errors:
        findings.append("cleanroom/security tooling requires thirdparty/sandboxes.json attached to NEEL Multi-Level Dynamic Containers")
    if registry is not None:
        policy = registry.get("policy") if isinstance(registry.get("policy"), dict) else {}
        architecture = str(policy.get("architecture", ""))
        if "NEEL" not in architecture or "Multi-Level Dynamic Containers" not in architecture:
            findings.append("thirdparty/sandboxes.json: policy.architecture must name the Tavall NEEL Multi-Level Dynamic Containers")
        providers = registry.get("providers", [])
        if not any(isinstance(p, dict) and p.get("attached") is True and p.get("requiresKernel") is False for p in providers):
            findings.append("thirdparty/sandboxes.json: at least one attached non-kernel isolation tool is required")
        if not any(isinstance(p, dict) and p.get("attached") is True and p.get("thirdParty") is True for p in providers):
            findings.append("thirdparty/sandboxes.json: at least one attached third-party isolation tool is required")
    neel = snap.root / "tavall_security" / "neel.py"
    if neel.is_file():
        text = neel.read_text(encoding="utf-8", errors="replace")
        for token in ("NEEL", "DURABLE", "operation_id", "LANE_COORDINATES_ENVIRONMENT"):
            if token not in text:
                findings.append(f"tavall_security/neel.py: missing durable NEEL container contract token {token!r}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


def check_neel_isolation_tool_attachments(snap: RepoSnapshot) -> tuple[str, list[str]]:
    registry, errors = _registry(snap)
    if registry is None:
        return ("NOT_APPLICABLE", ["No thirdparty/sandboxes.json in repository"]) if not errors else ("FINDINGS", errors)
    findings: list[str] = []
    providers = [p for p in registry.get("providers", []) if isinstance(p, dict)]
    attached_third_party = [p for p in providers if p.get("attached") is True and p.get("thirdParty") is True]
    attached_non_kernel = [p for p in providers if p.get("attached") is True and p.get("requiresKernel") is False]
    if len(attached_third_party) < 2:
        findings.append("thirdparty/sandboxes.json: attach at least two third-party or Tavall custom/edited isolation tools")
    if not attached_non_kernel:
        findings.append("thirdparty/sandboxes.json: attach at least one non-kernel isolation tool")
    names = [p.get("name") for p in attached_third_party]
    if len(names) != len(set(names)):
        findings.append("thirdparty/sandboxes.json: duplicate attached isolation tool names")
    kinds = {p.get("kind") for p in attached_third_party}
    if len(kinds) < 2:
        findings.append("thirdparty/sandboxes.json: attach isolation tools of more than one kind")
    for provider in attached_third_party:
        for field in ("name", "kind", "upstream", "isolation", "supports", "priority"):
            if not provider.get(field):
                findings.append(f"thirdparty/sandboxes.json: attached isolation tool missing {field}")
    return ("FINDINGS", findings) if findings else ("PASS", [])


NEEL_ENGINES = {
    "neel-dynamic-containers-required": check_neel_dynamic_containers_required,
    "neel-isolation-tool-attachments": check_neel_isolation_tool_attachments,
}
