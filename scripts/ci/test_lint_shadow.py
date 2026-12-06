from contextlib import redirect_stdout
from datetime import date
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lint_shadow import (
    EXECUTABLE_LIFECYCLES,
    apply_baseline,
    evaluate,
    finding_fingerprint,
    load_baseline,
    load_pack,
    run,
    source_problem,
)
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
            "lifecycle": "binding-ready",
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

    def test_working_tree_hygiene_flags_secret_files_and_crlf_but_allows_env_example(self):
        rule = self.rule | {"engine": "working-tree-hygiene"}
        (self.root / ".env.example").write_text("KEY=placeholder\n", encoding="utf-8")
        self.git("add", ".env.example")
        self.assertEqual(("PASS", []), evaluate(self.root, rule))
        (self.root / ".env").write_text("SECRET=1\n", encoding="utf-8")
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\r\necho hi\r\n")
        self.git("add", ".env", "run.sh")
        status, findings = evaluate(self.root, rule)
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(".env" in item for item in findings))
        self.assertTrue(any("CRLF" in item for item in findings))

    def test_no_local_orchestration_ledgers_and_worker_lane_terminology(self):
        ledger_rule = self.rule | {"engine": "no-local-ledgers"}
        term_rule = self.rule | {"engine": "worker-lane-terminology"}
        archived = self.root / "docs/archive/ORCH-STATE.md"
        archived.parent.mkdir(parents=True)
        archived.write_text("# Archived\n", encoding="utf-8")
        self.git("add", "docs/archive/ORCH-STATE.md")
        self.assertEqual(("PASS", []), evaluate(self.root, ledger_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, term_rule))

        bad_ledger = self.root / "ORCH-STATE.md"
        bad_ledger.write_text("# Active ledger\n", encoding="utf-8")
        self.git("add", "ORCH-STATE.md")
        self.assertEqual("FINDINGS", evaluate(self.root, ledger_rule)[0])

        bad_doc = self.root / "docs/quality/EXTRA.md"
        bad_doc.write_text("Assign each task to a dedicated review lane.\n", encoding="utf-8")
        self.git("add", "docs/quality/EXTRA.md")
        status, findings = evaluate(self.root, term_rule)
        self.assertEqual("FINDINGS", status)
        self.assertIn("worker-as-lane", findings[0])

    def test_readme_duplicate_index_routing_links_and_module_completeness(self):
        readme = self.root / "README.md"
        dup_rule = self.rule | {"engine": "readme-documentation"}
        link_rule = self.rule | {"engine": "readme-links"}
        mod_rule = self.rule | {"engine": "readme-module-completeness"}
        readme.write_text(
            "## Documentation\n\n- [Policy](docs/quality/RULES.md)\n\n```md\n## Documentation Index\n```\n",
            encoding="utf-8",
        )
        self.assertEqual(("PASS", []), evaluate(self.root, dup_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, link_rule))
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, mod_rule)[0])

        mod_ci = self.root / "demo-mod/.tavallci/ci.yaml"
        mod_ci.parent.mkdir(parents=True)
        mod_ci.write_text("version: 2\n", encoding="utf-8")
        mod_readme = self.root / "demo-mod/README.md"
        mod_readme.write_text("# Demo\n\n- Primary type: `FEATURE`\n- CI: [.tavallci/ci.yaml](.tavallci/ci.yaml)\n", encoding="utf-8")
        self.git("add", "demo-mod")
        self.assertEqual(("PASS", []), evaluate(self.root, mod_rule))

        mod_readme.write_text("# Demo\n\n- Primary type: `LIBRARY`\n", encoding="utf-8")
        m_status, m_findings = evaluate(self.root, mod_rule)
        self.assertEqual("FINDINGS", m_status)
        self.assertTrue(any("LIBRARY" in item for item in m_findings))
        self.assertTrue(any(".tavallci/ci.yaml" in item for item in m_findings))

        readme.write_text(
            "## Documentation\n\n- [Missing](docs/quality/MISSING.md)\n\n### Documentation Index ###\n",
            encoding="utf-8",
        )
        self.assertEqual("FINDINGS", evaluate(self.root, dup_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, link_rule)[0])

    def test_agents_md_uppercase_docs_todo_projection_and_descriptors(self):
        agents_rule = self.rule | {"engine": "agents-md-policy"}
        upper_rule = self.rule | {"engine": "docs-uppercase-filenames"}
        todo_rule = self.rule | {"engine": "todo-projection"}
        desc_rule = self.rule | {"engine": "descriptor-integrity"}

        exempt = self.root / "plugins/tavall-ai/agents/demo/agent.md"
        exempt.parent.mkdir(parents=True)
        exempt.write_text("# Agent\n", encoding="utf-8")
        self.git("add", str(exempt.relative_to(self.root)))
        self.assertEqual(("PASS", []), evaluate(self.root, agents_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, upper_rule))
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, todo_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, desc_rule)[0])

        (self.root / "AGENTS.md").write_text("# Hand-maintained\n", encoding="utf-8")
        (self.root / "docs/lowercase_note.md").write_text("# Bad\n", encoding="utf-8")
        (self.root / "TODO.md").write_text("# Ad-hoc TODO\n", encoding="utf-8")
        inv = self.root / "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md"
        inv.write_text("| Repo | Status |\n| --- | --- |\n| demo | BOGUS_STATE |\n", encoding="utf-8")
        self.git("add", "AGENTS.md", "docs/lowercase_note.md", "TODO.md", "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md")
        self.assertEqual("FINDINGS", evaluate(self.root, agents_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, upper_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, todo_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, desc_rule)[0])

        (self.root / "TODO.md").write_text(
            "# Repository TODO\n\n<!-- tavall-todo-projection\n"
            "source: x\nrepository: o/r\nmanaged-by: bot\nformat-version: 1\nsource-commit: abc\nsynced-at: 2026-12-06T00:00:00Z\n"
            "-->\n\n## Global authority\n",
            encoding="utf-8",
        )
        inv.write_text("| Repo | Status |\n| --- | --- |\n| demo | NEEDS_OWNER_REVIEW |\n", encoding="utf-8")
        self.assertEqual(("PASS", []), evaluate(self.root, todo_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, desc_rule))

    def test_svg_diagram_accessibility_checks_required_elements_and_scripts(self):
        rule = self.rule | {"engine": "svg-diagram"}
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, rule)[0])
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

    def test_ci_boundaries_tavallci_exact_source_and_arch_suspension(self):
        gha_rule = self.rule | {"engine": "github-actions-boundary"}
        ci_rule = self.rule | {"engine": "tavallci-contract"}
        exact_rule = self.rule | {"engine": "exact-source-entrypoint"}
        arch_rule = self.rule | {"engine": "architecture-test-suspension"}

        script = self.root / ".tavallci/scripts/check.sh"
        script.parent.mkdir(parents=True)
        script.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        verify_ep = self.root / "scripts/ci/verify"
        verify_ep.parent.mkdir(parents=True)
        verify_ep.write_text("#!/usr/bin/env bash\necho $TAVALL_CI_EXPECTED_HEAD\n", encoding="utf-8")
        ci_yaml = self.root / ".tavallci/ci.yaml"
        ci_yaml.write_text(
            "version: 2\nsource:\n  repository: TavallStudios/demo\n  provider: github\n"
            "requiredChecks:\n  - quality\nchecks:\n  quality:\n    executor: shell\n    script: .tavallci/scripts/check.sh\n",
            encoding="utf-8",
        )
        self.git("add", ".tavallci", "scripts/ci/verify")
        self.assertEqual(("PASS", []), evaluate(self.root, gha_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, ci_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, exact_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, arch_rule))

        wf = self.root / ".github/workflows/ci.yml"
        wf.parent.mkdir(parents=True)
        wf.write_text("name: bad\n", encoding="utf-8")
        self.git("add", ".github/workflows/ci.yml")
        self.assertEqual("FINDINGS", evaluate(self.root, gha_rule)[0])

        verify_ep.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, exact_rule)[0])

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
        self.assertEqual("FINDINGS", evaluate(self.root, arch_rule)[0])

    def test_tavallai_format_build_authority_and_gradle_versioning(self):
        ai_rule = self.rule | {"engine": "tavallai-format"}
        build_rule = self.rule | {"engine": "build-authority"}
        gradle_rule = self.rule | {"engine": "gradle-versioning"}

        ai_dir = self.root / ".tavallai"
        ai_dir.mkdir()
        manifest = ai_dir / "tavallai.json"
        manifest.write_text(json.dumps({"schemaVersion": 2, "directoryType": "PROVENANCE"}), encoding="utf-8")
        self.git("add", ".tavallai/tavallai.json")
        self.assertEqual(("PASS", []), evaluate(self.root, ai_rule))
        self.assertEqual(("PASS", []), evaluate(self.root, build_rule))
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, gradle_rule)[0])

        manifest.write_text(json.dumps({"version": 1}), encoding="utf-8")
        (ai_dir / "notes.md").write_text("# bad\n", encoding="utf-8")
        self.git("add", ".tavallai/notes.md")
        ai_status, ai_findings = evaluate(self.root, ai_rule)
        self.assertEqual("FINDINGS", ai_status)
        self.assertTrue(any("JSON exclusively" in item for item in ai_findings))
        self.assertTrue(any("directoryType" in item for item in ai_findings))
        manifest.write_text("[]", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, ai_rule)[0])

        gradle = self.root / "build.gradle.kts"
        gradle.write_text(
            'repositories { mavenLocal(); maven { url = uri("https://maven.pkg.github.com/org/repo") } }\n'
            'dependencies { implementation("org.example:lib:+") }\n',
            encoding="utf-8",
        )
        (self.root / "settings.gradle.kts").write_text('includeBuild("../sibling")\n', encoding="utf-8")
        (self.root / "gradle.properties").write_text("version=latest-bad\n", encoding="utf-8")
        self.git("add", "build.gradle.kts", "settings.gradle.kts", "gradle.properties")
        b_status, b_findings = evaluate(self.root, build_rule)
        self.assertEqual("FINDINGS", b_status)
        self.assertTrue(any("mavenLocal" in item for item in b_findings))
        self.assertTrue(any("GitHub Packages" in item for item in b_findings))
        g_status, g_findings = evaluate(self.root, gradle_rule)
        self.assertEqual("FINDINGS", g_status)
        self.assertTrue(any("gradlew" in item for item in g_findings))
        self.assertTrue(any("floating/dynamic" in item for item in g_findings))
        self.assertTrue(any("sibling" in item for item in g_findings))
        self.assertTrue(any("non-canonical version" in item for item in g_findings))

    def test_security_java_deployment_oxlint_and_delegated_ai_qa_adapters(self):
        sec_rule = self.rule | {"engine": "secret-literals"}
        routes_rule = self.rule | {"engine": "java-routes"}
        vendor_rule = self.rule | {"engine": "java-vendor-boundaries"}
        db_log_rule = self.rule | {"engine": "java-db-logging"}
        deploy_rule = self.rule | {"engine": "deployment-db-manifests"}
        ox_rule = self.rule | {"engine": "oxlint"}
        ai_qa_rule = self.rule | {"engine": "delegated-ai-qa"}

        self.assertEqual(("PASS", []), evaluate(self.root, sec_rule))
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, routes_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, vendor_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, db_log_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, deploy_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, ox_rule)[0])
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, ai_qa_rule)[0])

        # Hardcoded secret vs allowed fixture
        secret_file = self.root / "leak.txt"
        secret_file.write_text("token = AKIAIOSFODNN7EXAMPLE # lint:allow-secret-fixture\n", encoding="utf-8")
        self.git("add", "leak.txt")
        self.assertEqual(("PASS", []), evaluate(self.root, sec_rule))
        secret_file.write_text("-----BEGIN RSA PRIVATE KEY-----\n", encoding="utf-8")  # lint:allow-secret-fixture
        self.assertEqual("FINDINGS", evaluate(self.root, sec_rule)[0])

        # Java routes, vendor bypass, DB/logging
        routes_java = self.root / "web-mod/src/main/java/org/tavall/Routes.java"
        routes_java.parent.mkdir(parents=True)
        routes_java.write_text(
            'class Routes { public static final String A = "/api//bad"; public static final String B = "/api//bad"; }\n',
            encoding="utf-8",
        )
        ctrl_java = self.root / "web-mod/src/main/java/org/tavall/DemoController.java"
        ctrl_java.write_text(
            'class DemoController { @GetMapping("/inline") void x() { new ProcessBuilder("ffmpeg"); DriverManager.getConnection("x"); e.printStackTrace(); } }\n',
            encoding="utf-8",
        )
        self.git("add", "web-mod")
        self.assertEqual("FINDINGS", evaluate(self.root, routes_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, vendor_rule)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, db_log_rule)[0])

        # Deployment lineage + SQL privilege
        dep = self.root / ".tavallcd/deployment.json"
        dep.parent.mkdir(parents=True)
        dep.write_text(json.dumps({"artifactDigest": "sha256:1", "sourceRevision": "abc", "generation": 1, "environment": "staging"}), encoding="utf-8")
        sql = self.root / "init.sql"
        sql.write_text("CREATE ROLE app_staging LOGIN;\n", encoding="utf-8")
        self.git("add", ".tavallcd/deployment.json", "init.sql")
        self.assertEqual(("PASS", []), evaluate(self.root, deploy_rule))
        sql.write_text("CREATE ROLE app_staging SUPERUSER;\n", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, deploy_rule)[0])

        # Oxlint missing binary on JS repo returns INCOMPLETE (never false PASS)
        (self.root / "app.js").write_text("console.log('hi');\n", encoding="utf-8")
        self.git("add", "app.js")
        with patch("lint_shadow.shutil.which", return_value=None):
            self.assertEqual("INCOMPLETE", evaluate(self.root, ox_rule)[0])

        # Delegated AI/QA shim
        shim = self.root / "qa_task_board.py"
        shim.write_text("#!/usr/bin/env python3\n# delegates to /usr/local/bin/tavall-qa\n", encoding="utf-8")
        self.git("add", "qa_task_board.py")
        self.assertEqual(("PASS", []), evaluate(self.root, ai_qa_rule))
        shim.write_text("#!/usr/bin/env python3\nprint('reimplemented')\n", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, ai_qa_rule)[0])

    def test_baseline_debt_ratchet_and_strict_mode_exit_contracts(self):
        finding = "sample violation"
        fp = finding_fingerprint("git.typed-subject", finding)
        entries = [{
            "id": "debt-1",
            "ruleId": "git.typed-subject",
            "path": "HEAD",
            "finding": finding,
            "fingerprint": fp,
            "owner": "owner",
            "issueRef": "Docs #186",
            "reason": "migration",
            "reviewBy": "2027-01-31",
        }]
        # Matched unexpired -> DEBT, no expired/stale
        res, exp, stale = apply_baseline(
            [{"id": "git.typed-subject", "status": "FINDINGS", "findings": [finding]}],
            entries,
            date(2026, 12, 6),
        )
        self.assertEqual("DEBT", res[0]["status"])
        self.assertEqual([], exp)
        self.assertEqual([], stale)

        # Expired -> fails
        res2, exp2, _ = apply_baseline(
            [{"id": "git.typed-subject", "status": "FINDINGS", "findings": [finding]}],
            entries,
            date(2027, 2, 1),
        )
        self.assertEqual("FINDINGS", res2[0]["status"])
        self.assertEqual(1, len(exp2))

        # Stale (violation removed) -> fails
        _res3, _exp3, stale3 = apply_baseline(
            [{"id": "git.typed-subject", "status": "PASS", "findings": []}],
            entries,
            date(2026, 12, 6),
        )
        self.assertEqual(1, len(stale3))

        # CLI strict mode vs shadow mode exit codes
        buf = StringIO()
        with redirect_stdout(buf):
            code_bad_strict = run(["check", "--mode", "strict", "--rule", "git.typed-subject", "--subject", "fix: bad"])
        self.assertEqual(1, code_bad_strict)

        buf = StringIO()
        with redirect_stdout(buf):
            code_bad_shadow = run(["check", "--mode", "shadow", "--rule", "git.typed-subject", "--subject", "fix: bad"])
        self.assertEqual(0, code_bad_shadow)

        buf = StringIO()
        with redirect_stdout(buf):
            code_ok_strict = run(["check", "--mode", "strict", "--rule", "git.typed-subject", "--subject", "Fixed: Valid"])
        self.assertEqual(0, code_ok_strict)

        buf = StringIO()
        with redirect_stdout(buf):
            code_inc_strict = run(["check", "--mode", "strict", "--rule", "git.commit-range-format", "--git-base", "missing-ref-xyz"])
        self.assertEqual(2, code_inc_strict)

        buf = StringIO()
        with redirect_stdout(buf):
            code_expired = run(["check", "--mode", "strict", "--rule", "provenance.tavallai-format", "--today", "2027-02-01"])
        self.assertEqual(1, code_expired)

    def test_pack_rejects_duplicate_rule_ids(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({
            "schema": "tavall.lint.rule-pack/1",
            "mode": "dual",
            "rules": [self.rule, self.rule],
        }), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)

    def test_live_rule_pack_and_baseline_cover_all_216_positions_and_verify_hashes(self):
        live_root = repository_root()
        pack, rules, _digest = load_pack(live_root)
        _bl, bl_entries, _bl_sha = load_baseline(live_root / pack["baselinePath"])
        self.assertEqual(2, len(bl_entries))
        inv = pack["inventory"]
        self.assertEqual(216, inv["categoryCount"])
        cats = inv["categories"]
        self.assertEqual(list(range(1, 217)), [c["category"] for c in cats])
        self.assertEqual([55, 56], [c["category"] for c in cats if c["recovery"] == "unverified-gap"])
        self.assertEqual(85, sum(1 for c in cats if c["recovery"] == "grouped-recovered"))
        self.assertEqual(129, sum(1 for c in cats if c["recovery"] in {"recovered-individual", "individual-source"}))
        self.assertEqual(28, sum(1 for r in rules if r["lifecycle"] in EXECUTABLE_LIFECYCLES))
        for rule in rules:
            self.assertIsNone(source_problem(live_root, rule), f"authority drift in {rule['id']}")
            if rule["policyStatus"] in {"proposed", "suspended", "conflict"}:
                self.assertNotIn(rule["lifecycle"], EXECUTABLE_LIFECYCLES, f"unapproved rule activated: {rule['id']}")


if __name__ == "__main__":
    unittest.main()
