"""Real-repository checks for agent.tavall-mcp-every-prompt and rules.lint-backed."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tavall_lint.ast_helpers import RepoSnapshot  # noqa: E402
from tavall_lint.rules_agent_enforcement import (  # noqa: E402
    check_agent_tavall_mcp_every_prompt,
    check_rules_lint_backed,
    known_rule_ids,
    lint_backed_report,
    rule_key,
)

POINTER = 'Every single prompt/call, including follow-ups, continuations and non-initial turns, must call Tavall MCP before acting. Call tavall_get_account_context and tavall_workflows_resolve_hooks with the current message (https://mcp.tavall.org/mcp/tavall). Discover tools, skills, machines, inference, memory and workflow output points through MCP. Follow every matched Workflow in order, fetch incomplete entries and apply its lint rules. Only when unreachable or unauthenticated, read each enabled Workflow local checkout (tavall-workflow.json hooks and output_points) and explicitly log that the fallback ran.'

POINTER_PHRASE_HOOK = 'Every single prompt/call, including follow-ups, continuations and non-initial turns, must call Tavall MCP before acting. Call tavall_get_account_context and tavall_workflow_hook (action resolve) with only the Workflow phrases your prompt hook matched on this machine, or "-" when it matched none (https://mcp.tavall.org/mcp/tavall). By default send only those phrases. Discover tools, skills, machines, inference, memory and workflow output points through MCP. Follow every matched Workflow in order, fetch incomplete entries and apply its lint rules. Only when unreachable or unauthenticated, read each enabled Workflow local checkout (tavall-workflow.json hooks and output_points) and explicitly log that the fallback ran.'


def git_repo(files: dict[str, str]) -> Path:
    root = Path(tempfile.mkdtemp(prefix="lint-agent-"))
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    return root


class ProviderPointerTest(unittest.TestCase):
    def test_adapter_files_must_name_resolver_and_fallback(self):
        root = git_repo({"adapters/claude/CLAUDE.md": "# Tavall provider entry\nRead INSTRUCTIONS.md.\n",
                         "adapters/codex/AGENTS.md": "# Tavall provider entry\n" + POINTER})
        status, findings = check_agent_tavall_mcp_every_prompt(RepoSnapshot(root))
        self.assertEqual(status, "FINDINGS")
        self.assertEqual(len(findings), 2)
        self.assertTrue(all("adapters/claude/CLAUDE.md" in f for f in findings))

    def test_phrase_hook_pointer_passes_and_requires_policy_terms(self):
        root = git_repo({"adapters/codex/AGENTS.md": "# Tavall provider entry\n" + POINTER_PHRASE_HOOK})
        self.assertEqual(("PASS", []), check_agent_tavall_mcp_every_prompt(RepoSnapshot(root)))
        thin = POINTER_PHRASE_HOOK.replace("Discover tools, skills, machines, inference, memory and workflow output points through MCP. ", "")
        root2 = git_repo({"adapters/codex/AGENTS.md": "# Tavall provider entry\n" + thin})
        status, findings = check_agent_tavall_mcp_every_prompt(RepoSnapshot(root2))
        self.assertEqual(status, "FINDINGS")
        self.assertTrue(any("full MCP discovery" in f for f in findings), findings)
        self.assertFalse(any("does not name" in f for f in findings), findings)

    def test_repository_without_adapters_is_not_applicable(self):
        root = git_repo({"README.md": "# x\n"})
        self.assertEqual(check_agent_tavall_mcp_every_prompt(RepoSnapshot(root))[0], "NOT_APPLICABLE")


class RulesLintBackedTest(unittest.TestCase):
    RULES = "# Rules\n\n- **Always** run CI before merge.\n- Visual proof with every change.\n\n```\n- not a rule\n```\n"

    def package(self, mapping: dict | None) -> Path:
        files = {"tavall-workflow.json": "{}", "rules.md": self.RULES, "rules/topic.md": "- Ask A–D.\n"}
        if mapping is not None:
            files["lint-map.json"] = json.dumps({"schema": "tavall.rules.lint-map/1", "rules": mapping})
        return git_repo(files)

    def test_missing_map_is_a_finding(self):
        status, findings = check_rules_lint_backed(RepoSnapshot(self.package(None)))
        self.assertEqual(status, "FINDINGS")
        self.assertIn("map each of 3 owner rules", findings[0])

    def test_every_bullet_mapped_to_known_ids_or_unchecked_passes(self):
        mapping = {
            rule_key("rules.md", "**Always** run CI before merge."): {"lint": ["ci.no-regression-invariants"]},
            rule_key("rules.md", "Visual proof with every change."): {"lint": ["pr.visual-evidence-required", "dup.*"]},
            rule_key("rules/topic.md", "Ask A–D."): {"unchecked": "owner-interaction rule; no mechanical check yet"},
        }
        self.assertEqual(check_rules_lint_backed(RepoSnapshot(self.package(mapping))), ("PASS", []))

    def test_unknown_ids_unmapped_and_stale_entries_are_findings(self):
        mapping = {
            rule_key("rules.md", "**Always** run CI before merge."): {"lint": ["nope.not-a-rule"]},
            rule_key("rules/topic.md", "Ask A–D."): {},
            "rules.md#gone": {"lint": ["ci.no-regression-invariants"]},
        }
        status, findings = check_rules_lint_backed(RepoSnapshot(self.package(mapping)))
        self.assertEqual(status, "FINDINGS")
        text = "\n".join(findings)
        self.assertIn("unknown lint rule id `nope.not-a-rule`", text)
        self.assertIn("owner rule has no lint mapping", text)
        self.assertIn("neither lint ids nor an `unchecked` reason", text)
        self.assertIn("stale mapping `rules.md#gone`", text)

    def test_malformed_mapping_entry_is_a_finding(self):
        mapping = {rule_key("rules.md", "**Always** run CI before merge."): {"lint": "ci.no-regression-invariants"}}
        status, findings = check_rules_lint_backed(RepoSnapshot(self.package(mapping)))
        self.assertEqual(status, "FINDINGS")
        self.assertIn("`lint` must be a list of rule ids", "\n".join(findings))

    def test_personal_registry_ids_are_accepted_when_supplied(self):
        registry = Path(tempfile.mkdtemp(prefix="lint-personal-")) / "lint.md"
        registry.write_text("| Rule id | Applies when | Detail hook |\n| --- | --- | --- |\n| `thread.metadata-required` | threads | `lint-rules-threads` |\n", encoding="utf-8")
        self.assertIn("thread.metadata-required", known_rule_ids(registry))
        self.assertNotIn("thread.metadata-required", known_rule_ids())
        mapping = {
            rule_key("rules.md", "**Always** run CI before merge."): {"lint": ["thread.metadata-required"]},
            rule_key("rules.md", "Visual proof with every change."): {"unchecked": "visual proof needs a reviewer"},
            rule_key("rules/topic.md", "Ask A–D."): {"unchecked": "owner-interaction rule; no mechanical check yet"},
        }
        root = self.package(mapping)
        self.assertEqual("FINDINGS", check_rules_lint_backed(RepoSnapshot(root))[0])
        files = [Path("tavall-workflow.json"), Path("rules.md"), Path("lint-map.json"), Path("rules/topic.md")]
        self.assertEqual("PASS", lint_backed_report(root, files, known_rule_ids(registry))[0])

    def test_non_workflow_repository_is_not_applicable(self):
        self.assertEqual(check_rules_lint_backed(RepoSnapshot(git_repo({"rules.md": "- x\n"})))[0], "NOT_APPLICABLE")


if __name__ == "__main__":
    unittest.main()
