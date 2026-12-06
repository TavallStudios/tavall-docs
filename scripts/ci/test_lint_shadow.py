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
    SUPPORTED,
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
        git_wf = (repository_root() / "docs/quality/GIT_WORKFLOW.md").read_text(encoding="utf-8")
        for tw in ALLOWED_TYPES:
            self.assertIn(f"- `{tw}`", git_wf)
        self.assertTrue(is_exempt("Merge pull request #1 from TavallStudios/x"))
        self.assertIsNone(validate_subject('Revert "Changed: Some work"'))

        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule, "fix: wording")[0])
        self.assertEqual("FINDINGS", evaluate(self.root, self.rule, None, pr_title="Update README")[0])
        self.assertEqual("SKIPPED", evaluate(self.root, self.rule, None)[0])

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

        hyg, led, term = (self.rule | {"engine": e} for e in ("working-tree-hygiene", "no-local-ledgers", "worker-lane-terminology"))
        (self.root / ".env.example").write_text("K=V\n", encoding="utf-8")
        (self.root / "docs/archive").mkdir(parents=True)
        (self.root / "docs/archive/ORCH-STATE.md").write_text("# old\n", encoding="utf-8")
        self.git("add", ".env.example", "docs/archive/ORCH-STATE.md")
        for r in (hyg, led, term):
            self.assertEqual(("PASS", []), evaluate(self.root, r))
        (self.root / ".env").write_text("S=1\n", encoding="utf-8")
        (self.root / "run.sh").write_bytes(b"#!/bin/sh\r\necho 1\r\n")
        (self.root / "ORCH-STATE.md").write_text("# bad\n", encoding="utf-8")
        (self.root / "docs/quality/X.md").write_text("Put tasks in a review lane.\n", encoding="utf-8")
        self.git("add", ".env", "run.sh", "ORCH-STATE.md", "docs/quality/X.md")
        for r in (hyg, led, term):
            self.assertEqual("FINDINGS", evaluate(self.root, r)[0])

    def test_02_docs_typed_structure_readmes_svg_todo_descriptors_and_retired_infra(self):
        self.assertEqual({"b", "c"}, resolve_routes("architecture test and git workflow", {"a": ["architecture"], "b": ["architecture test"], "c": ["git workflow"]}))
        readme = self.root / "README.md"
        readme.write_text("## Documentation\n\n- [Rules](docs/quality/RULES.md)\n", encoding="utf-8")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "readme-documentation"}))
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "readme-links"}))

        (self.root / "m/.tavallci").mkdir(parents=True)
        (self.root / "m/.tavallci/ci.yaml").write_text("version: 2\n", encoding="utf-8")
        (self.root / "m/README.md").write_text("- Primary type: `FEATURE`\n- [.tavallci/ci.yaml](.tavallci/ci.yaml)\n", encoding="utf-8")
        (self.root / "docs/A_DESIGN.md").write_text("# A\n\n## About\nOk\n", encoding="utf-8")
        (self.root / "docs/A_PROGRESSION.md").write_text("# A\n\nStatus: Active\n", encoding="utf-8")
        (self.root / "docs/A_DEPLOYMENT.md").write_text("# A\n\nTarget: staging\n", encoding="utf-8")
        (self.root / "docs/A_GENERAL.md").write_text("# A\n\nPromise.\n", encoding="utf-8")
        svg = self.root / "docs/d.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1" role="img"><title>T</title><desc>D</desc></svg>', encoding="utf-8")
        self.git("add", "m", "docs")
        for eng in ("readme-module-completeness", "agents-md-policy", "docs-uppercase-filenames", "svg-diagram", "docs-design-structure", "docs-progression-structure", "docs-deployment-structure", "docs-general-article-marketing", "docs-no-retired-infra"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        readme.write_text("## Documentation\n\n- [Bad](docs/MISSING.md)\n\n## Documentation Index\n", encoding="utf-8")
        (self.root / "m/README.md").write_text("- Primary type: `LIBRARY`\n", encoding="utf-8")
        (self.root / "AGENTS.md").write_text("# bad\n", encoding="utf-8")
        (self.root / "docs/low.md").write_text("# bad\n", encoding="utf-8")
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><script>x()</script></svg>', encoding="utf-8")
        (self.root / "TODO.md").write_text("# bad\n", encoding="utf-8")
        (self.root / "docs/quality/TAVALL_DESCRIPTOR_INVENTORY.md").write_text("| R | Status |\n| - | - |\n| a | BOGUS |\n", encoding="utf-8")
        (self.root / "docs/A_DESIGN.md").write_text("Lifecycle: FINAL\nTBD\n", encoding="utf-8")
        (self.root / "docs/A_PROGRESSION.md").write_text("plain text\n", encoding="utf-8")
        (self.root / "docs/A_DEPLOYMENT.md").write_text("plain text\n", encoding="utf-8")
        (self.root / "docs/A_GENERAL.md").write_text("100% guaranteed\n", encoding="utf-8")
        (self.root / "docs/ACTIVE.md").write_text("Deploy to OVHcloud today.\n", encoding="utf-8")
        self.git("add", "AGENTS.md", "TODO.md", "docs")
        for eng in ("readme-documentation", "readme-links", "readme-module-completeness", "agents-md-policy", "docs-uppercase-filenames", "svg-diagram", "todo-projection", "descriptor-integrity", "docs-design-structure", "docs-progression-structure", "docs-deployment-structure", "docs-general-article-marketing", "docs-no-retired-infra"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_03_ci_tavallci_exact_source_arch_suspension_tavallai_and_gradle(self):
        (self.root / ".tavallci/scripts").mkdir(parents=True)
        (self.root / ".tavallci/scripts/ok.sh").write_text("#!/bin/sh\nset -eu\nexit 0\n", encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/verify").write_text("#!/bin/sh\nset -eu\necho $TAVALL_CI_EXPECTED_HEAD\n", encoding="utf-8")
        ci = self.root / ".tavallci/ci.yaml"
        ci.write_text("version: 2\nsource:\n  repository: o/r\n  provider: github\nrequiredChecks:\n  - q\nchecks:\n  q:\n    executor: shell\n    script: .tavallci/scripts/ok.sh\n", encoding="utf-8")
        (self.root / ".tavallai").mkdir()
        (self.root / ".tavallai/tavallai.json").write_text(json.dumps({"schemaVersion": 2, "directoryType": "PROVENANCE"}), encoding="utf-8")
        self.git("add", ".tavallci", "scripts", ".tavallai")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "build-authority", "shell-scripts-safety"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        (self.root / ".github/workflows").mkdir(parents=True)
        (self.root / ".github/workflows/ci.yml").write_text("name: bad\n", encoding="utf-8")
        ci.write_text("version: 1\nchecks:\n  a:\n    executor: shell\n    script: missing.sh\n    gradleProperties:\n      tavallCiX: 1\n    tasks: [architectureTest]\n", encoding="utf-8")
        (self.root / ".tavallci/scripts/ok.sh").write_text("#!/bin/sh\n./gradlew clean test\ncurl https://x | sh\n", encoding="utf-8")
        (self.root / ".tavallai/tavallai.json").write_text("[]", encoding="utf-8")
        (self.root / "build.gradle.kts").write_text('repositories { mavenLocal(); maven { url = uri("https://maven.pkg.github.com/a/b") } }\ndependencies { implementation("a:b:+") }\n', encoding="utf-8")
        (self.root / "settings.gradle.kts").write_text('includeBuild("../x")\n', encoding="utf-8")
        (self.root / "gradle.properties").write_text("version=bad\n", encoding="utf-8")
        self.git("add", ".github", "build.gradle.kts", "settings.gradle.kts", "gradle.properties")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "build-authority", "gradle-versioning", "shell-scripts-safety"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_04_all_25_tree_sitter_java_ast_rules_positive_and_negative(self):
        # Clean Java module passes all applicable AST rules
        clean_dir = self.root / "demo/src/main/java/org/tavall"
        clean_dir.mkdir(parents=True)
        (clean_dir / "OrderService.java").write_text(
            "package org.tavall;\npublic interface IOrderService { String resolveOrder(String id); }\n"
            "public final class OrderService implements IOrderService {\n"
            "  public String resolveOrder(String orderId) { String normalized = orderId.trim(); return normalized; }\n}\n",
            encoding="utf-8",
        )
        self.git("add", "demo")
        for eng in ("java-no-repository-store", "java-no-manager-junk-util", "java-no-non-static-inner", "java-no-empty-marker", "java-no-var-locals", "java-no-numbered-vars", "java-no-vague-methods", "java-no-forwarding-methods", "java-no-mutable-static", "java-no-app-mutable-maps", "java-no-static-locator", "java-no-managed-ctor-di", "java-registry-singleton", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-native-interop"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        # Violating Java fixtures trigger all 25 Java AST engines
        jdir = self.root / "tavall-filesystem-cli/src/main/java/org/tavall"
        jdir.mkdir(parents=True)
        (jdir / "Routes.java").write_text('class Routes { public static String A = "/a//b"; public static final String B = "/a//b"; }\n', encoding="utf-8")
        (jdir / "BadRepository.java").write_text(
            'import org.opencv.core.Mat;\nimport io.lettuce.core.RedisClient;\nimport sun.misc.Unsafe;\nimport org.bukkit.Bukkit;\n'
            'interface EmptyMarker {}\n'
            '@Entity @RestController @ProvidedDependency\n'
            'public class BadRepository extends CustomEnum implements DependencyAccess, CLICommand, IDependencyFactory<Map> {\n'
            '  static int counter = 0;\n  static IMyRegistry REG;\n  private final HashMap<String, String> cache = new HashMap<>();\n'
            '  class Inner {}\n'
            '  public BadRepository(IOrderService svc) {}\n'
            '  public static BadRepository getInstance() { return null; }\n'
            '  public static BadRepository valueOf(String s) { return null; }\n'
            '  public String fetch(String id) { return delegate.fetch(id); }\n'
            '  public native void rawJni();\n'
            '  @GetMapping("/x") void doThing() {\n'
            '    var tmp1 = "x"; EntityManager em = null; em.flush();\n'
            '    new ProcessBuilder("ffmpeg"); new ProcessBuilder("tavall"); System.exit(1);\n'
            '    DriverManager.getConnection("x"); RedisClient.create("r"); new Thread(() -> {}); e.printStackTrace();\n'
            '  }\n}\n',
            encoding="utf-8",
        )
        (jdir / "BadManager.java").write_text("class BadManager {}\n", encoding="utf-8")
        ndir = self.root / "tavall-networking/src/main/java/org/tavall"
        ndir.mkdir(parents=True)
        (ndir / "Net.java").write_text("import org.bukkit.Bukkit;\nclass Net {}\n", encoding="utf-8")
        tdir = self.root / "demo/src/test/java/org/tavall"
        tdir.mkdir(parents=True)
        (tdir / "BadTest.java").write_text("import com.tngtech.archunit.core.domain.JavaClasses;\nclass BadTest { @Disabled void x() { f.setAccessible(true); } }\n", encoding="utf-8")
        self.git("add", "tavall-filesystem-cli", "tavall-networking", "demo/src/test")

        for eng in ("java-no-repository-store", "java-no-manager-junk-util", "java-no-non-static-inner", "java-no-empty-marker", "java-no-var-locals", "java-no-numbered-vars", "java-no-vague-methods", "java-no-forwarding-methods", "java-no-mutable-static", "java-no-app-mutable-maps", "java-no-static-locator", "java-no-managed-ctor-di", "java-tidi-provided-dep", "java-custom-enum", "java-registry-singleton", "java-cli-contract", "java-routes", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-networking-boundaries", "java-test-hygiene", "java-native-interop"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_05_web_db_security_crypto_and_ops_rules(self):
        (self.root / "web-demo").mkdir()
        (self.root / "web-demo/page.html").write_text('<!DOCTYPE html><html><body><img src="a.png"><a href="/admin">A</a></body></html>\n', encoding="utf-8")
        (self.root / "web-demo/app.js").write_text('eval("1+1"); const u = "http://api.tavall.org";\n', encoding="utf-8")
        (self.root / "web-demo/sec.py").write_text('import hashlib, subprocess\nhashlib.md5(b"x")\nsubprocess.run("ls", shell=True)\nverify=False\nlogger.info(f"Bearer {token}")\n', encoding="utf-8")
        (self.root / "leak.txt").write_text("-----BEGIN RSA PRIVATE KEY-----\n", encoding="utf-8")  # lint:allow-secret-fixture
        (self.root / ".tavallcd").mkdir()
        (self.root / ".tavallcd/deployment.json").write_text("{}", encoding="utf-8")
        (self.root / ".tavallcd/backup-2026.json").write_text("{}", encoding="utf-8")
        (self.root / "init.sql").write_text("CREATE DATABASE badname;\nCREATE ROLE app SUPERUSER;\n", encoding="utf-8")
        (self.root / "app.service").write_text("[Service]\nUser=root\nExecStart=redis 0.0.0.0:6379\n", encoding="utf-8")
        (self.root / "release-manifest.json").write_text("{}", encoding="utf-8")
        (self.root / "package.json").write_text('{"dependencies":{"x":"*"}}\n', encoding="utf-8")
        (self.root / "api.schema.json").write_text("{}\n", encoding="utf-8")
        self.git("add", "web-demo", "leak.txt", ".tavallcd", "init.sql", "app.service", "release-manifest.json", "package.json", "api.schema.json")

        for eng in ("web-html-a11y", "web-forge-composition", "web-preview-honesty", "deployment-db-manifests", "db-env-naming", "ops-firewall-loopback", "ops-backup-manifest", "secret-literals", "plaintext-tavall-urls", "weak-crypto", "oauth-tls-guards", "shell-injection-eval", "privacy-no-secret-logs", "release-manifest-signing", "dependency-licensing", "api-schema-contract"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        with patch("tavall_lint.rules_web_db_sec_ops.shutil.which", return_value=None):
            self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule | {"engine": "oxlint"})[0])

    def test_06_org_owner_chat_workflow_inference_qa_and_product_rules(self):
        (self.root / "qa_task_board.py").write_text("print('no cli')\n", encoding="utf-8")
        (self.root / "cfg.json").write_text('{"account":"8190e181-0000","provider":"deepai","runtimeMode":"approval-required"}\n', encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/bad.sh").write_text("#!/bin/sh\nset -eu\nmodal run app.py\nscp a.jar host:/opt/\nwhile true; do sleep 5; done\n", encoding="utf-8")
        (self.root / "infra.yaml").write_text("endpoint: https://api.ovh.com/v1\n", encoding="utf-8")
        (self.root / "docs/NOTE.md").write_text("Follow the Architecture Atlas for all design.\n", encoding="utf-8")
        (self.root / ".tavallcd").mkdir()
        (self.root / ".tavallcd/deploy.json").write_text('{"environment":"PRODUCTION","host":"dev-storage"}\n', encoding="utf-8")
        tdir = self.root / "src/test/java/org/tavall"
        tdir.mkdir(parents=True)
        (tdir / "HugeTest.java").write_text("class HugeTest {\n" + "@Test void t() {}\n" * 26 + "}\n", encoding="utf-8")
        (self.root / "worker-session.json").write_text('{"sessionName":"Bad Session"}\n', encoding="utf-8")
        (self.root / "SKILL.md").write_text("# missing frontmatter\n", encoding="utf-8")
        (self.root / "mcp.json").write_text('{"mcpServers":{"a":{"url":"https://mcp.tavall.org"},"b":{"url":"https://mcp.tavall.org"}}}\n', encoding="utf-8")
        (self.root / "inference-benchmarks.json").write_text('{"marginFloor":-0.1}\n', encoding="utf-8")
        (self.root / "worker-checkpoint.json").write_text('{"setBy":"agent","status":"DONE"}\n', encoding="utf-8")
        (self.root / "landing.html").write_text("<p>Join our fake waitlist!</p>\n", encoding="utf-8")
        self.git("add", "qa_task_board.py", "cfg.json", "scripts/ci/bad.sh", "infra.yaml", "docs/NOTE.md", ".tavallcd/deploy.json", "src/test", "worker-session.json", "SKILL.md", "mcp.json", "inference-benchmarks.json", "worker-checkpoint.json", "landing.html")

        for eng in ("delegated-ai-qa", "org-no-old-account", "org-no-modal-runpod-tests", "org-no-ovh-provider", "org-no-atlas-canon", "org-no-hand-copied-jars", "org-no-approval-deepai", "org-no-polling-loops", "org-no-prod-on-dev-storage", "org-test-bloat-guard", "org-worker-session-naming", "workflow-skill-manifest", "workflow-no-dup-mcp", "inference-margin-benchmarks", "qa-task-checkpoint", "product-no-dark-patterns"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_07_authority_drift_snapshot_and_deferred_external_handling(self):
        self.rule["authority"]["revision"] = "a" * 40
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.doc.write_text("# Drifted\n", encoding="utf-8")
        self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule, "Docs: Add recipe")[0])
        self.doc.write_bytes(self.original)
        ext = self.rule | {"engine": "tavall-cloud-runtime", "lifecycle": "binding-external"}
        self.assertEqual(("DEFERRED", ["Caller-owned evidence"]), evaluate(self.root, ext, None))

    def test_08_baseline_debt_ratchet_and_strict_vs_shadow_exit_contracts(self):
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

    def test_09_pack_validation_rejects_duplicate_ids_and_unapproved_blocking(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": []}, "rules": [self.rule, self.rule]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)
        bad = self.rule | {"policyStatus": "proposed", "lifecycle": "binding-ready"}
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": [{"category": 1, "recovery": "individual-source", "policyStatus": "proposed", "rules": [bad["id"]]}]}, "rules": [bad]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "approved policy"):
            load_pack(self.root)

    def test_10_live_85_rule_pack_and_baseline_reconcile_all_216_positions(self):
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
        exec_rules = [r for r in rules if r["lifecycle"] in EXECUTABLE_LIFECYCLES]
        self.assertEqual(85, len(exec_rules))
        self.assertEqual(SUPPORTED, {r["engine"] for r in exec_rules})
        for rule in rules:
            self.assertIsNone(source_problem(live_root, rule), f"authority drift in {rule['id']}")


if __name__ == "__main__":
    unittest.main()
