"""Agent enforcement engines (owner direction 2026-12-12).

- agent.tavall-mcp-every-prompt: provider instruction files point every prompt at the Tavall MCP
  Dynamic Hook Resolver and name the local fallback (AGENT_ARCHITECTURE.md section 12).
- rules.lint-backed: every owner rule bullet in a Workflow rules package maps to Tavall Lint rule ids
  through the package's lint-map.json (AGENT_ARCHITECTURE.md section 13).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from tavall_lint.ast_helpers import RepoSnapshot
from tavall_lint.rule_model import MAP_SCHEMA, validate_lint_map

RESOLVER = "tavall_workflows_resolve_hooks"
PHRASE_HOOK = re.compile(r"tavall_workflow_hook[^\n]{0,40}resolve", re.I)
PROVIDER_FILES = frozenset({"AGENTS.md", "CLAUDE.md", "GEMINI.md", "CODEBUDDY.md", "INSTRUCTIONS.md", "T3.md", "ANTIGRAVITY.md"})
FALLBACK = re.compile(r"\b(?:local|fallback)\b[^\n]{0,160}\b(?:checkout|fallback|tavall-workflow\.json|resolve_hooks_sim)", re.I)
RULE_PACK = Path(__file__).resolve().parents[3] / "docs/quality/tavall-lint-rules.json"
MAP_FILE = "lint-map.json"
PERSONAL_REGISTRY = Path("/srv/dev-storage/workspaces/workflow-tavall-lint/lint.md")
PERSONAL_RULE_ID = re.compile(r"`([a-z][a-z0-9-]*(?:\.[a-z0-9*-]+)+)`")


# --- agent.tavall-mcp-every-prompt ----------------------------------------------------------

def names_resolver(text: str) -> bool:
    """True when text names the resolver by tool (`tavall_workflows_resolve_hooks`) or phrase hook (`tavall_workflow_hook` action resolve)."""
    return RESOLVER in text or PHRASE_HOOK.search(text) is not None


def provider_pointer_problems(label: str, text: str) -> list[str]:
    """Findings for one provider instruction file; empty when it points at the resolver and fallback."""
    problems = []
    if not names_resolver(text):
        problems.append(f"{label}: provider instruction file does not name the Tavall MCP resolver "
                        f"(`{RESOLVER}` or `tavall_workflow_hook (action resolve)`)")
    if not FALLBACK.search(text):
        problems.append(f"{label}: provider instruction file does not name the local Workflow checkout fallback")
    policy = text.casefold()
    if names_resolver(policy) and (not all(term in policy for term in (
            'tavall_get_account_context', 'tools', 'skills', 'machines', 'inference', 'memory',
            'output points', 'follow-ups', 'continuations', 'non-initial', 'tavall-workflow.json'))
            or not re.search(r'every (single )?prompt/call.{0,100}must call tavall mcp', policy)
            or not re.search(r'only (when|if) (unreachable or unauthenticated).{0,200}log.{0,50}fallback', policy)
            or re.search(r'(?:skip|optional|except) (?:the )?(?:mcp|follow-ups|continuations)', policy)):
        problems.append(f"{label}: require every call, full MCP discovery and explicit outage-only fallback logging")
    return problems


def check_agent_tavall_mcp_every_prompt(snap: RepoSnapshot) -> tuple[str, list[str]]:
    """Provider adapter files (adapters/**/AGENTS.md, CLAUDE.md, GEMINI.md, CODEBUDDY.md) are thin MCP pointers."""
    candidates = [p for p in snap.files() if p.name in PROVIDER_FILES
                  or (p.name == "settings.json" and "adapters" in p.parts)
                  or (p.name == "hooks.json" and "tavall-ai" in p.parts)]
    if not candidates:
        return "NOT_APPLICABLE", ["No provider entry files"]
    findings: list[str] = []
    for relative in candidates:
        pf = snap.parse(relative)
        if pf:
            findings += provider_pointer_problems(pf.posix, pf.text)
    return ("FINDINGS", findings) if findings else ("PASS", [])


# --- rules.lint-backed -----------------------------------------------------------------------

def rule_key(relative: str, bullet: str) -> str:
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", bullet)
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return relative + "#" + "-".join(words[:8])


def rule_bullets(root: Path, files: list[Path]) -> list[tuple[str, int, str]]:
    """Top-level `- ` bullets of rules.md and rules/*.md, outside code fences."""
    out = []
    for relative in files:
        posix = relative.as_posix()
        if not (posix == "rules.md" or (len(relative.parts) == 2 and relative.parts[0] == "rules" and relative.suffix == ".md")):
            continue
        fenced = False
        for lineno, line in enumerate((root / relative).read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith("```"):
                fenced = not fenced
            elif not fenced and line.startswith("- "):
                out.append((posix, lineno, line[2:].strip()))
    return out


def personal_rule_ids(path: Path | None = None) -> set[str]:
    """Rule ids declared in the personal lint registry table (`workflow-tavall-lint/lint.md`)."""
    registry = path or PERSONAL_REGISTRY
    if not registry.is_file():
        return set()
    ids: set[str] = set()
    for line in registry.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = line.split("|")
        if len(cells) < 2:
            continue
        match = PERSONAL_RULE_ID.fullmatch(cells[1].strip())
        if match:
            ids.add(match.group(1))
    return ids


def known_rule_ids(personal_registry: Path | None = None) -> set[str]:
    known = {rule["id"] for rule in json.loads(RULE_PACK.read_text(encoding="utf-8"))["rules"]}
    if personal_registry is not None:
        known |= personal_rule_ids(personal_registry)
    return known


def lint_ref_problem(ref: str, known: set[str]) -> str | None:
    if ref.endswith(".*"):
        return None if any(i.startswith(ref[:-1]) for i in known) else f"unknown lint family `{ref}`"
    return None if ref in known else f"unknown lint rule id `{ref}`"


def evaluate_lint_map(bullets: list[tuple[str, int, str]], mapping: dict, known: set[str]) -> tuple[list[str], list[str]]:
    """Return (findings, unchecked) for the rule bullets against a lint-map."""
    entries = mapping.get("rules", {}) if isinstance(mapping, dict) and mapping.get("schema") == MAP_SCHEMA else None
    if entries is None:
        return [f"{MAP_FILE}: schema must be {MAP_SCHEMA!r} with a `rules` object"], []
    try:
        validate_lint_map(mapping)
    except ValueError as error:
        return [f"{MAP_FILE}: {error}"], []
    findings, unchecked, seen = [], [], set()
    for path, lineno, text in bullets:
        key = rule_key(path, text)
        seen.add(key)
        entry = entries.get(key)
        if entry is None:
            findings.append(f"{path}:{lineno}: owner rule has no lint mapping (add `{key}` to {MAP_FILE})")
            continue
        lint = entry.get("lint") or []
        if lint:
            findings += [f"{path}:{lineno}: {p}" for p in (lint_ref_problem(r, known) for r in lint) if p]
        elif str(entry.get("unchecked", "")).strip():
            unchecked.append(f"{path}:{lineno}: {key} — {entry['unchecked']}")
        else:
            findings.append(f"{path}:{lineno}: `{key}` maps to neither lint ids nor an `unchecked` reason")
    findings += [f"{MAP_FILE}: stale mapping `{k}` matches no owner rule" for k in sorted(set(entries) - seen)]
    return findings, unchecked


def lint_backed_report(root: Path, files: list[Path], known: set[str] | None = None) -> tuple[str, list[str], list[str]]:
    names = {p.as_posix() for p in files}
    if not {"tavall-workflow.json", "rules.md"} <= names:
        return "NOT_APPLICABLE", ["No Workflow rules package (tavall-workflow.json + rules.md)"], []
    bullets = rule_bullets(root, files)
    if MAP_FILE not in names:
        return "FINDINGS", [f"{MAP_FILE}: missing; map each of {len(bullets)} owner rules to Tavall Lint rule ids"], []
    try:
        mapping = json.loads((root / MAP_FILE).read_text(encoding="utf-8"))
    except ValueError as error:
        return "FINDINGS", [f"{MAP_FILE}: invalid JSON ({error})"], []
    findings, unchecked = evaluate_lint_map(bullets, mapping, known if known is not None else known_rule_ids())
    return ("FINDINGS" if findings else "PASS"), findings, unchecked


def check_rules_lint_backed(snap: RepoSnapshot) -> tuple[str, list[str]]:
    status, findings, _ = lint_backed_report(snap.root, snap.files())
    return status, findings


AGENT_ENFORCEMENT_ENGINES = {
    "agent-tavall-mcp-every-prompt": check_agent_tavall_mcp_every_prompt,
    "rules-lint-backed": check_rules_lint_backed,
}
