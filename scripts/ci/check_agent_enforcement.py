#!/usr/bin/env python3
"""Host and package checks for agent.tavall-mcp-every-prompt and rules.lint-backed.

  check_agent_enforcement.py provider-pointers --host      # live provider instruction files on this host
  check_agent_enforcement.py provider-pointers FILE...     # named files
  check_agent_enforcement.py rules-map --target <workflow package checkout> [--list-unchecked]

Exit 0 = PASS or NOT_APPLICABLE, 1 = FINDINGS, 2 = INCOMPLETE.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tavall_lint.ast_helpers import tracked_files  # noqa: E402
from tavall_lint.rules_agent_enforcement import known_rule_ids, lint_backed_report, provider_pointer_problems  # noqa: E402

HOME = Path.home()
CLIENTS = Path("/srv/dev-storage/application-data/tavall-ai/clients")
# Provider instruction files that load on every prompt on the Tavall dev host (2026-12-12 inventory).
HOST_PROVIDER_FILES = (
    ("public AGENTS.md", CLIENTS / "AGENTS.md"),
    ("Claude Code", HOME / ".claude/CLAUDE.md"),
    ("Codex (tj)", HOME / ".codex/AGENTS.md"),
    ("Codex (neo)", HOME / ".codex-neo/AGENTS.md"),
    ("Codex (terga)", HOME / ".codex-terga/AGENTS.md"),
    ("Gemini / agy", HOME / ".gemini/GEMINI.md"),
    ("OpenCode", HOME / ".config/opencode/AGENTS.md"),
    ("Kilo", HOME / ".config/kilo/AGENTS.md"),
    ("CodeBuddy", HOME / ".codebuddy/CODEBUDDY.md"),
    ("Workspace AGENTS.md", Path("/srv/dev-storage/workspaces/AGENTS.md")),
    ("Workspace CLAUDE.md", Path("/srv/dev-storage/workspaces/CLAUDE.md")),
    ("Workspace GEMINI.md", Path("/srv/dev-storage/workspaces/GEMINI.md")),
)


def provider_pointers(args: argparse.Namespace) -> int:
    targets = list(HOST_PROVIDER_FILES) if args.host else [(f, Path(f)) for f in args.files]
    rows, findings = [], []
    for label, path in targets:
        if not path.is_file():
            rows.append({"provider": label, "path": str(path), "status": "MISSING"})
            findings.append(f"{label}: {path} is missing")
            continue
        problems = provider_pointer_problems(f"{label} ({path})", path.read_text(encoding="utf-8"))
        rows.append({"provider": label, "path": str(path), "status": "FINDINGS" if problems else "PASS"})
        findings += problems
    status = "FINDINGS" if findings else "PASS"
    print(json.dumps({"rule": "agent.tavall-mcp-every-prompt", "status": status, "files": rows,
                      "findings": findings}, indent=1))
    return 1 if findings else 0


def rules_map(args: argparse.Namespace) -> int:
    root = args.target.resolve()
    known = known_rule_ids(args.personal_registry) if args.personal_registry else None
    status, findings, unchecked = lint_backed_report(root, tracked_files(root), known)
    out = {"rule": "rules.lint-backed", "target": str(root), "status": status, "findings": findings,
           "uncheckedCount": len(unchecked)}
    if args.list_unchecked:
        out["unchecked"] = unchecked
    print(json.dumps(out, indent=1))
    return 1 if status == "FINDINGS" else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    pointers = commands.add_parser("provider-pointers")
    pointers.add_argument("--host", action="store_true")
    pointers.add_argument("files", nargs="*")
    mapping = commands.add_parser("rules-map")
    mapping.add_argument("--target", type=Path, required=True)
    mapping.add_argument("--list-unchecked", action="store_true")
    mapping.add_argument("--personal-registry", type=Path,
                         help="Also accept rule ids declared in this personal lint registry (workflow-tavall-lint/lint.md)")
    args = parser.parse_args(argv)
    if args.command == "provider-pointers":
        if not args.host and not args.files:
            parser.error("give --host or files")
        return provider_pointers(args)
    return rules_map(args)


if __name__ == "__main__":
    raise SystemExit(main())
