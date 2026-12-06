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

from check_commit_format import ALLOWED_TYPES, is_exempt, validate_subject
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
from verify_docs import repository_root, resolve_routes


class TavallLintTest(unittest.TestCase):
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
            "policyStatus": "approved",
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

    def test_01_git_subjects_ranges_shallow_hygiene_ledgers_and_terminology(self):
        # Canonical allowed-types sync with GIT_WORKFLOW.md + exemptions
        git_wf = (repository_root() / "docs/quality/GIT_WORKFLOW.md").read_text(encoding="utf-8")
        for tw in ALLOWED_TYPES:
            self.assertIn(f"- `{tw}`", git_wf)
        self.assertTrue(is_exempt("Merge pull request #1 from TavallStudios/x"))
        self.assertIsNone(validate_subject('Revert "Changed: Some work"'))

        # Subject & PR title
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule, "fix: wording")[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule, None, pr_title="Update README")[0])
        self.assertEqual("SKIPPED", evaluate(self.root, self.rule, None)[0])

        # Commit range + shallow checkout INCOMPLETE
        range_rule = self.rule | {"engine": "commit-range"}
        self.assertEqual("SKIPPED", evaluate(self.root, range_rule)[0])
        self.assertEqual("INCOMPLETE", evaluate(self.root, range_rule, git_base="missing")[0])
        base = self.git("rev-parse", "HEAD")
        (self.root / "n.txt").write_text("1\n", encoding="utf-8")
        self.git("add", "n.txt")
        self.commit("Added: Valid commit")
        self.assertEqual(("PASS", []), evaluate(self.root, range_rule, git_base=base))
        shallow = self.root / "shallow"
        self.git("clone", "-q", "--depth=2", self.root.as_uri(), str(shallow))
        self.assertEqual("INCOMPLETE", evaluate(shallow, range_rule, git_base=base)[0])
        (self.root / "n.txt").write_text("2\n", encoding="utf-8")
        self.git("add", "n.txt")
        self.commit("feat: bad commit")
        self.assertEqual("FINDINGS", evaluate(self.root, range_rule, git_base=base)[0])

        # Hygiene, ledgers, terminology
        hyg = self.rule | {"engine": "working-tree-hygiene"}
        led = self.rule | {"engine": "no-local-ledgers"}
        term = self.rule | {"engine": "worker-lane-terminology"}
        (self.root / ".env.example").write_text("K=V\n", encoding="utf-8")
        (self.root / "docs/archive/ORCH-STATE.md").parent.mkdir(parents=True)
        (self.root / "docs/archive/ORCH-STATE.md").write_text("# old\n", encoding="utf-8")
        self.git("add", ".env.example", "docs/archive/ORCH-STATE.md")
        self.assertEqual(("PASS", []), evaluate(self.root, hyg))
        self.assertEqual(("PASS", []), evaluate(self.root, led))
        self.assertEqual(("PASS", []), evaluate(self.root, term))
        (self.root / ".env").write_text("S=1\n", encoding="utf-8")
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\r\necho 1\r\n")
        (self.root / "ORCH-STATE.md").write_text("# bad\n", encoding="utf-8")
        (self.root / "docs/quality/X.md").write_text("Put tasks in a review lane.\n", encoding="utf-8")
        self.git("add", ".env", "run.sh", "ORCH-STATE.md", "docs/quality/X.md")
        self.assertEqual("FINDINGS", evaluate(self.root, hyg)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, led)[0])
        self.assertEqual("FINDINGS", evaluate(self.root, term)[0])

    def test_02_docs_routing_readmes_agents_uppercase_svg_todo_and_descriptors(self):
        # Deterministic routing specificity
        routes = {"a": ["architecture"], "b": ["architecture test"], "c": ["git workflow"]}
        self.assertEqual({"b", "c"}, resolve_routes("architecture test and git workflow", routes))

        # README duplicate, links, module completeness
        readme = self.root / "README.md"
        readme.write_text("## Documentation\n\n- [Rules](docs/quality/RULES.md)\n", encoding="utf-8")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "readme-documentation"}))
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "readme-links"}))
        readme.write_text("## Documentation\n\n- [Bad](docs/MISSING.md)\n\n## Documentation Index\n", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "readme-documentation"})[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "readme-links"})[0])

        mod_rule = self.rule | {"engine": "readme-module-completeness"}
        (self.root / "m/.tavallci").mkdir(parents=True)
        (self.root / "m/.tavallci/ci.yaml").write_text("version: 2\n", encoding="utf-8")
        (self.root / "m/README.md").write_text("- Primary type: `FEATURE`\n- [.tavallci/ci.yaml](.tavallci/ci.yaml)\n", encoding="utf-8")
        self.git("add", "m")
        self.assertEqual(("PASS", []), evaluate(self.root, mod_rule))
        (self.root / "m/README.md").write_text("- Primary type: `LIBRARY`\n", encoding="utf-8")
        self.assertEqual("FINDINGS", evaluate(self.root, mod_rule)[0])

        # AGENTS.md, uppercase docs, SVG, TODO projection, Descriptors
        (self.root / "plugins/tavall-ai/agents/a").mkdir(parents=True)
        (self.root / "plugins/tavall-ai/agents/a/agent.md").write_text("# ok\n", encoding="utf-8")
        svg = self.root / "docs/d.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1" role="img"><title>T</title><desc>D</desc></svg>', encoding="utf-8")
        self.git("add", "plugins", "docs/d.svg")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "agents-md-policy"}))
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "docs-uppercase-filenames"}))
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "svg-diagram"}))

        (self.root / "AGENTS.md").write_text("# bad\n", encoding="utf-8")
        (self.root / "docs/low.md").write_text("# bad\n", encoding="utf-8")
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>x()</script></svg>', encoding="utf-8")
        (self.root / "TODO.md").write_text("# bad\n", encoding="utf-8")
        inv = self.root / "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md"
        inv.write_text("| R | Status |\n| - | - |\n| a | BOGUS |\n", encoding="utf-8")
        self.git("add", "AGENTS.md", "docs/low.md", "TODO.md", "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md")
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "agents-md-policy"})[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "docs-uppercase-filenames"})[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "svg-diagram"})[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "todo-projection"})[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": "descriptor-integrity"})[0])

        inv.write_text("| R | Status |\n| - | - |\n| a | NEEDS_OWNER_REVIEW |\n", encoding="utf-8")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "descriptor-integrity"}))

    def test_03_ci_tavallci_exact_source_arch_suspension_tavallai_and_gradle(self):
        (self.root / ".tavallci/scripts").mkdir(parents=True)
        (self.root / ".tavallci/scripts/ok.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/verify").write_text("#!/bin/sh\necho $TAVALL_CI_EXPECTED_HEAD\n", encoding="utf-8")
        ci = self.root / ".tavallci/ci.yaml"
        ci.write_text("version: 2\nsource:\n  repository: o/r\n  provider: github\nrequiredChecks:\n  - q\nchecks:\n  q:\n    executor: shell\n    script: .tavallci/scripts/ok.sh\n", encoding="utf-8")
        (self.root / ".tavallai").mkdir()
        (self.root / ".tavallai/tavallai.json").write_text(json.dumps({"schemaVersion": 2, "directoryType": "PROVENANCE"}), encoding="utf-8")
        self.git("add", ".tavallci", "scripts", ".tavallai")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "build-authority"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        (self.root / ".github/workflows").mkdir(parents=True)
        (self.root / ".github/workflows/ci.yml").write_text("name: bad\n", encoding="utf-8")
        ci.write_text("version: 1\nchecks:\n  a:\n    executor: shell\n    script: missing.sh\n    gradleProperties:\n      tavallCiX: 1\n    tasks: [architectureTest]\n", encoding="utf-8")
        (self.root / ".tavallai/tavallai.json").write_text("[]", encoding="utf-8")
        (self.root / "build.gradle.kts").write_text('repositories { mavenLocal(); maven { url = uri("https://maven.pkg.github.com/a/b") } }\ndependencies { implementation("a:b:+") }\n', encoding="utf-8")
        (self.root / "settings.gradle.kts").write_text('includeBuild("../x")\n', encoding="utf-8")
        (self.root / "gradle.properties").write_text("version=bad\n", encoding="utf-8")
        self.git("add", ".github", "build.gradle.kts", "settings.gradle.kts", "gradle.properties")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "build-authority", "gradle-versioning"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_04_java_boundaries_routes_enums_registry_security_deploy_oxlint_and_ai_qa(self):
        # Clean repo reports NOT_APPLICABLE on Java/JS/deploy/AI-QA rules
        for eng in ("java-routes", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-networking-boundaries", "java-custom-enum", "java-registry-singleton", "deployment-db-manifests", "oxlint", "delegated-ai-qa"):
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        # Positive & negative Java/security/deploy/oxlint/ai-qa fixtures
        jdir = self.root / "tavall-filesystem/src/main/java/org/tavall"
        jdir.mkdir(parents=True)
        (jdir / "Routes.java").write_text('class Routes { public static final String A = "/a//b"; public static final String B = "/a//b"; }\n', encoding="utf-8")
        (jdir / "Bad.java").write_text(
            'import org.opencv.core.Mat;\nimport io.lettuce.core.RedisClient;\n'
            'class Bad extends CustomEnum {\n'
            '  static IMyRegistry REG;\n'
            '  public Bad() {}\n'
            '  public static Bad valueOf(String s) { return null; }\n'
            '  @GetMapping("/x") void f() {\n'
            '    new ProcessBuilder("ffmpeg"); DriverManager.getConnection("x");\n'
            '    RedisClient.create("r"); new Thread(() -> {}); e.printStackTrace();\n'
            '    String u = "http://api.tavall.org/v1";\n'
            '  }\n}\n',
            encoding="utf-8",
        )
        ndir = self.root / "tavall-networking/src/main/java/org/tavall"
        ndir.mkdir(parents=True)
        (ndir / "Net.java").write_text("import org.bukkit.Bukkit;\nclass Net {}\n", encoding="utf-8")
        (self.root / "leak.txt").write_text("-----BEGIN RSA PRIVATE KEY-----\n", encoding="utf-8")  # lint:allow-secret-fixture
        (self.root / ".tavallcd").mkdir()
        (self.root / ".tavallcd/deployment.json").write_text("{}", encoding="utf-8")
        (self.root / "init.sql").write_text("CREATE ROLE app SUPERUSER;\n", encoding="utf-8")
        (self.root / "app.js").write_text("var x = 1;\n", encoding="utf-8")
        (self.root / "qa_task_board.py").write_text("print('no cli')\n", encoding="utf-8")
        self.git("add", "tavall-filesystem", "tavall-networking", "leak.txt", ".tavallcd", "init.sql", "app.js", "qa_task_board.py")

        for eng in ("java-routes", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-networking-boundaries", "java-custom-enum", "java-registry-singleton", "plaintext-tavall-urls", "secret-literals", "deployment-db-manifests", "delegated-ai-qa"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        with patch("lint_shadow.shutil.which", return_value=None):
            self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule | {"engine": "oxlint"})[0])

    def test_05_authority_drift_snapshot_and_suspended_handling(self):
        self.rule["authority"]["revision"] = "a" * 40
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.doc.write_text("# Drifted\n", encoding="utf-8")
        self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule, "Docs: Add recipe")[0])
        self.doc.write_bytes(self.original)
        suspended = self.rule | {"engine": "none", "lifecycle": "binding-analysis-suspended"}
        self.assertEqual(("DEFERRED", ["Caller-owned evidence"]), evaluate(self.root, suspended, None))

    def test_06_baseline_debt_ratchet_and_strict_vs_shadow_exit_contracts(self):
        finding = "sample violation"
        entries = [{
            "id": "debt-1", "ruleId": "git.typed-subject", "path": "HEAD", "finding": finding,
            "fingerprint": finding_fingerprint("git.typed-subject", finding),
            "owner": "owner", "issueRef": "Docs #186", "reason": "migration", "reviewBy": "2027-01-31",
        }]
        res, exp, stale = apply_baseline([{"id": "git.typed-subject", "status": "FINDINGS", "findings": [finding]}], entries, date(2026, 12, 6))
        self.assertEqual(("DEBT", [], []), (res[0]["status"], exp, stale))
        _, exp2, _ = apply_baseline([{"id": "git.typed-subject", "status": "FINDINGS", "findings": [finding]}], entries, date(2027, 2, 1))
        self.assertEqual(1, len(exp2))
        _, _, stale3 = apply_baseline([{"id": "git.typed-subject", "status": "PASS", "findings": []}], entries, date(2026, 12, 6))
        self.assertEqual(1, len(stale3))

        for argv, expected in (
            (["check", "--mode", "strict", "--rule", "git.typed-subject", "--subject", "fix: bad"], 1),
            (["check", "--mode", "shadow", "--rule", "git.typed-subject", "--subject", "fix: bad"], 0),
            (["check", "--mode", "strict", "--rule", "git.typed-subject", "--subject", "Fixed: Valid"], 0),
            (["check", "--mode", "strict", "--rule", "git.commit-range-format", "--git-base", "missing-ref-xyz"], 2),
            (["check", "--mode", "strict", "--rule", "provenance.tavallai-format", "--today", "2027-02-01"], 1),
            (["check", "--mode", "strict", "--rule", "unknown.rule"], 64),
        ):
            with redirect_stdout(StringIO()):
                self.assertEqual(expected, run(argv), f"argv={argv}")

    def test_07_pack_validation_rejects_duplicate_ids_and_unapproved_blocking(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": []}, "rules": [self.rule, self.rule]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)
        bad = self.rule | {"policyStatus": "proposed", "lifecycle": "binding-ready"}
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": [{"category": 1, "recovery": "individual-source", "policyStatus": "proposed", "rules": [bad["id"]]}]}, "rules": [bad]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "approved policy"):
            load_pack(self.root)

    def test_08_live_rule_pack_and_baseline_reconcile_all_216_positions(self):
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
        self.assertEqual(35, sum(1 for r in rules if r["lifecycle"] in EXECUTABLE_LIFECYCLES))
        for rule in rules:
            self.assertIsNone(source_problem(live_root, rule), f"authority drift in {rule['id']}")
            if rule["policyStatus"] in {"proposed", "suspended", "conflict"}:
                self.assertNotIn(rule["lifecycle"], EXECUTABLE_LIFECYCLES, f"unapproved rule activated: {rule['id']}")


if __name__ == "__main__":
    unittest.main()
