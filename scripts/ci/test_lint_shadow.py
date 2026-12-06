from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from lint_shadow import evaluate, load_pack, source_problem
from verify_docs import repository_root


class ShadowLintTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.doc = self.root / "docs/quality/RULES.md"
        self.doc.parent.mkdir(parents=True)
        self.original = b"# Policy\n\n## Subject\n\nA rule.\n"
        self.doc.write_bytes(self.original)
        self.git("init", "-q", "-b", "feature")
        self.git("add", ".")
        self.commit("Docs: Add fixture")
        self.rule = {
            "id": "git.typed-subject",
            "lifecycle": "shadow",
            "engine": "commit-format",
            "authority": {
                "path": "docs/quality/RULES.md",
                "section": "Subject",
                "startLine": 3,
                "endLine": 5,
                "revision": self.git("rev-parse", "HEAD"),
                "documentSha256": sha256(self.original).hexdigest(),
                "sectionSha256": sha256(b"## Subject\n\nA rule.\n").hexdigest(),
            },
            "evidence": "Caller-owned evidence",
        }

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def commit(self, message: str):
        self.git("-c", "user.name=Fixture", "-c", "user.email=lint@example.invalid", "commit", "-qm", message)

    def test_adapter_reports_findings_without_rewriting_the_subject(self):
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        status, findings = evaluate(self.root, self.rule, "fix: wording")
        self.assertEqual("FINDINGS", status)
        self.assertIn("Conventional Commit", findings[0])
        pr_status, pr_findings = evaluate(self.root, self.rule, None, pr_title="Update README")
        self.assertEqual("FINDINGS", pr_status)
        self.assertIn("untyped", pr_findings[0])

    def test_changed_authority_never_reports_success(self):
        self.doc.write_text("# Updated\n", encoding="utf-8")
        status, findings = evaluate(self.root, self.rule, "Docs: Add recipe")
        self.assertEqual("INCOMPLETE", status)
        self.assertIn("drifted", findings[0])

    def test_snapshot_can_check_pinned_bytes_without_historical_git_objects(self):
        self.rule["authority"]["revision"] = "a" * 40
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.doc.write_bytes(self.original + b"Unreviewed addition\n")
        self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule, "Docs: Add recipe")[0])

    def test_missing_evidence_and_suspended_engine_are_distinct(self):
        self.assertEqual("SKIPPED", evaluate(self.root, self.rule, None)[0])
        suspended = self.rule | {"engine": "none", "lifecycle": "binding-analysis-suspended"}
        self.assertEqual(("DEFERRED", ["Caller-owned evidence"]), evaluate(self.root, suspended, None))

    def test_commit_range_handles_clean_bad_missing_and_absent_base(self):
        rule = self.rule | {"engine": "commit-range"}
        self.assertEqual("SKIPPED", evaluate(self.root, rule)[0])
        self.assertEqual("INCOMPLETE", evaluate(self.root, rule, git_base="missing-base")[0])
        base = self.git("rev-parse", "HEAD")
        (self.root / "note.txt").write_text("ok\n", encoding="utf-8")
        self.git("add", "note.txt")
        self.commit("Added: Valid range commit")
        self.assertEqual(("PASS", []), evaluate(self.root, rule, git_base=base))
        (self.root / "note.txt").write_text("bad\n", encoding="utf-8")
        self.git("add", "note.txt")
        self.commit("feat: invalid conventional prefix")
        status, findings = evaluate(self.root, rule, git_base=base)
        self.assertEqual("FINDINGS", status)
        self.assertIn("Conventional Commit", findings[0])

    def test_shallow_range_with_both_endpoints_is_incomplete(self):
        base = self.git("rev-parse", "HEAD")
        (self.root / "note.txt").write_text("change\n", encoding="utf-8")
        self.git("add", "note.txt")
        self.commit("Added: Verify shallow range handling")
        shallow = self.root / "shallow"
        self.git("clone", "-q", "--depth=2", self.root.as_uri(), str(shallow))
        rule = self.rule | {"engine": "commit-range"}
        self.assertEqual("INCOMPLETE", evaluate(shallow, rule, git_base=base)[0])
        self.assertEqual("INCOMPLETE", evaluate(shallow, rule, git_range=f"{base}..HEAD")[0])

    def test_working_tree_hygiene_flags_secret_files_but_allows_env_example(self):
        rule = self.rule | {"engine": "working-tree-hygiene"}
        (self.root / ".env.example").write_text("KEY=placeholder\n", encoding="utf-8")
        self.git("add", ".env.example")
        self.assertEqual(("PASS", []), evaluate(self.root, rule))
        (self.root / ".env").write_text("SECRET=1\n", encoding="utf-8")
        self.git("add", ".env")
        status, findings = evaluate(self.root, rule)
        self.assertEqual("FINDINGS", status)
        self.assertIn(".env", findings[0])

    def test_readme_duplicate_index_and_routing_links(self):
        readme = self.root / "README.md"
        dup_rule = self.rule | {"engine": "readme-documentation"}
        link_rule = self.rule | {"engine": "readme-links"}
        readme.write_text(
            "## Documentation\n\n- [Policy](docs/quality/RULES.md)\n\n```md\n## Documentation Index\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(("PASS", []), evaluate(self.root, dup_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, link_rule))
        readme.write_text(
            "## Documentation\n\n- [Missing](docs/quality/MISSING.md)\n\n### Documentation Index ###\n",
            encoding="utf-8",
        )
        self.assertEqual("FINDINGS", evaluate(self.root, dup_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, link_rule)[0])

    def test_agents_md_policy_exempts_agent_definitions_and_flags_root_agents(self):
        rule = self.rule | {"engine": "agents-md-policy"}
        exempt = self.root / "plugins/tavall-ai/agents/demo/agent.md"
        exempt.parent.mkdir(parents=True)
        exempt.write_text("# Agent\n", encoding="utf-8")
        self.git("add", str(exempt.relative_to(self.root)))
        self.assertEqual(("PASS", []), evaluate(self.root, rule))
        prohibited = self.root / "AGENTS.md"
        prohibited.write_text("# Hand-maintained\n", encoding="utf-8")
        self.git("add", "AGENTS.md")
        status, findings = evaluate(self.root, rule)
        self.assertEqual("FINDINGS", status)
        self.assertIn("AGENTS.md", findings[0])

    def test_svg_diagram_accessibility_checks_required_elements_and_scripts(self):
        rule = self.rule | {"engine": "svg-diagram"}
        svg = self.root / "docs/diagram.svg"
        svg.write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" role="img">'
            "<title>Demo</title><desc>Accessible diagram</desc></svg>\n",
            encoding="utf-8",
        )
        self.git("add", "docs/diagram.svg")
        self.assertEqual(("PASS", []), evaluate(self.root, rule))
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>\n', encoding="utf-8")
        status, findings = evaluate(self.root, rule)
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("viewBox" in item for item in findings))
        self.assertTrue(any("<script>" in item for item in findings))

    def test_ci_boundaries_and_tavallci_contract(self):
        gha_rule = self.rule | {"engine": "github-actions-boundary"}
        ci_rule = self.rule | {"engine": "tavallci-contract"}
        script = self.root / ".tavallci/scripts/check.sh"
        script.parent.mkdir(parents=True)
        script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        ci_yaml = self.root / ".tavallci/ci.yaml"
        ci_yaml.write_text(
            "version: 2\nchecks:\n  quality:\n    executor: shell\n    script: .tavallci/scripts/check.sh\n",
            encoding="utf-8",
        )
        self.git("add", ".tavallci")
        self.assertEqual(("PASS", []), evaluate(self.root, gha_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, ci_rule))

        wf = self.root / ".github/workflows/ci.yml"
        wf.parent.mkdir(parents=True)
        wf.write_text("name: bad\n", encoding="utf-8")
        self.git("add", ".github/workflows/ci.yml")
        self.assertEqual("FINDINGS", evaluate(self.root, gha_rule)[0])

        ci_yaml.write_text(
            "version: 2\nchecks:\n  architecture:\n    executor: shell\n"
            "    script: .tavallci/scripts/missing.sh\n    gradleProperties:\n      tavallCiMode: x\n"
            "    tasks: [architectureTest]\n",
            encoding="utf-8",
        )
        status, findings = evaluate(self.root, ci_rule)
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("architecture-test" in item for item in findings))
        self.assertTrue(any("reserved" in item for item in findings))
        self.assertTrue(any("does not exist" in item for item in findings))

    def test_tavallai_format_and_build_authority(self):
        ai_rule = self.rule | {"engine": "tavallai-format"}
        build_rule = self.rule | {"engine": "build-authority"}
        ai_dir = self.root / ".tavallai"
        ai_dir.mkdir()
        manifest = ai_dir / "tavallai.json"
        manifest.write_text(json.dumps({"schemaVersion": 2, "directoryType": "PROVENANCE"}), encoding="utf-8")
        self.git("add", ".tavallai/tavallai.json")
        self.assertEqual(("PASS", []), evaluate(self.root, ai_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, build_rule))

        manifest.write_text(json.dumps({"version": 1}), encoding="utf-8")
        (ai_dir / "notes.md").write_text("# bad\n", encoding="utf-8")
        self.git("add", ".tavallai/notes.md")
        ai_status, ai_findings = evaluate(self.root, ai_rule)
        self.assertEqual("FINDINGS", ai_status)
        self.assertTrue(any("JSON exclusively" in item for item in ai_findings))
        self.assertTrue(any("directoryType" in item for item in ai_findings))
        manifest.write_text("[]", encoding="utf-8")
        status, findings = evaluate(self.root, ai_rule)
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("must be a JSON object" in item for item in findings))

        gradle = self.root / "build.gradle.kts"
        gradle.write_text('repositories { mavenLocal(); maven { url = uri("https://maven.pkg.github.com/org/repo") } }\n', encoding="utf-8")
        self.git("add", "build.gradle.kts")
        b_status, b_findings = evaluate(self.root, build_rule)
        self.assertEqual("FINDINGS", b_status)
        self.assertTrue(any("mavenLocal" in item for item in b_findings))
        self.assertTrue(any("GitHub Packages" in item for item in b_findings))

    def test_pack_rejects_duplicate_rule_ids(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({
            "schema": "tavall.lint.rule-pack/1",
            "mode": "shadow",
            "rules": [self.rule, self.rule],
        }), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)

    def test_live_rule_pack_covers_all_216_positions_and_verifies_authority_hashes(self):
        live_root = repository_root()
        pack, rules, _digest = load_pack(live_root)
        inv = pack["inventory"]
        self.assertEqual(216, inv["categoryCount"])
        cats = inv["categories"]
        self.assertEqual(list(range(1, 217)), [c["category"] for c in cats])
        self.assertEqual([55, 56], [c["category"] for c in cats if c["recovery"] == "unverified-gap"])
        self.assertEqual(85, sum(1 for c in cats if c["recovery"] == "grouped-recovered"))
        self.assertEqual(129, sum(1 for c in cats if c["recovery"] in {"recovered-individual", "individual-source"}))
        for rule in rules:
            self.assertIsNone(source_problem(live_root, rule), f"authority drift in {rule['id']}")
            if rule["policyStatus"] in {"proposed", "suspended", "conflict"}:
                self.assertNotEqual("shadow", rule["lifecycle"], f"unapproved rule activated: {rule['id']}")


if __name__ == "__main__":
    unittest.main()
