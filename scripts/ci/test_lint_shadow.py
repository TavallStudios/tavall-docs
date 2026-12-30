from contextlib import redirect_stdout
from datetime import date, datetime, timezone
from hashlib import sha256
from io import StringIO
import json
import os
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
        valid_block = "Changed: Codify format\nDocs: Document routing"
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, valid_block))
        status, findings = evaluate(self.root, self.rule, valid_block + "\nfix: regress")
        self.assertEqual("FINDINGS", status)
        self.assertEqual(1, len(findings))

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
        (self.root / "n.txt").write_text("3\n", encoding="utf-8")
        self.git("add", "n.txt")
        self.commit("untyped regression subject")
        status, findings = evaluate(self.root, range_rule, git_base=base)
        self.assertEqual("FINDINGS", status)
        self.assertEqual(2, len(findings))
        self.assertTrue(any("Conventional Commit" in finding for finding in findings))
        self.assertTrue(any("untyped" in finding for finding in findings))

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
        native = self.rule | {"engine": "docs-integration"}
        source = self.root / "docs/SOURCE.md"
        source.write_text("# Source\n\n[Rules](quality/RULES.md#subject)\n[External](https://example.invalid/)\n", encoding="utf-8")
        self.git("add", "docs/SOURCE.md")
        job = self.root / "job"
        fallback = self.root / "ci-job"
        with patch.dict(os.environ, {"TAVALL_JOB_DIRECTORY": str(job), "TAVALL_CI_EVIDENCE_DIRECTORY": str(fallback)}):
            self.assertEqual(("PASS", []), evaluate(self.root, native))
            self.assertEqual("mode=integration\ntrackedDocs=2\nresult=PASS\n", (job / "docs-validation.txt").read_text(encoding="utf-8"))
            self.assertFalse((fallback / "docs-validation.txt").exists())
            for invalid_doc in ("# Source\n\n[Missing](missing.md)\n", "<<<<<<< ours\ntext\n>>>>>>> theirs\n"):
                source.write_text(invalid_doc, encoding="utf-8")
                self.assertEqual("FINDINGS", evaluate(self.root, native)[0])
        self.git("restore", "--worktree", "docs/SOURCE.md")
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

    def test_atlas_storage_first_requires_marker_on_durable_docs(self):
        design = self.root / "docs/PRODUCT_DESIGN.md"
        design.parent.mkdir(parents=True, exist_ok=True)
        design.write_text("# Product\n\nDesign detail without any Atlas reference.\n", encoding="utf-8")
        (self.root / "docs/README.md").write_text("# Index\n", encoding="utf-8")
        (self.root / "docs/quality").mkdir(parents=True, exist_ok=True)
        (self.root / "docs/quality/INTERNAL.md").write_text("# Internal\n", encoding="utf-8")
        self.git("add", "docs")
        status, findings = evaluate(self.root, self.rule | {"engine": "atlas-storage"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("PRODUCT_DESIGN" in finding for finding in findings))
        design.write_text(
            "# Product\n\nRecorded in Tavall Atlas as 43238458ddfd817bab11f0948874b6e3, chart-product-example.\n",
            encoding="utf-8",
        )
        self.git("add", "docs")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "atlas-storage"}))
        design.write_text("# Product\n\nRecorded in Tavall Account Storage (atlas.tavall.org / Account Files).\n", encoding="utf-8")
        self.git("add", "docs")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "atlas-storage"}))

    def test_03_ci_tavallci_exact_source_arch_suspension_tavallai_and_gradle(self):
        (self.root / ".tavallci/scripts").mkdir(parents=True)
        (self.root / ".tavallci/scripts/ok.sh").write_text("#!/bin/sh\nset -eu\nexit 0\n", encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/verify").write_text("#!/bin/sh\nset -eu\necho $TAVALL_CI_EXPECTED_HEAD\n", encoding="utf-8")
        ci = self.root / ".tavallci/ci.yaml"
        ci.write_text("version: 2\nsource:\n  repository: o/r\n  provider: github\nrequiredChecks:\n  - q\nchecks:\n  q:\n    executor: shell\n    script: .tavallci/scripts/ok.sh\n", encoding="utf-8")
        (self.root / ".tavallai/threads/refs").mkdir(parents=True)
        (self.root / ".tavallai/threads/refs/thread-1.json").write_text(json.dumps({
            "threadId": "thread-1", "provider": "claude-code",
            "associatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "runs": [],
        }), encoding="utf-8")
        fresh = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        (self.root / ".tavallai/threads/index.json").write_text(json.dumps({
            "threads": [{"id": "thread-1", "provider": "claude-code", "observedAt": fresh, "ref": "threads/refs/thread-1.json"}],
        }), encoding="utf-8")
        (self.root / ".tavallai/runs").mkdir(parents=True)
        (self.root / ".tavallai/runs/active.json").write_text(json.dumps({"activeRun": None}), encoding="utf-8")
        (self.root / ".tavallai/refs").mkdir(parents=True)
        (self.root / ".tavallai/refs/cloud.json").write_text(json.dumps({"workspace": "logical-workspace-id"}), encoding="utf-8")
        (self.root / ".tavallai/tavallai.json").write_text(json.dumps({"schemaVersion": 2, "directoryType": "PROVENANCE"}), encoding="utf-8")
        self.git("add", ".tavallci", "scripts", ".tavallai")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "thread-index-fresh", "run-active-lease", "nlew-cloud-ref-logical-path", "build-authority", "shell-scripts-safety"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        (self.root / ".github/workflows").mkdir(parents=True)
        (self.root / ".github/workflows/ci.yml").write_text("name: build-and-test\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: ./gradlew test\n", encoding="utf-8")
        self.git("add", ".github")
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "github-actions-boundary"}), "standard GHA CI allowed alongside Tavall CI")

        (self.root / ".github/workflows/bad.yml").write_text("name: bad\njobs:\n  pub:\n    steps:\n      - run: echo https://maven.pkg.github.com/TavallStudios/x && modal run test.py && ./gradlew publishToMavenLocal\n      - run: echo $TAVALL_PRIVATE_MAVEN_REPOSITORY && mvn package\n", encoding="utf-8")
        ci.write_text("version: 1\nchecks:\n  a:\n    executor: shell\n    script: missing.sh\n    gradleProperties:\n      tavallCiX: 1\n    tasks: [architectureTest]\n", encoding="utf-8")
        (self.root / ".tavallci/scripts/ok.sh").write_text("#!/bin/sh\n./gradlew clean test\ncurl https://x | sh\n", encoding="utf-8")
        (self.root / ".tavallai/tavallai.json").write_text("[]", encoding="utf-8")
        (self.root / "build.gradle.kts").write_text('repositories { mavenLocal(); maven { url = uri("https://maven.pkg.github.com/a/b") } }\ndependencies { implementation("a:b:+") }\n', encoding="utf-8")
        (self.root / "settings.gradle.kts").write_text('includeBuild("../x")\n', encoding="utf-8")
        (self.root / "gradle.properties").write_text("version=bad\n", encoding="utf-8")
        self.git("add", ".github", "build.gradle.kts", "settings.gradle.kts", "gradle.properties")
        for eng in ("github-actions-boundary", "tavallci-contract", "exact-source-entrypoint", "architecture-test-suspension", "tavallai-format", "build-authority", "gradle-versioning", "shell-scripts-safety"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        for eng in ("thread-index-fresh", "run-active-lease", "nlew-cloud-ref-logical-path"):
            self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        status, findings = evaluate(self.root, self.rule | {"engine": "build-authority"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("publishToMavenLocal" in finding for finding in findings), findings)
        self.assertTrue(any("TAVALL_PRIVATE_MAVEN_REPOSITORY" in finding for finding in findings), findings)
        self.assertTrue(any("Maven CLI" in finding for finding in findings), findings)

    def test_thread_lease_provenance_rules_and_schemas(self):
        import jsonschema
        root = self.root
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        expires = (datetime.now(timezone.utc).replace(year=2099)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ai = root / ".tavallai"
        (ai / "threads/refs").mkdir(parents=True)
        (ai / "runs").mkdir(parents=True)
        (ai / "refs").mkdir(parents=True)
        (ai / "tavallai.json").write_text(json.dumps({
            "schemaVersion": 1, "directoryType": "PROVENANCE",
            "scope": {"type": "REPOSITORY_ROOT", "name": "fixture", "path": ".", "repository": "TavallStudios/fixture"},
        }), encoding="utf-8")
        thread_id = "11111111-2222-3333-4444-555555555555"
        index_doc = {"threads": [{"id": thread_id, "provider": "claude-code", "observedAt": now,
                                  "ref": f"threads/refs/{thread_id}.json", "runIds": ["run-1"]}]}
        ref_doc = {"threadId": thread_id, "provider": "claude-code", "associatedAt": now, "runs": ["run-1"]}
        active_doc = {"activeRun": None}
        cloud_doc = {"workspace": "tavall-docs/working/thread-leases"}
        pr_doc = {"prType": "FEATURE", "state": "ACTIVE", "thread": f"claude-code:{thread_id}"}
        (ai / "threads/index.json").write_text(json.dumps(index_doc), encoding="utf-8")
        (ai / f"threads/refs/{thread_id}.json").write_text(json.dumps(ref_doc), encoding="utf-8")
        (ai / "runs/active.json").write_text(json.dumps(active_doc), encoding="utf-8")
        (ai / "refs/cloud.json").write_text(json.dumps(cloud_doc), encoding="utf-8")
        (root / "pr-metadata.json").write_text(json.dumps(pr_doc), encoding="utf-8")
        self.git("add", ".tavallai", "pr-metadata.json")
        self.commit(f"Changed: Add provenance fixture\n\nThread: claude-code:{thread_id}")
        engines = {
            "thread-index-fresh": "provenance.thread-index-fresh",
            "run-active-lease": "provenance.run-active-lease",
            "nlew-cloud-ref-logical-path": "ops.nlew-cloud-ref-logical-path",
            "pr-thread-field": "provenance.pr-thread-field",
        }
        for eng in engines:
            self.assertEqual(("PASS", []), evaluate(root, self.rule | {"engine": eng}), eng)

        # Positive schema fixtures.
        schemas = repository_root() / "docs/schemas"
        jsonschema.validate(index_doc, json.loads((schemas / "tavallai-thread-index.schema.json").read_text(encoding="utf-8")))
        jsonschema.validate(ref_doc, json.loads((schemas / "tavallai-thread-ref.schema.json").read_text(encoding="utf-8")))
        run_doc = {
            "runId": "run-1", "status": "ACTIVE", "threadId": thread_id, "provider": "claude-code",
            "startedAt": now, "heartbeatAt": now, "expiresAt": expires,
            "git": {"branch": "working/test"}, "scope": {"type": "REPOSITORY_ROOT", "path": "."}, "files": ["a.txt"],
        }
        jsonschema.validate({"activeRun": run_doc}, json.loads((schemas / "tavallai-run-active.schema.json").read_text(encoding="utf-8")))
        lease_doc = {
            "schemaVersion": 1, "leaseId": "lease-1", "repo": "tavall-docs", "branch": "working/test",
            "worktreePath": "/srv/dev-storage/workspaces/.worktrees/tavall-docs/test",
            "threadId": thread_id, "provider": "claude-code", "principal": f"claude-code:{thread_id}",
            "files": ["a.txt"], "acquiredAt": now, "heartbeatAt": now, "expiresAt": expires, "state": "ACTIVE",
        }
        lease_schema = json.loads((schemas / "tavallai-lease.schema.json").read_text(encoding="utf-8"))
        jsonschema.validate(lease_doc, lease_schema)
        for bad in (dict(lease_doc, provider="Codex Desktop"), dict(lease_doc, state="RUNNING"),
                    {k: v for k, v in lease_doc.items() if k != "expiresAt"}):
            with self.assertRaises(jsonschema.ValidationError):
                jsonschema.validate(bad, lease_schema)
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate({"threads": [{"id": "t", "provider": "Codex", "observedAt": now, "ref": "r"}]},
                                json.loads((schemas / "tavallai-thread-index.schema.json").read_text(encoding="utf-8")))
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate({"activeRun": {k: v for k, v in run_doc.items() if k != "heartbeatAt"}},
                                json.loads((schemas / "tavallai-run-active.schema.json").read_text(encoding="utf-8")))

        # Negative fixtures.
        (ai / "threads/index.json").write_text(json.dumps({"threads": [
            {"id": thread_id, "provider": "Codex Desktop", "observedAt": "2026-10-03T00:00:00Z", "ref": f"threads/refs/{thread_id}.json"},
        ]}), encoding="utf-8")
        (ai / "runs/active.json").write_text(json.dumps({"activeRun": {
            "runId": "run-old", "status": "ACTIVE", "threadId": thread_id, "provider": "claude-code",
            "startedAt": "2026-10-03T10:34:34Z", "git": {"branch": "working/test"}, "scope": {"type": "REPOSITORY_ROOT"},
        }}), encoding="utf-8")
        (ai / "refs/cloud.json").write_text(json.dumps({"workspace": "/srv/dev-storage/workspaces/tavall-docs/repo_root"}), encoding="utf-8")
        (root / "pr-metadata.json").write_text(json.dumps({"prType": "FEATURE", "state": "ACTIVE"}), encoding="utf-8")
        self.git("add", ".tavallai", "pr-metadata.json")
        self.commit("Changed: Break provenance fixture")
        for eng in engines:
            status, findings = evaluate(root, self.rule | {"engine": eng})
            self.assertEqual("FINDINGS", status, eng)
            self.assertTrue(findings, eng)
        self.assertTrue(any("canonical provider enum" in f for f in evaluate(root, self.rule | {"engine": "thread-index-fresh"})[1]))
        self.assertTrue(any("stale" in f for f in evaluate(root, self.rule | {"engine": "thread-index-fresh"})[1]))
        self.assertTrue(any("no heartbeat/expiry" in f for f in evaluate(root, self.rule | {"engine": "run-active-lease"})[1]))
        self.assertTrue(any("host path" in f for f in evaluate(root, self.rule | {"engine": "nlew-cloud-ref-logical-path"})[1]))
        self.assertTrue(any("missing required 'thread'" in f for f in evaluate(root, self.rule | {"engine": "pr-thread-field"})[1]))

        # Missing or unreadable data reports INCOMPLETE, never PASS.
        (ai / "threads/index.json").unlink()
        self.assertEqual("INCOMPLETE", evaluate(root, self.rule | {"engine": "thread-index-fresh"})[0])
        (ai / "runs/active.json").write_text("{not json", encoding="utf-8")
        self.assertEqual("INCOMPLETE", evaluate(root, self.rule | {"engine": "run-active-lease"})[0])
        (ai / "refs/cloud.json").write_text("[]", encoding="utf-8")
        self.assertEqual("INCOMPLETE", evaluate(root, self.rule | {"engine": "nlew-cloud-ref-logical-path"})[0])

    def test_04_all_tree_sitter_java_ast_and_subbullet_rules(self):
        clean_dir = self.root / "demo/src/main/java/org/tavall"
        clean_dir.mkdir(parents=True)
        (clean_dir / "OrderService.java").write_text(
            "package org.tavall;\npublic interface IOrderService { String resolveOrder(String id); }\n"
            "public final class OrderService implements IOrderService {\n"
            "  private static final String DEFAULT_MODE = \"LIVE\";\n"
            "  public String resolveOrder(String orderId) { String normalized = orderId.trim(); return normalized; }\n}\n",
            encoding="utf-8",
        )
        self.git("add", "demo")
        for eng in ("java-no-repository-store", "java-no-manager-junk-util", "java-no-non-static-inner", "java-no-empty-marker", "java-no-var-locals", "java-no-numbered-vars", "java-no-vague-methods", "java-no-forwarding-methods", "java-no-mutable-static", "java-no-app-mutable-maps", "java-no-static-locator", "java-no-managed-ctor-di", "java-registry-singleton", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-native-interop", "java-cache-boundaries", "java-file-state-atomicity", "java-no-retired-packages", "java-no-swallowed-exceptions", "java-no-thread-sleep", "java-no-localhost-ipc", "java-no-sql-concat", "java-no-second-dispatcher", "java-public-mutable-fields", "java-constant-casing", "java-boolean-prefix", "java-redundant-const-alias", "java-class-role-purity", "java-platform-neutral-no-mc", "java-registry-no-null-put", "java-logging-canonical", "java-interrupt-restoration"):
            self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": eng}), eng)

        jdir = self.root / "tavall-filesystem-cli-cache/src/main/java/org/tavall"
        jdir.mkdir(parents=True)
        (jdir / "Routes.java").write_text('class Routes { public static String A = "/a//b"; public static final String B = "/a//b"; }\n', encoding="utf-8")
        (jdir / "BadRepository.java").write_text(
            'import org.opencv.core.Mat;\nimport io.lettuce.core.RedisClient;\nimport sun.misc.Unsafe;\nimport org.bukkit.Bukkit;\nimport org.tavall.legacy.Old;\n'
            'interface EmptyMarker {}\n'
            '@Entity @RestController @ProvidedDependency\n'
            'public class BadRepository extends CustomEnum implements DependencyAccess, CLICommand, IDependencyFactory<Map> {\n'
            '  static int counter = 0;\n  public String openField;\n  private static final String badConst = "x";\n  static IMyRegistry REG;\n'
            '  private final HashMap<String, String> cache = new HashMap<>();\n'
            '  class Inner {}\n'
            '  public BadRepository(IOrderService svc) {}\n'
            '  public static BadRepository getInstance() { return null; }\n'
            '  public static BadRepository valueOf(String s) { return null; }\n'
            '  public boolean getEnabled() { return "a".equalsIgnoreCase("a"); }\n'
            '  public String fetch(String id) { return delegate.fetch(id); }\n'
            '  public native void rawJni();\n'
            '  @RequestMapping(method="GET") @GetMapping("/x") void doThing() {\n'
            '    var tmp1 = DEFAULT_MODE; EntityManager em = null; em.flush();\n'
            '    new ProcessBuilder("ffmpeg"); new ProcessBuilder("tavall"); System.exit(1);\n'
            '    DriverManager.getConnection("x"); RedisClient.create("r"); new Thread(() -> {}); e.printStackTrace();\n'
            '    Caffeine.newBuilder(); new ObjectOutputStream(null); executeAtomic(() -> AsyncTask.runAsync(() -> {}));\n'
            '    try { Thread.sleep(1); } catch (InterruptedException ie) {} catch (Exception ex) {}\n'
            '    String u = "http://localhost:8080/x"; createNativeQuery("SELECT " + id);\n'
            '    new ScheduledThreadPoolExecutor(1); reg.register(null, 1); java.util.logging.Logger.getLogger("x"); e.getStackTrace();\n'
            '  }\n}\n',
            encoding="utf-8",
        )
        (jdir / "BadManager.java").write_text("class BadManager {}\n", encoding="utf-8")
        (jdir / "BadBuilder.java").write_text("import java.sql.Connection;\nimport java.net.http.HttpClient;\nclass BadBuilder implements Runnable {}\n", encoding="utf-8")
        (jdir / "BadDataHandler.java").write_text("class BadDataHandler { Object f() { try { return 1; } catch (Exception e) { return List.of(); } } }\n", encoding="utf-8")
        (jdir / "SecConfig.java").write_text("class SecConfig { void c(HttpSecurity http) { http.csrf().disable(); } }\n", encoding="utf-8")
        ndir = self.root / "tavall-networking/src/main/java/org/tavall"
        ndir.mkdir(parents=True)
        (clean_dir / "BadDomainService.java").write_text('class BadDomainService { String u = "http://localhost:8080/x"; void f() { java.util.logging.Logger.getLogger("x"); } }\n', encoding="utf-8")
        (ndir / "Net.java").write_text("import org.bukkit.Bukkit;\nclass Net {}\n", encoding="utf-8")
        tdir = self.root / "demo/src/test/java/org/tavall"
        tdir.mkdir(parents=True)
        (tdir / "BadSubjectSpec.java").write_text("import com.tngtech.archunit.core.domain.JavaClasses;\nclass BadSubjectSpec { @Test @Disabled void x() { mock(BadSubjectSpec.class); f.setAccessible(true); } }\n", encoding="utf-8")
        self.git("add", "tavall-filesystem-cli-cache", "tavall-networking", "demo")

        for eng in ("java-no-repository-store", "java-no-manager-junk-util", "java-no-non-static-inner", "java-no-empty-marker", "java-no-var-locals", "java-no-numbered-vars", "java-no-vague-methods", "java-no-forwarding-methods", "java-no-mutable-static", "java-no-app-mutable-maps", "java-no-static-locator", "java-no-managed-ctor-di", "java-tidi-provided-dep", "java-custom-enum", "java-registry-singleton", "java-cli-contract", "java-routes", "java-vendor-boundaries", "java-vendor-imports", "java-db-logging", "java-redis-fs-boundaries", "java-concurrency", "java-networking-boundaries", "java-test-hygiene", "java-native-interop", "java-cache-boundaries", "java-file-state-atomicity", "java-db-postcommit", "java-no-retired-packages", "java-no-swallowed-exceptions", "java-no-thread-sleep", "java-no-localhost-ipc", "java-no-sql-concat", "java-no-second-dispatcher", "java-entity-contract", "java-public-mutable-fields", "java-constant-casing", "java-boolean-prefix", "java-redundant-const-alias", "java-class-role-purity", "java-builder-no-auth-io", "java-custom-enum-exact-case", "java-platform-neutral-no-mc", "java-http-typed-method", "java-db-no-swallow-empty", "java-registry-no-null-put", "java-logging-canonical", "java-interrupt-restoration", "web-no-csrf-disabled", "web-no-stacktrace-response"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_05_factory_linters_web_db_security_crypto_and_ops_rules(self):
        (self.root / "web-demo").mkdir()
        (self.root / "web-demo/page.html").write_text('<!DOCTYPE html><html><link href="https://fonts.googleapis.com/css?family=X"><body><img src="a.png"><a href="/admin">A</a>10.0.0.5</body></html>\n', encoding="utf-8")
        (self.root / "web-demo/style.css").write_text("@keyframes a { from {opacity:0} }\n.x { font-size: 8px; }\n", encoding="utf-8")
        (self.root / "web-demo/app.js").write_text('debugger; try { x(); } catch (e) {} eval("1+1"); const u = "http://api.tavall.org";\n', encoding="utf-8")
        (self.root / "web-demo/sec.py").write_text('import hashlib, subprocess, os\nhashlib.md5(b"x")\nsubprocess.run("ls", shell=True)\nverify=False\nlogger.info(f"Bearer {token}")\nP="/home/ubuntu/.claude"\nU="https://admin:supersecret@db.internal"\n', encoding="utf-8")
        (self.root / "docs/BAD_SVG.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1" role="img"><title>T</title><desc>D</desc><linearGradient/></svg>', encoding="utf-8")
        (self.root / "docs/BAD_MD.md").write_text("# T\n\n[empty]()\n", encoding="utf-8")
        (self.root / "bad.yaml").write_text("a: 1\na: 2\n", encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/bad_sc.sh").write_text("#!/bin/sh\nset -eu\ngit config --global user.name x\nif [ $x == 1 ]; then\n", encoding="utf-8")
        (self.root / "leak.txt").write_text("-----BEGIN RSA PRIVATE KEY-----\n", encoding="utf-8")  # lint:allow-secret-fixture
        (self.root / ".tavallcd").mkdir()
        (self.root / ".tavallcd/deployment.json").write_text("{}", encoding="utf-8")
        (self.root / ".tavallcd/backup-2026.json").write_text("{}", encoding="utf-8")
        (self.root / "init.sql").write_text("CREATE DATABASE badname;\nCREATE ROLE app SUPERUSER;\n", encoding="utf-8")
        (self.root / "app.service").write_text("[Service]\nUser=root\nExecStart=redis 0.0.0.0:6379\n", encoding="utf-8")
        (self.root / "release-manifest.json").write_text("{}", encoding="utf-8")
        (self.root / "package.json").write_text('{"dependencies":{"x":"*"}}\n', encoding="utf-8")
        (self.root / "api.schema.json").write_text("{}\n", encoding="utf-8")
        (self.root / "bad.receipt.json").write_text("{}\n", encoding="utf-8")
        (self.root / "decision-1.json").write_text("{}\n", encoding="utf-8")
        (self.root / "pr-metadata.json").write_text("{}\n", encoding="utf-8")
        (self.root / "support-policy.json").write_text('{"aiAnswerMarksResolved":true}\n', encoding="utf-8")
        (self.root / "a2a-contract.json").write_text("{}\n", encoding="utf-8")
        (self.root / "web.service").write_text("[Service]\nEnvironment=TAVALL_WEB_OPS_CONTROL_SECRET=live-value-123\nEnvironment=TAVALL_API_TOKEN=${TOKEN}\n", encoding="utf-8")
        self.git("add", "web.service", "web-demo", "docs", "bad.yaml", "scripts/ci/bad_sc.sh", "leak.txt", ".tavallcd", "init.sql", "app.service", "release-manifest.json", "package.json", "api.schema.json", "bad.receipt.json", "decision-1.json", "pr-metadata.json", "support-policy.json", "a2a-contract.json")

        for eng in ("oxlint", "ast-grep-polyglot", "ruff-python", "shellcheck", "yamllint", "markdownlint-docs", "web-html-a11y", "web-forge-composition", "web-preview-honesty", "web-no-private-ips", "web-no-external-font-cdn", "web-css-a11y", "docs-svg-stable-ids", "deployment-db-manifests", "db-env-naming", "ops-firewall-loopback", "ops-backup-manifest", "secret-literals", "secret-env-plaintext", "plaintext-tavall-urls", "weak-crypto", "oauth-tls-guards", "shell-injection-eval", "privacy-no-secret-logs", "release-manifest-signing", "dependency-licensing", "api-schema-contract", "ci-verification-receipts", "docs-decisions-choices", "ai-provider-account-quota", "git-pr-metadata", "support-policy-contract", "a2a-contract-auth", "ci-no-global-git-config", "security-no-creds-in-urls"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": "jdeps-jars"})[0])
        with patch("tavall_lint.wrappers.base.resolve_tool_binary", return_value=None):
            self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule | {"engine": "oxlint"})[0])

    def test_06_org_owner_chat_workflow_inference_qa_and_product_rules(self):
        (self.root / "qa_task_board.py").write_text("print('no cli')\n", encoding="utf-8")
        (self.root / "cfg.json").write_text('{"account":"8190e181-0000","provider":"deepai","runtimeMode":"approval-required"}\n', encoding="utf-8")
        (self.root / "scripts/ci").mkdir(parents=True)
        (self.root / "scripts/ci/bad.sh").write_text("#!/bin/sh\nset -eu\nmodal run app.py\nscp a.jar host:/opt/\nwhile true; do sleep 5; done\ntimeout 3000 ./gradlew test\n", encoding="utf-8")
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

        for eng in ("delegated-ai-qa", "org-no-old-account", "org-no-modal-runpod-tests", "org-no-ovh-provider", "org-no-atlas-canon", "org-no-hand-copied-jars", "org-no-approval-deepai", "org-no-polling-loops", "org-ci-checkin-5min", "org-no-prod-on-dev-storage", "org-worker-session-naming", "workflow-skill-manifest", "workflow-no-dup-mcp", "inference-margin-benchmarks", "qa-task-checkpoint", "product-no-dark-patterns"):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_07_pack2_notion_backup_and_50_subbullet_rules_positive_and_negative(self):
        # Authority drift & snapshot guard
        self.rule["authority"]["revision"] = "a" * 40
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        self.doc.write_text("# Drifted\n", encoding="utf-8")
        self.assertEqual("INCOMPLETE", evaluate(self.root, self.rule, "Docs: Add recipe")[0])
        self.doc.write_bytes(self.original)

        # Clean docs pass Notion-sole-authority & docs rules
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule | {"engine": "docs-notion-sole-authority"}))

        # Violating fixtures for all 51 Pack 2 engines
        (self.root / "docs/BAD_FINAL_DRAFT_FINAL.md").write_text("GitHub is the sole documentation authority over Notion.\n\n" + ("word " * 320) + "\n", encoding="utf-8")
        (self.root / "docs/X_PROGRESSION.md").write_text("# X\n\nStatus: DEPLOYED\n", encoding="utf-8")
        (self.root / "docs/X_DESIGN.md").write_text("# X\n\nDocumentation Update State\n", encoding="utf-8")
        (self.root / "docs/quality/DOCUMENT_ROUTING.yml").write_text("matching:\n  mode: exact_whole_term_or_phrase\nroutes:\n  - id: r1\n    signals:\n      - foo\n    documents:\n      - docs/quality/MISSING_TARGET.md\n", encoding="utf-8")
        (self.root / ".tavallai").mkdir(exist_ok=True)
        (self.root / ".tavallai/tavallai.json").write_text('{"observedAt":"yesterday"}\n', encoding="utf-8")
        (self.root / "scripts").mkdir(exist_ok=True)
        (self.root / "scripts/docs-sync.sh").write_text("#!/bin/sh\nset -eu\ntavall service deploy apply\nchmod 777 a.key\niptables -F\nfind /srv/artifacts -mtime +7 -delete\ngit push --force origin main\n", encoding="utf-8")
        (self.root / "demo-system").mkdir()
        (self.root / "demo-system/README.md").write_text("# D\nPrimary type: FEATURE\n", encoding="utf-8")
        jdir = self.root / "commerce/src/main/java/org/tavall/core/utils"
        jdir.mkdir(parents=True)
        (jdir / "OrderCaller.java").write_text(
            "package org.tavall.core.utils;\npublic class OrderCaller { void run() { new OrderService(); } }\n",
            encoding="utf-8",
        )
        (jdir / "AuthWebhookServiceFactory.java").write_text(
            "package org.tavall.core.utils;\nimport java.util.*;\n"
            "public class AuthWebhookServiceFactory {\n"
            "  private List rawList;\n"
            "  enum BadEnum { A; int mutable = 1; }\n"
            "  public HashMap<String, String> getData(int a, int b, int c, int d, int e, int f, int g, int h) {\n"
            "    repo.save(x); Class.forName(\"X\"); a.getB().getC().getD().getE();\n"
            "    fut.orTimeout(5000, TimeUnit.MILLISECONDS); fut.exceptionally(err -> null);\n"
            "    System.out.println(\"hi\"); req.getHeader(\"X-Forwarded-Host\");\n"
            "    email.endsWith(\"@x.com\"); String r = \"redirect:\" + request.getParameter(\"next\");\n"
            "    String jwtSecret = \"supersecretjwtkey12345\";\n"
            "    return null;\n"
            "  }\n" + ("// pad\n" * 805) + "}\n",
            encoding="utf-8",
        )
        (self.root / "docker-compose.yml").write_text("services:\n  db:\n    image: postgres:latest\n    ports:\n      - '0.0.0.0:5432:5432'\n", encoding="utf-8")
        (self.root / "ca.key").write_text("k\n", encoding="utf-8")
        (self.root / "application-prod.yml").write_text("spring:\n  jpa:\n    hibernate:\n      ddl-auto: update\ndynamicClientRegistration: true\nallowPromptTraining: true\n", encoding="utf-8")
        (self.root / "svc.service").write_text("[Service]\nRestart=always\n", encoding="utf-8")
        (self.root / "front.js").write_text("el.innerHTML = x;\n", encoding="utf-8")
        (self.root / "prompt_builder.py").write_text("context.put('apiKey', apiKey)\n# chatgpt-browser-bridge\n", encoding="utf-8")
        (self.root / "browser_cfg.json").write_text('{"userDataDir":"/tmp/chrome"}\n', encoding="utf-8")
        (self.root / "attribution.json").write_text('{"agentRole":"anonymous"}\n', encoding="utf-8")
        (self.root / "orchestrator.json").write_text('{"maxConcurrentOpusOrchestrators":3}\n', encoding="utf-8")
        (self.root / "worker_monitor.json").write_text('{"unattendedSilenceMinutes":120}\n', encoding="utf-8")
        (self.root / "workflow.json").write_text('{"id":"w","version":"1","autoPublish":true,"cmd":"git clone x"}\n', encoding="utf-8")
        (self.root / "inference-cfg.json").write_text('{"degradeSelectedTokPerSec":true,"deployReady":true,"confidenceBound":0.8}\n', encoding="utf-8")
        self.git("add", ".")

        for eng in (
            "docs-notion-sole-authority", "docs-no-double-lifecycle", "docs-no-walls-of-text",
            "docs-progression-evidence", "docs-update-state-collapsed", "docs-routing-coverage",
            "machine-json-utc-ts", "docs-worker-no-prod-deploy", "java-no-generic-core-utils",
            "java-no-wildcard-imports", "java-no-god-class", "java-no-excessive-params",
            "java-no-reflection-bypass", "java-no-inline-new-managed", "java-no-decorative-factory",
            "java-no-nested-getters", "java-no-magic-timeouts", "java-no-raw-collections",
            "java-no-mutable-col-return", "java-no-hidden-init-getter", "java-no-silent-async-swallow",
            "java-no-system-out", "java-no-mutable-enum", "module-suffix-matches-type",
            "ops-no-public-internal-ports", "ops-no-world-readable-secrets", "ops-no-ca-key-bundle",
            "ops-no-iptables-flush", "ops-no-startup-auto-migration", "ops-no-restart-loop",
            "ops-no-forwarded-host", "ops-no-docker-latest", "ops-no-age-only-gc",
            "security-no-jwt-hmac-literal", "security-no-auth-by-email", "security-no-dcr-enabled",
            "security-no-open-redirect", "security-no-unsafe-dom", "security-no-creds-in-prompt",
            "security-no-silent-training", "commerce-webhook-integrity", "browser-no-chatgpt-bridge",
            "browser-no-shared-profile", "ai-attribution-contract", "ai-orchestrator-bounds",
            "ai-worker-timeout-bounds", "workflow-no-implicit-spend", "workflow-no-runtime-git",
            "inference-no-speed-degrade", "inference-deploy-ready-gate", "git-no-force-push-main",
        ):
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        # Pack 3: Tavall Module Architecture, Third-Party Wrapper Boundaries, Wrapped GH CLI, and Deep Code Architecture (31 engines)
        (self.root / "settings.gradle.kts").write_text('include(":mod-api")\ninclude(":mod-runtime")\ninclude(":mod-test-suite")\ninclude(":mod-tools")\ninclude(":prod-web-frontend")\n', encoding="utf-8")
        for sub, body in (
            ("mod-api/MODULE_TYPE", "LIBRARY\n"),
            ("mod-api/README.md", "# mod-api\n"),
            ("mod-api/build.gradle.kts", 'dependencies { implementation(project(":mod-runtime")); implementation(project(":mod-test-suite")) }\n'),
            ("mod-runtime/build.gradle.kts", 'dependencies { implementation(project(":mod-api")) }\n'),
            ("mod-test-suite/build.gradle.kts", 'dependencies {}\n'),
            ("mod-tools/src/main/java/org/tavall/tools/MediaTools.java", "package org.tavall.tools;\nimport org.bytedeco.opencv.opencv_core.Mat;\npublic class MediaTools {}\n"),
            ("prod-web-frontend/src/main/java/org/tavall/prod/AuthFront.java", "package org.tavall.prod;\nimport com.stripe.Stripe;\npublic class AuthFront {}\n"),
            ("app/src/main/java/org/tavall/app/LifecycleHub.java", "package org.tavall.app;\nimport java.util.concurrent.ConcurrentHashMap;\npublic class LifecycleHub {\n  private final ConcurrentHashMap<String, MyFeature> map = new ConcurrentHashMap<>();\n  private DependencyAccess<A, B, C, D, E> da;\n  private IDependencyMap rawMap;\n  void exec() { new ProcessBuilder(\"gh\", \"pr\", \"list\"); System.getenv(\"GH_TOKEN\"); }\n  void huge() {\n" + "    int x = 1;\n" * 125 + "  }\n}\n"),
            ("app/src/main/java/org/tavall/app/BadBuilder.java", "package org.tavall.app;\npublic class BadBuilder { private DependencyAccess<A> da; }\n"),
            ("app/src/main/java/org/tavall/app/BadRouter.java", "package org.tavall.app;\npublic class BadRouter { private EntityManager em; }\n"),
            ("app/src/main/java/org/tavall/app/BadRequest.java", "package org.tavall.app;\npublic class BadRequest { public void setName(String n) {} }\n"),
            ("app/src/main/java/org/tavall/app/BadFormatter.java", "package org.tavall.app;\npublic class BadFormatter { void fmt() { Files.write(p, b); } }\n"),
            ("app/src/main/java/org/tavall/app/BadUtils.java", "package org.tavall.app;\npublic class BadUtils { private DependencyAccess<A> da; }\n"),
            ("app/src/main/java/org/tavall/app/BadCommand.java", "package org.tavall.app;\npublic class BadCommand { void run(String[] a) { System.exit(1); } }\n"),
            ("app/src/main/java/org/tavall/app/UserDao.java", "package org.tavall.app;\npublic class UserDao {}\n"),
            ("app/src/main/java/org/tavall/app/BadConsumer.java", "package org.tavall.app;\nimport jakarta.persistence.EntityManager;\npublic class BadConsumer {\n  private static IPlayerService players;\n  void run() { IPlayerService svc = FooRegistry.getInstance(); var deps = getInstance(); playerRegistry.put(\"k\", v); playerRegistry.getBackingMap(); EntityManager em; }\n}\n"),
            ("app/src/main/java/org/tavall/app/BadThreads.java", "package org.tavall.app;\npublic class BadThreads {\n  void run() { Thread.ofVirtual().start(task); Executors.newVirtualThreadPerTaskExecutor(); }\n}\n"),
            ("app/src/main/java/org/tavall/app/util/BadUtil.java", "package org.tavall.app.util;\nimport org.bukkit.entity.Player;\npublic class BadUtil { public static void send(Player p) {} }\n"),
            ("app/src/main/java/org/tavall/app/BadAccessor.java", "package org.tavall.app;\npublic class BadAccessor {\n  public String getPlayerData(String id) { cache.put(id, data); return data; }\n}\n"),
            ("app/src/main/java/org/tavall/app/BadKeys.java", "package org.tavall.app;\npublic class BadKeys {\n  void check(Player p) { permissionHandler.has(p, \"punishment.ban\"); }\n}\n"),
            ("app/src/main/java/org/tavall/app/GoodConsumer.java", "package org.tavall.app;\npublic class GoodConsumer {\n  private final DependencyAccess<IPlayerService> players;\n  GoodConsumer(DependencyAccess<IPlayerService> players) { this.players = players; }\n  IPlayerService lookup(String id) { return players.get(); }\n}\n"),
            ("app/src/test/java/org/tavall/app/OverMockedTest.java", "package org.tavall.app;\nclass OverMockedTest {\n" + "  @Mock Object m;\n" * 8 + "}\n"),
            ("scripts/legacy_gh.sh", "#!/bin/sh\nset -eu\n/usr/local/bin/tavall-cloud-github-operation run\n"),
        ):
            fp = self.root / sub
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(body, encoding="utf-8")
        self.git("add", ".")
        for eng in (
            "module-canonical-primary-type", "module-six-identity-axes", "module-subproject-tavallci",
            "module-no-cyclic-gradle", "module-dependency-direction", "module-no-handmade-lifecycle-map",
            "module-web-frontend-boundary", "module-no-vendor-dumping-ground",
            "thirdparty-all-tools-wrapped", "thirdparty-no-vendor-env-vars", "ci-wrapped-gh-no-legacy-op",
            "java-di-max-four-deps", "java-di-no-direct-dep-map", "java-builder-no-di-container",
            "java-router-no-persistence", "java-request-result-immutable", "java-formatter-viewer-readonly",
            "java-utility-pure-final", "java-cli-uses-tavall-cli", "java-method-max-length",
            "java-entity-no-dao-evasion", "java-consumer-no-static-lookup",
            "java-consumer-no-raw-registry-cache", "java-consumer-no-persistence-bypass",
            "java-di-no-access-local-capture", "java-concurrency-no-thread-factory",
            "java-package-no-vague-segments", "java-util-no-platform-imports",
            "java-no-hidden-side-effect-accessor", "java-no-raw-string-keys",
        ):
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("FINDINGS", status, eng)
            for finding in findings:
                self.assertNotIn("docs/quality/", finding, eng)
                self.assertNotRegex(finding, r"(?:MODULE_SEPARATION|MODULE_TYPES|BUILDERS|ROUTERS_AND_DELEGATION|THIRD_PARTY_TOOL_BOUNDARIES|DEPENDENCY_INJECTION_AND_ORCHESTRATION|UTILITIES|CLI_FRAMEWORK|METHODS|ENTITY_PERSISTENCE|TESTING_AND_GIT)\.md", eng)

        cycle_status, cycle_findings = evaluate(self.root, self.rule | {"engine": "module-no-cyclic-gradle"})
        self.assertEqual("FINDINGS", cycle_status)
        self.assertTrue(any(f.startswith("mod-runtime/build.gradle.kts:1:") and "remove this edge" in f for f in cycle_findings))
        direction_status, direction_findings = evaluate(self.root, self.rule | {"engine": "module-dependency-direction"})
        self.assertEqual("FINDINGS", direction_status)
        self.assertTrue(any(f.startswith("mod-api/build.gradle.kts:1:") and "remove this dependency" in f for f in direction_findings))
        builder_status, builder_findings = evaluate(self.root, self.rule | {"engine": "java-builder-no-di-container"})
        self.assertEqual("FINDINGS", builder_status)
        self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/BadBuilder.java:2:") and "remove dependency injection" in f for f in builder_findings))
        cli_status, cli_findings = evaluate(self.root, self.rule | {"engine": "java-cli-uses-tavall-cli"})
        self.assertEqual("FINDINGS", cli_status)
        self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/BadCommand.java:2:") and "implement the Tavall CLICommand" in f for f in cli_findings))
        for eng in ("java-consumer-no-static-lookup", "java-consumer-no-raw-registry-cache", "java-consumer-no-persistence-bypass"):
            _status, consumer_findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/BadConsumer.java:") for f in consumer_findings), eng)
            self.assertFalse(any(f.startswith("app/src/main/java/org/tavall/app/GoodConsumer.java:") for f in consumer_findings), eng)

    def test_module_local_ci_cannot_be_replaced_by_root_aggregation(self):
        module = self.root / "sample-module"
        module.mkdir()
        (self.root / "settings.gradle.kts").write_text('include(":sample-module")\n', encoding="utf-8")
        (module / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
        (self.root / ".tavallci").mkdir()
        (self.root / ".tavallci/ci.yaml").write_text("modules:\n  - sample-module\n", encoding="utf-8")
        self.git("add", ".")
        rule = self.rule | {"engine": "module-subproject-tavallci"}
        status, findings = evaluate(self.root, rule)
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("sample-module/.tavallci/ci.yaml" in finding for finding in findings))
        (module / ".tavallci").mkdir()
        (module / ".tavallci/ci.yaml").write_text("version: 2\n", encoding="utf-8")
        self.git("add", ".")
        self.assertEqual(("PASS", []), evaluate(self.root, rule))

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
            (["check", "--mode", "strict", "--category", "181", "--format", "text"], 0),
            (["check", "--mode", "strict", "--category", "181", "--changed"], 0),
            (["check", "--mode", "strict", "--category", "181", "--module", "docs"], 0),
            (["preflight", "--category", "181"], 0),
        ):
            with redirect_stdout(StringIO()):
                self.assertEqual(expected, run(argv), f"argv={argv}")

        # Verify SARIF 2.1.0 output and --fix deterministic CRLF normalization
        sarif_buf = StringIO()
        with redirect_stdout(sarif_buf):
            self.assertEqual(1, run(["check", "--mode", "strict", "--rule", "git.typed-subject", "--subject", "fix: bad", "--format", "sarif"]))
        sarif = json.loads(sarif_buf.getvalue())
        self.assertEqual("2.1.0", sarif["version"])
        self.assertEqual(1, len(sarif["runs"][0]["results"]))
        self.assertEqual("git.typed-subject", sarif["runs"][0]["results"][0]["ruleId"])

        # Advisory findings remain visible without blocking approved checks.
        java = self.root / "LongMethod.java"
        java.write_text("class LongMethod {\nvoid run() {\n" + "System.nanoTime();\n" * 125 + "}\n}\n", encoding="utf-8")
        self.git("add", "LongMethod.java")
        mixed = StringIO()
        with redirect_stdout(mixed):
            self.assertEqual(0, run([
                "check", "--mode", "strict", "--target", str(self.root),
                "--rule", "git.typed-subject", "--subject", "Fixed: Valid",
                "--rule", "java.method-max-length-120",
            ]))
        report = json.loads(mixed.getvalue())
        self.assertEqual("FINDINGS", report["results"][1]["status"])
        self.assertEqual(1, report["summary"]["byStatus"]["FINDINGS"])
        self.assertEqual(0, report["summary"]["verdictByStatus"]["FINDINGS"])

        crlf_file = self.root / "docs/crlf_fix.md"
        crlf_file.write_bytes(b"# Title\r\nline\r\n")
        self.git("add", "docs/crlf_fix.md")
        fix_buf = StringIO()
        with redirect_stdout(fix_buf):
            self.assertEqual(0, run(["check", "--mode", "strict", "--target", str(self.root), "--rule", "git.working-tree-hygiene", "--fix"]))
        self.assertNotIn(b"\r\n", crlf_file.read_bytes())
        fix_payload = json.loads(fix_buf.getvalue())
        self.assertGreaterEqual(len(fix_payload["fixesApplied"]), 1)
        self.assertIn("totalDurationMs", fix_payload)

    def test_document_first_advisory_and_svg_source_contracts(self):
        java = self.root / "ManyDependencies.java"
        java.write_text("class ManyDependencies implements DependencyAccess<A, B, C, D, E> {}\n", encoding="utf-8")
        self.git("add", "ManyDependencies.java")
        output = StringIO()
        with redirect_stdout(output):
            self.assertEqual(0, run([
                "check", "--mode", "strict", "--target", str(self.root), "--no-baseline",
                "--rule", "java.di-max-four-managed-dependencies",
            ]))
        report = json.loads(output.getvalue())
        self.assertEqual("ADVISORY_ONLY", report["status"])
        self.assertEqual("FINDINGS", report["results"][0]["status"])
        self.assertEqual(0, report["summary"]["verdictByStatus"]["FINDINGS"])

        graph = self.root / "docs/graph.svg"
        graph.write_text('<svg xmlns="http://www.w3.org/2000/svg"><defs><marker id="flow"/></defs></svg>', encoding="utf-8")
        self.git("add", "docs/graph.svg")
        rule = self.rule | {"engine": "docs-svg-stable-ids"}
        self.assertEqual(("PASS", []), evaluate(self.root, rule))
        for source in (
            '<svg><marker id="flow"/><linearGradient id="flow"/></svg>',
            '<svg><style>@import "remote.css";</style></svg>',
            '<svg><link href="local.css"/></svg>',
            '<svg><marker>',
        ):
            graph.write_text(source, encoding="utf-8")
            self.assertEqual("FINDINGS", evaluate(self.root, rule)[0], source)
        graph.unlink()
        self.assertEqual("INCOMPLETE", evaluate(self.root, rule)[0])

    def test_09_pack_validation_rejects_duplicate_ids_and_unapproved_blocking(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": []}, "rules": [self.rule, self.rule]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)
        bad = self.rule | {"policyStatus": "proposed", "lifecycle": "binding-ready"}
        path.write_text(json.dumps({"schema": "tavall.lint.rule-pack/1", "mode": "dual", "inventory": {"categoryCount": 1, "categories": [{"category": 1, "recovery": "individual-source", "policyStatus": "proposed", "rules": [bad["id"]]}]}, "rules": [bad]}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "approved policy"):
            load_pack(self.root)

    def test_10_live_202_rule_pack_wrappers_and_baseline_reconcile_all_217_positions(self):
        from tavall_lint.wrappers import wrapper_inventory

        live_root = repository_root()
        pack, rules, _digest = load_pack(live_root)
        _bl, bl_entries, _bl_sha = load_baseline(live_root / pack["baselinePath"])
        self.assertEqual(8, len(bl_entries))
        inv = pack["inventory"]
        self.assertEqual(217, inv["categoryCount"])
        cats = inv["categories"]
        self.assertEqual(list(range(1, 218)), [c["category"] for c in cats])
        self.assertEqual([55, 56], [c["category"] for c in cats if c["recovery"] == "unverified-gap"])
        self.assertEqual(85, sum(1 for c in cats if c["recovery"] == "grouped-recovered"))
        self.assertEqual(130, sum(1 for c in cats if c["recovery"] in {"recovered-individual", "individual-source"}))
        exec_rules = [r for r in rules if r["lifecycle"] in EXECUTABLE_LIFECYCLES]
        retired_ids = {r["id"] for r in rules if r["lifecycle"] == "retired"}
        self.assertEqual({
            "org.test-file-bloat-guard",
            "java.test-naming-and-no-self-mock",
            "java.test-no-tautological-mock-suite",
            "java.behavior-testing-first",
            "inference.no-deploy-below-95-confidence",
        }, retired_ids)
        self.assertEqual(283, len(exec_rules))
        self.assertIn("agent.vpc-operations-evidence", {r["id"] for r in exec_rules})
        self.assertEqual(SUPPORTED, {r["engine"] for r in exec_rules})
        wrappers = wrapper_inventory()
        self.assertEqual(9, len(wrappers))
        self.assertTrue(all(k.startswith("tavall-") for k in wrappers))
        for rule in rules:
            self.assertIsNone(source_problem(live_root, rule), f"authority drift in {rule['id']}")

    def test_11_code_architecture_agent_output_has_fixes_without_policy_links(self):
        builder = self.root / "src/main/java/org/tavall/BadBuilder.java"
        builder.parent.mkdir(parents=True)
        builder.write_text("package org.tavall;\npublic class BadBuilder {\n  DependencyAccess<A> dependencies;\n}\n", encoding="utf-8")
        self.git("add", "src")

        json_buf = StringIO()
        with redirect_stdout(json_buf):
            self.assertEqual(0, run([
                "check", "--target", str(self.root), "--no-baseline",
                "--rule", "java.builder-not-dependency-container",
            ]))
        report = json.loads(json_buf.getvalue())
        result = report["results"][0]
        self.assertEqual("FINDINGS", result["status"])
        self.assertNotIn("authority", result)
        self.assertIn("title", result)
        self.assertIn("Remove dependency access", result["remediation"])
        self.assertTrue(result["findings"][0].startswith("src/main/java/org/tavall/BadBuilder.java:3:"))
        self.assertNotIn("docs/quality/", json_buf.getvalue())
        self.assertNotIn("BUILDERS.md", json_buf.getvalue())

        text_buf = StringIO()
        with redirect_stdout(text_buf):
            self.assertEqual(0, run([
                "check", "--target", str(self.root), "--no-baseline", "--format", "text",
                "--rule", "java.builder-not-dependency-container",
            ]))
        self.assertIn("Fix: Remove dependency access", text_buf.getvalue())
        self.assertNotIn("BUILDERS.md", text_buf.getvalue())

        sarif_buf = StringIO()
        with redirect_stdout(sarif_buf):
            self.assertEqual(0, run([
                "check", "--target", str(self.root), "--no-baseline", "--format", "sarif",
                "--rule", "java.builder-not-dependency-container",
            ]))
        sarif = json.loads(sarif_buf.getvalue())
        driver = sarif["runs"][0]["tool"]["driver"]
        self.assertNotIn("informationUri", driver)
        sarif_rule = driver["rules"][0]
        self.assertNotIn("helpUri", sarif_rule)
        self.assertIn("Remove dependency access", sarif_rule["help"]["text"])
        sarif_result = sarif["runs"][0]["results"][0]
        self.assertIn("remediation", sarif_result["properties"])
        region = sarif_result["locations"][0]["physicalLocation"]["region"]
        self.assertEqual(3, region["startLine"])
        self.assertNotIn("BUILDERS.md", sarif_buf.getvalue())

        rules_buf = StringIO()
        with redirect_stdout(rules_buf):
            self.assertEqual(0, run(["explain", "java.builder-not-dependency-container"]))
        explanation = json.loads(rules_buf.getvalue())["rules"][0]
        self.assertNotIn("authority", explanation)
        self.assertIn("Remove dependency access", explanation["remediation"])

        preflight_buf = StringIO()
        with redirect_stdout(preflight_buf):
            self.assertEqual(0, run(["preflight", "--category", "111"]))
        preflight = json.loads(preflight_buf.getvalue())
        self.assertIn("authority", preflight["rules"][0])

    def test_12_inference_deploy_ready_gate_margin_benchmark_blockers_and_simulation(self) -> None:
        gate = self.rule | {"engine": "inference-deploy-ready-gate"}

        def put(payload: str) -> None:
            (self.root / "inference-cfg.json").write_text(payload + "\n", encoding="utf-8")
            self.git("add", "inference-cfg.json")

        # Positive: deploy-ready with margin pass + benchmark URL + no blocker passes,
        # even with confidenceBound below 0.95 (95% gate retired 2026-12-09).
        put('{"deployReady":true,"confidenceBound":0.5,"marginFloor":0.2,"fullCycleMargin":0.31,"benchmarkSourceUrl":"https://example.invalid/bench"}')
        self.assertEqual(("PASS", []), evaluate(self.root, gate))
        put('{"status":"deploy-ready","marginFloorPass":true,"benchmarkSourceUrls":["https://example.invalid/bench"]}')
        self.assertEqual(("PASS", []), evaluate(self.root, gate))
        # Not marked deploy-ready: gate does not fire.
        put('{"confidenceBound":0.5}')
        self.assertEqual(("PASS", []), evaluate(self.root, gate))

        # Negative (a): deploy-ready without a margin-floor pass.
        put('{"deployReady":true,"benchmarkSourceUrl":"https://example.invalid/bench"}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloor":0.2,"fullCycleMargin":0.1,"benchmarkSourceUrl":"https://example.invalid/bench"}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])

        # Negative (b): deploy-ready without a published benchmark source URL.
        put('{"deployReady":true,"marginFloorPass":true}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"not-a-url"}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])

        # Negative (c): deploy-ready with a hard blocker (testbed-only / missing price / declared).
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","testbedOnly":true}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","hourlyPrice":null}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","hardBlockers":["missing-price"]}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])

        # Simulation before hardware still applies.
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","skipSimulationGate":true}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","hardwareRun":true}')
        self.assertEqual("FINDINGS", evaluate(self.root, gate)[0])
        put('{"deployReady":true,"marginFloorPass":true,"benchmarkSourceUrl":"https://example.invalid/bench","hardwareRun":true,"simulationCompleted":true}')
        self.assertEqual(("PASS", []), evaluate(self.root, gate))

    def test_simulation_atlas_registry_contract_rule(self) -> None:
        def put(rel: str, text: str) -> None:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

        put("docs/quality/SIMULATION_ATLAS.md", "# Tavall Simulation Atlas Standard\n")
        put("docs/quality/TAVALL_SIMULATION_ATLAS.html", "<html><body>demo-sim</body></html>\n")
        put(
            "docs/quality/simulation-atlas-registry.json",
            json.dumps({
                "schemaVersion": "tavall.simulation-atlas/1",
                "authorityDoc": "docs/quality/SIMULATION_ATLAS.md",
                "visualHtmlPath": "docs/quality/TAVALL_SIMULATION_ATLAS.html",
                "simulations": [{
                    "id": "demo-sim",
                    "name": "Demo Simulator",
                    "repository": "TavallStudios/tavall-web",
                    "entryPath": "sim/demo.java",
                    "testPath": "sim/demoTest.java",
                    "domain": "inference-economics",
                    "tracksPerUserConsumption": True,
                    "reasoningBudgetDefaultTokens": 4096,
                    "supportsProfitableSpeedForcing": True,
                    "zeroCashSafe": True,
                    "authorityDoc": "docs/quality/SIMULATION_ATLAS.md",
                }],
            }),
        )
        self.git("add", "docs")
        ok_buf = StringIO()
        with redirect_stdout(ok_buf):
            self.assertEqual(0, run([
                "check", "--target", str(self.root), "--no-baseline", "--format", "json",
                "--rule", "simulation.atlas-registry-contract",
            ]))
        self.assertEqual("PASS", json.loads(ok_buf.getvalue())["results"][0]["status"])

        # Lowering reasoning budget below 4096 or omitting per-user consumption must fail the rule
        put(
            "docs/quality/simulation-atlas-registry.json",
            json.dumps({
                "schemaVersion": "tavall.simulation-atlas/1",
                "authorityDoc": "docs/quality/SIMULATION_ATLAS.md",
                "visualHtmlPath": "docs/quality/TAVALL_SIMULATION_ATLAS.html",
                "simulations": [{
                    "id": "demo-sim",
                    "name": "Demo Simulator",
                    "repository": "TavallStudios/tavall-web",
                    "entryPath": "sim/demo.java",
                    "testPath": "sim/demoTest.java",
                    "domain": "inference-economics",
                    "tracksPerUserConsumption": False,
                    "reasoningBudgetDefaultTokens": 1024,
                    "supportsProfitableSpeedForcing": False,
                    "zeroCashSafe": False,
                    "authorityDoc": "docs/quality/SIMULATION_ATLAS.md",
                }],
            }),
        )
        bad_buf = StringIO()
        with redirect_stdout(bad_buf):
            self.assertEqual(0, run([
                "check", "--target", str(self.root), "--no-baseline", "--format", "json",
                "--rule", "simulation.atlas-registry-contract",
            ]))
        bad_result = json.loads(bad_buf.getvalue())["results"][0]
        self.assertEqual("FINDINGS", bad_result["status"])
        self.assertGreaterEqual(len(bad_result["findings"]), 4)

    def test_ai_budget_pacing_discovery_deepai_checkin_attribution_rules(self) -> None:
        def put(rel: str, payload: dict) -> None:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(payload), encoding="utf-8")

        # Clean baseline: compliant configs must pass every new engine.
        put("claude-pacing.json", {"thresholds": {"hourlyBurnCeilingPct": 25, "weekly_pause_pct": 90, "compactPct": 45}})
        put("worker-spawn-ok.json", {"workers": [{"providerInstanceId": "deepai", "driverKind": "pi", "runtimeMode": "full-access", "interactive": False, "maxContextTokens": 100000, "autoCompactAtTokens": 85000}]})
        put("worker-monitor-ok.json", {"checkinIntervalMinutes": 30, "maxUnattendedMinutes": 60, "staleAlertMinutes": 90, "intervalHours": 6, "maxRunsPerDay": 4})
        put("worker-session-ok.json", {"sessionName": "web282-ssrf-deepseek-v4.1-flash-1", "agentRole": "worker", "provider": "deepai", "model": "deepseek-v4.1-flash", "runtimeMode": "auto", "interactive": False, "actingAccountId": "acct-1", "delegatedByAccountId": "acct-owner"})
        self.git("add", ".")
        for eng in ("ai-budget-pacing-thresholds", "ai-discovery-worker-caps", "org-deepai-runtime-mode", "ai-worker-checkin-cadence", "ai-worker-attribution-fields"):
            self.assertEqual("PASS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        # Violating fixtures: each engine must report FINDINGS.
        put("claude-pacing.json", {"thresholds": {"hourlyBurnCeilingPct": 40, "early_window_ceiling_pct": 80, "fiveHourPausePct": 90}})
        put("worker-spawn-bad.json", {"workers": [{"providerInstanceId": "deepai", "driverKind": "pi", "runtimeMode": "approval-required", "maxContextTokens": 250000, "model": "deepseek-v4.1-flash", "sessionName": "Bad Session!"}]})
        put("worker-monitor-bad.json", {"checkin_interval_minutes": 45, "max_unattended_minutes": 75, "stale_alert_minutes": 120, "intervalHours": 3, "max_runs_per_day": 9})
        put("worker-session-bad.json", {"sessionName": "Bad Session", "agentRole": "worker"})
        self.git("add", ".")
        for eng in ("ai-budget-pacing-thresholds", "ai-discovery-worker-caps", "org-deepai-runtime-mode", "ai-worker-checkin-cadence", "ai-worker-attribution-fields"):
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("FINDINGS", status, eng)
            self.assertTrue(findings, eng)

    def test_owner_invariants_linux_isolation_media_ci_and_drift(self) -> None:
        engines = ("ops-prod-linux-user-isolation", "evidence-user-visible-media", "ci-no-regression", "deploy-version-drift")
        for eng in engines:
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        (self.root / "deploy").mkdir()
        (self.root / "deploy/web.service").write_text("[Service]\nUser=tavall-cloud\nExecStart=/opt/web\n", encoding="utf-8")
        (self.root / "deploy/web-dev.service").write_text("[Service]\nUser=root\nExecStart=/opt/web\n", encoding="utf-8")
        (self.root / "docs").mkdir(exist_ok=True)
        (self.root / "docs/WEB_PROGRESSION.md").write_text("# Web\n\n## Staff strip dropdown\n\nStatus: DEPLOYED to prod.\n", encoding="utf-8")
        (self.root / ".tavallci").mkdir()
        (self.root / ".tavallci/ci.yaml").write_text("steps:\n  - run: ./gradlew build --rerun-tasks\n  - run: ./gradlew test\n  - run: ./gradlew test\n", encoding="utf-8")
        self.git("add", "deploy", "docs/WEB_PROGRESSION.md", ".tavallci")
        self.git("commit", "-qm", "Added: fixtures")
        base = subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        (self.root / ".tavallcd").mkdir(exist_ok=True)
        (self.root / ".tavallcd/web.json").write_text(json.dumps({"serviceRuntime": {"traffic": "ACTIVE"}, "source": {"revision": "f" * 40}}), encoding="utf-8")
        self.git("add", ".tavallcd/web.json")
        for eng in engines:
            self.assertEqual("FINDINGS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)
        (self.root / "deploy/web.service").write_text(
            "[Service]\nUser=tavall-web\nNoNewPrivileges=yes\nProtectSystem=strict\nProtectHome=yes\nPrivateTmp=yes\nExecStart=/opt/web\n", encoding="utf-8")
        (self.root / "docs/WEB_PROGRESSION.md").write_text("# Web\n\n## Staff strip dropdown\n\nStatus: DEPLOYED. Evidence: ![strip](evidence/strip.png)\n", encoding="utf-8")
        (self.root / ".tavallci/ci.yaml").write_text("steps:\n  - run: ./gradlew build\n  - run: ./gradlew :web:test\n", encoding="utf-8")
        (self.root / ".tavallcd/web.json").write_text(json.dumps({"serviceRuntime": {"traffic": "ACTIVE"}, "source": {"revision": base}}), encoding="utf-8")
        for eng in engines:
            self.assertEqual("PASS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

    def test_13_node_t3_cli_and_env_outside_wrapper_are_findings(self) -> None:
        app = self.root / "app/src/main/java/org/tavall/app"
        app.mkdir(parents=True)
        (app / "NodeLauncher.java").write_text(
            "package org.tavall.app;\n"
            "class NodeLauncher {\n"
            "  void run() {\n"
            '    new ProcessBuilder(List.of("node", "server.js"));\n'
            '    new ProcessBuilder(new String[]{"t3code", "serve"});\n'
            '    Runtime.getRuntime().exec(new String[]{"npm", "run", "dev"});\n'
            "  }\n}\n",
            encoding="utf-8",
        )
        web = self.root / "app/web"
        web.mkdir(parents=True)
        (web / "app.js").write_text(
            "const port = process.env.T3CODE_PORT;\nconst opts = process.env.NODE_OPTIONS;\n",
            encoding="utf-8",
        )
        self.git("add", "app")

        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-all-tools-wrapped"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/NodeLauncher.java:4:") for f in findings), findings)
        self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/NodeLauncher.java:5:") for f in findings), findings)
        self.assertTrue(any(f.startswith("app/src/main/java/org/tavall/app/NodeLauncher.java:6:") for f in findings), findings)

        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-no-vendor-env-vars"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("app/web/app.js:1:") and "T3CODE_PORT" in f for f in findings), findings)
        self.assertTrue(any(f.startswith("app/web/app.js:2:") and "NODE_OPTIONS" in f for f in findings), findings)

    def test_14_node_t3_wrapper_path_exempt_and_web_frontend_process_construction_finding(self) -> None:
        wrapper = self.root / "tavall-t3/src/main/java/org/tavall/t3"
        wrapper.mkdir(parents=True)
        (wrapper / "T3Launcher.java").write_text(
            "package org.tavall.t3;\n"
            "class T3Launcher {\n"
            "  void run() {\n"
            '    new ProcessBuilder(List.of("node", "server.js"));\n'
            '    System.getenv("T3CODE_PORT");\n'
            "  }\n}\n",
            encoding="utf-8",
        )
        self.git("add", "tavall-t3")
        for eng in ("thirdparty-all-tools-wrapped", "thirdparty-no-vendor-env-vars"):
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        front = self.root / "prod-web-frontend/src/main/java/org/tavall/prod"
        front.mkdir(parents=True)
        (front / "CleanFront.java").write_text(
            "package org.tavall.prod;\nclass CleanFront {}\n", encoding="utf-8")
        self.git("add", "prod-web-frontend")
        self.assertEqual("PASS", evaluate(self.root, self.rule | {"engine": "module-web-frontend-boundary"})[0])

        (front / "ProcFront.java").write_text(
            "package org.tavall.prod;\n"
            "class ProcFront {\n"
            "  void run() {\n"
            '    new ProcessBuilder("node", "server.js");\n'
            '    Runtime.getRuntime().exec("npm run dev");\n'
            "  }\n}\n",
            encoding="utf-8",
        )
        self.git("add", "prod-web-frontend")
        status, findings = evaluate(self.root, self.rule | {"engine": "module-web-frontend-boundary"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("prod-web-frontend/src/main/java/org/tavall/prod/ProcFront.java:4:") for f in findings), findings)
        self.assertTrue(any(f.startswith("prod-web-frontend/src/main/java/org/tavall/prod/ProcFront.java:5:") for f in findings), findings)



    def test_wave1_skills_to_lint_engines(self) -> None:
        engines = (
            "agent-no-doc-section-skills",
            "agent-registry-projections",
            "readme-no-private-infra-leak",
            "git-no-human-review-gate",
        )
        for eng in engines:
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        bad_skill = self.root / "agents/tavall-docs-agent/skills/sample/SKILL.md"
        bad_skill.parent.mkdir(parents=True)
        bad_skill.write_text(
            "---\nname: sample\ndocument: docs/quality/CI_CD.md\n"
            "description: Apply Canonical model from docs/quality/CI_CD.md. Refresh the exact section projection when canonical authority changes.\n---\n",
            encoding="utf-8",
        )
        orch_reg = self.root / "agents/tavall-orchestrator/skills/tavall-skill-orchestrator/registry.yaml"
        orch_reg.parent.mkdir(parents=True)
        (self.root / "registry.yaml").write_text("version: 1\n", encoding="utf-8")
        orch_reg.write_text("version: 2\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Demo\nPath: /srv/dev-storage/workspaces/demo\n", encoding="utf-8")
        (self.root / ".github").mkdir(exist_ok=True)
        (self.root / ".github/settings.yml").write_text("required_approving_review_count: 1\n", encoding="utf-8")
        self.git("add", "agents", "registry.yaml", "README.md", ".github")
        for eng in engines:
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("FINDINGS", status, eng)
            self.assertTrue(findings, eng)

        bad_skill.write_text(
            "---\nname: sample\ndescription: Run deterministic repo check CLI tool.\n---\n# Sample\n",
            encoding="utf-8",
        )
        orch_reg.write_text("version: 1\n", encoding="utf-8")
        (self.root / "README.md").write_text("# Demo\nPublic orientation overview.\n", encoding="utf-8")
        (self.root / ".github/settings.yml").write_text("required_approving_review_count: 0\n", encoding="utf-8")
        for eng in engines:
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("PASS", status, f"{eng}: {findings}")

    def test_wave2_skills_to_lint_engines(self) -> None:
        engines = (
            "java-test-no-self-mock",
            "ci-no-gha-cd-bypass",
            "ops-nlew-no-conflation",
            "ops-no-prod-to-dev-fallback",
            "db-no-app-schema-owner-role",
            "db-expand-contract-migrations",
            "db-pre-mutation-backup-guard",
            "db-redis-fenced-lease-boundary",
            "security-mcp-account-owner-check",
            "mc-platform-layer-isolation",
            "mc-no-blocking-io-main-thread",
            "agent-plugin-schema-contract",
            "thirdparty-plugin-provenance",
            "security-no-disabled-auth-bypass",
            "web-no-standalone-product-jar",
        )
        for eng in engines:
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        def write(rel: str, text: str) -> None:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

        # Violating fixtures for every Wave 2 engine
        write("app/src/test/java/org/tavall/OrderServiceTest.java", "class OrderServiceTest { void t() { var m = Mockito.mock(OrderService.class); } }\n")
        write(".github/workflows/cd.yml", "name: cd\njobs:\n  d:\n    steps:\n      - run: tavall service deploy apply prod\n")
        write(".tavallcd/nlew-env.yaml", "volume: /srv/dev-storage/data\nparentLaneId: lane-1\n")
        write("deploy/service-router-prod.yaml", "environment: PRODUCTION\nfallbackEnvironment: DEVELOPMENT\n")
        write("app/src/main/resources/application-prod.properties", "spring.datasource.username=tavall_web_production_owner\n")
        write("db/migration/V12__drop_old.sql", "ALTER TABLE orders DROP COLUMN legacy_code;\n")
        write("scripts/mutate-prod.sh", "#!/bin/sh\npsql -d tavall_web_production -c 'ALTER TABLE t ADD COLUMN x int;'\n")
        write("tavall-filesystem/src/main/java/org/tavall/Fs.java", "import redis.clients.jedis.Jedis;\nclass Fs {}\n")
        write("mcp/src/main/java/org/tavall/CodeHelpMcpHandler.java", 'class CodeHelpMcpHandler { void h(Req request) { var a = request.get("accountId"); Path.of("/r").resolve(sourceHint); } }\n')
        write("tavall-mc-velocity/src/main/java/org/tavall/Proxy.java", "import org.bukkit.Bukkit;\nclass Proxy {}\n")
        write("tavall-mc-paper/src/main/java/org/tavall/Listener.java", "import org.bukkit.event.EventHandler;\nclass Listener { @EventHandler void onJoin() { Thread.sleep(100); } }\n")
        write("agents/tavall-demo/agent.json", json.dumps({"id": "wrong-id"}))
        write("agents/tavall-demo/skills/bad/SKILL.md", "# Missing frontmatter\n")
        write("agents/third-party-demo/package/skills/tavall-misplaced/SKILL.md", "---\nname: tavall-misplaced\ndescription: Misplaced\n---\n")
        write("app/src/main/java/org/tavall/SecurityCfg.java", 'class SecurityCfg { void c(Http h) { h.requestMatchers("/api/staff/**").permitAll(); } }\n')
        write("tavall-qa-web-frontend/build.gradle.kts", 'plugins { id("org.springframework.boot") }\n')
        self.git("add", ".")

        for eng in engines:
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("FINDINGS", status, f"Expected FINDINGS for {eng}, got {status}: {findings}")
            self.assertTrue(findings, eng)

        # Clean compliant fixtures for every Wave 2 engine
        write("app/src/test/java/org/tavall/OrderServiceTest.java", "class OrderServiceTest { void t() { var s = new OrderService(); } }\n")
        write(".github/workflows/cd.yml", "name: ci\njobs:\n  t:\n    steps:\n      - run: ./gradlew test\n")
        write(".tavallcd/nlew-env.yaml", "volume: data-storage:/var/data/tavall\nlaneRef: lane-1\n")
        write("deploy/service-router-prod.yaml", "environment: PRODUCTION\nfallbackEnvironment: STAGING\n")
        write("app/src/main/resources/application-prod.properties", "spring.datasource.username=tavall_web_production\n")
        write("db/migration/V12__drop_old.sql", "ALTER TABLE orders ADD COLUMN new_code text NULL;\n")
        write("scripts/mutate-prod.sh", "#!/bin/sh\npg_dump -Fc tavall_web_production > /tmp/pre.dump\npsql -d tavall_web_production -c 'ALTER TABLE t ADD COLUMN x int;'\n")
        write("tavall-filesystem/src/main/java/org/tavall/Fs.java", "class Fs {}\n")
        write("mcp/src/main/java/org/tavall/CodeHelpMcpHandler.java", 'class CodeHelpMcpHandler { void h(Principal p, Path root, String sourceHint) { var resolved = root.resolve(sourceHint).normalize(); if (!resolved.startsWith(root)) throw new SecurityException(); } }\n')
        write("tavall-mc-velocity/src/main/java/org/tavall/Proxy.java", "import com.velocitypowered.api.proxy.ProxyServer;\nclass Proxy {}\n")
        write("tavall-mc-paper/src/main/java/org/tavall/Listener.java", "import org.bukkit.event.EventHandler;\nclass Listener { @EventHandler void onJoin() { scheduleAsync(); } }\n")
        write("agents/tavall-demo/agent.json", json.dumps({"id": "tavall-demo"}))
        write("agents/tavall-demo/skills/bad/SKILL.md", "---\nname: demo\ndescription: Clean skill\n---\n# Demo\n")
        (self.root / "agents/third-party-demo/package/skills/tavall-misplaced/SKILL.md").unlink()
        write("agents/third-party-demo/package/package.json", json.dumps({"name": "demo", "version": "1.0.0", "repository": "https://example.invalid/demo"}))
        write("agents/third-party-demo/package/skills/vendor-ok/SKILL.md", "---\nname: vendor-ok\ndescription: Upstream skill\n---\n")
        write("app/src/main/java/org/tavall/SecurityCfg.java", 'class SecurityCfg { void c(Http h) { h.requestMatchers("/api/staff/**").authenticated(); } }\n')
        write("tavall-qa-web-frontend/build.gradle.kts", 'plugins { id("java-library") }\n')
        self.git("add", "-A")

        for eng in engines:
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            self.assertEqual("PASS", status, f"Expected PASS for {eng}, got {status}: {findings}")


    def test_thirdparty_universal_cleanroom_and_license_engines(self) -> None:
        def write(rel: str, text: str) -> None:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        def ssot_entry(identifier: str, **overrides):
            base = {
                "id": identifier,
                "name": identifier,
                "ecosystem": "npm",
                "upstream": "https://example.invalid/" + identifier,
                "owner": "Tavall Security",
                "pinned": {"version": "1.2.3"},
                "license": {
                    "spdx": "MIT",
                    "classification": "permissive",
                    "modificationAllowed": True,
                    "noticeRequired": True,
                    "noticeFiles": ["LICENSE"],
                },
                "security": {"telemetryExposure": "none", "knownCves": []},
                "containment": {"track": "encapsulated-wrapper", "wrapper": "tavall-demo"},
                "verification": {
                    "status": "ALLOW",
                    "cleanroom": {"verdictSha256": "a" * 64, "attestation": "verdict.json", "policyHash": "b" * 64},
                },
            }
            base.update(overrides)
            return base

        # No SSOT: SSOT-backed engines are not applicable rather than breaking legacy repos.
        for eng in ("thirdparty-cleanroom-attestation", "thirdparty-license-terms", "thirdparty-no-raw-subprocess", "thirdparty-no-vendor-imports", "thirdparty-no-non-cleanroom-artifacts"):
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        write("thirdparty/ssot.json", json.dumps({"schema": "tavall.security.thirdparty-ssot/1", "entries": [ssot_entry("demo-tool")]}))
        write("app/clean.py", "def run():\n    return 1\n")
        write("app/raw.py", "import subprocess\nsubprocess.run(['ffmpeg'])\n")
        write("app/Vendor.java", "import com.microsoft.playwright.Playwright;\nclass Vendor {}\n")
        write("scripts/prod.sh", "python3 -m broker.submission analyze --local-test --allow-local-runner\n")
        write("tavall-ffmpeg/wrapper.py", "import subprocess\nsubprocess.run(['ffmpeg'])\n")
        write("tavall-playwright/Wrapper.java", "import com.microsoft.playwright.Playwright;\nclass Wrapper {}\n")
        self.git("add", "-A")

        for eng in ("thirdparty-cleanroom-attestation", "thirdparty-license-terms", "thirdparty-no-non-cleanroom-artifacts"):
            status, findings = evaluate(self.root, self.rule | {"engine": eng})
            if eng == "thirdparty-no-non-cleanroom-artifacts":
                self.assertEqual("FINDINGS", status, findings)
                self.assertTrue(any("scripts/prod.sh:1:" in f for f in findings), findings)
            else:
                self.assertEqual("PASS", status, findings)

        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-no-raw-subprocess"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("app/raw.py:2:") for f in findings), findings)
        self.assertFalse(any("tavall-ffmpeg" in f for f in findings), findings)

        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-no-vendor-imports"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("app/Vendor.java:1:") for f in findings), findings)
        self.assertFalse(any("tavall-playwright" in f for f in findings), findings)

        # Pending verification and restrictive licenses fail closed.
        write("thirdparty/ssot.json", json.dumps({"schema": "tavall.security.thirdparty-ssot/1", "entries": [
            ssot_entry("pending-tool", verification={"status": "PENDING", "cleanroom": {}}),
            ssot_entry("restrictive-tool", license={"spdx": "BUSL-1.1", "classification": "restrictive", "modificationAllowed": False, "noticeRequired": False}),
        ]}))
        self.git("add", "-A")
        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-cleanroom-attestation"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("pending-tool" in f for f in findings), findings)
        status, findings = evaluate(self.root, self.rule | {"engine": "thirdparty-license-terms"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("restrictive-tool" in f for f in findings), findings)


    def test_neel_dynamic_containers_and_isolation_tool_attachments(self) -> None:
        def write(rel: str, text: str) -> None:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        for eng in ("neel-dynamic-containers-required", "neel-isolation-tool-attachments"):
            self.assertEqual("NOT_APPLICABLE", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        write("thirdparty/sandboxes.json", json.dumps({
            "schema": "tavall.security.sandbox-providers/1",
            "policy": {"architecture": "Tavall NEEL Multi-Level Dynamic Containers"},
            "providers": [
                {"name": "bubblewrap", "kind": "bubblewrap", "thirdParty": True, "upstream": "https://example.invalid/bwrap", "attached": True, "priority": 10, "requiresKernel": False, "isolation": "user-namespaces", "supports": ["cleanroom"]},
                {"name": "docker", "kind": "docker", "thirdParty": True, "upstream": "https://example.invalid/docker", "attached": True, "priority": 20, "requiresKernel": False, "isolation": "container", "supports": ["cleanroom"]},
            ],
        }))
        write("tavall_security/neel.py", "NEEL = 'NEEL Multi-Level Dynamic Containers'\nLIFECYCLE = 'DURABLE'\noperation_id = 'x'\nLANE_COORDINATES_ENVIRONMENT = 1\n")
        self.git("add", "-A")
        for eng in ("neel-dynamic-containers-required", "neel-isolation-tool-attachments"):
            self.assertEqual("PASS", evaluate(self.root, self.rule | {"engine": eng})[0], eng)

        write("thirdparty/sandboxes.json", json.dumps({
            "schema": "tavall.security.sandbox-providers/1",
            "policy": {"architecture": "Legacy sandbox"},
            "providers": [{"name": "only", "kind": "docker", "thirdParty": True, "upstream": "x", "attached": True, "priority": 1, "requiresKernel": True, "isolation": "container", "supports": ["cleanroom"]}],
        }))
        self.git("add", "-A")
        status, findings = evaluate(self.root, self.rule | {"engine": "neel-dynamic-containers-required"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("Multi-Level Dynamic Containers" in f for f in findings), findings)
        status, findings = evaluate(self.root, self.rule | {"engine": "neel-isolation-tool-attachments"})
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("two third-party" in f for f in findings), findings)


    def test_rule_pack_and_report_schemas_and_generated_rule_types(self) -> None:
        import jsonschema

        from generate_rule_types import expected_source
        from tavall_lint.rule_model import validate_lint_map, validate_rule_pack
        from tavall_lint.rule_types import EXECUTABLE_RULE_IDS, RULE_IDS, RuleId

        live_root = repository_root()
        schemas = live_root / "docs/schemas"
        pack = json.loads((live_root / "docs/quality/tavall-lint-rules.json").read_text(encoding="utf-8"))
        jsonschema.validate(pack, json.loads((schemas / "tavall-lint-rule-pack.schema.json").read_text(encoding="utf-8")))
        self.assertEqual(pack, validate_rule_pack(pack))
        self.assertEqual(list(pack["rules"][0]["id"] for _ in [0])[0], RULE_IDS[0])
        self.assertEqual(len(pack["rules"]), len(RULE_IDS))
        self.assertEqual(set(RULE_IDS), set(RuleId.__args__))
        self.assertEqual(len(pack["rules"]), len(RULE_IDS))
        self.assertTrue(set(EXECUTABLE_RULE_IDS) <= set(RULE_IDS))
        self.assertEqual(expected_source(), (live_root / "scripts/ci/tavall_lint/rule_types.py").read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "severity"):
            validate_rule_pack(pack | {"rules": [pack["rules"][0] | {"severity": "NOPE"}]})
        lint_map = {"schema": "tavall.rules.lint-map/1", "rules": {"rules.md#always": {"lint": ["ci.no-regression-invariants"]}}}
        jsonschema.validate(lint_map, json.loads((schemas / "tavall-rules-lint-map.schema.json").read_text(encoding="utf-8")))
        self.assertEqual(lint_map, validate_lint_map(lint_map))
        with self.assertRaisesRegex(ValueError, "`lint` must be a list"):
            validate_lint_map({"schema": "tavall.rules.lint-map/1", "rules": {"rules.md#always": {"lint": "nope"}}})

        buf = StringIO()
        with redirect_stdout(buf):
            self.assertEqual(0, run(["check", "--mode", "shadow", "--target", str(self.root), "--no-baseline",
                                     "--rule", "git.typed-subject", "--subject", "Fixed: Valid"]))
        report = json.loads(buf.getvalue())
        self.assertEqual("tavall.lint.report/1", report["schema"])
        jsonschema.validate(report, json.loads((schemas / "tavall-lint-report.schema.json").read_text(encoding="utf-8")))

    def test_no_cloud_tavall_private_traffic(self) -> None:
        def write(rel: str, text: str) -> None:
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        engine_rule = self.rule | {"engine": "security-no-cloud-tavall-private-traffic"}
        # The checker scans its own source. A diagnostic must never look like a live setting.
        checker = Path(__file__).parent / "tavall_lint/rules_web_db_sec_ops.py"
        write("scripts/ci/tavall_lint/rules_web_db_sec_ops.py", checker.read_text(encoding="utf-8"))
        write("tavall-cloud-web-frontend/CloudHomePage.java", 'String s = "cloud.tavall.org is reserved.";\n')
        write("deploy/apache/cloud.tavall.org.conf", "<VirtualHost *:443>\n    ServerName cloud.tavall.org\n    ProxyPass / http://127.0.0.1:19091/\n</VirtualHost>\n")
        self.git("add", "-A")
        self.assertEqual("PASS", evaluate(self.root, engine_rule)[0])

        write("ops/node-enrollment/bootstrap.sh", 'ENROLL_BASE="${TAVALL_ENROLL_BASE:-https://cloud.tavall.org/node-enrollment}"\n')
        write("src/main/java/WorkNodeEnrollment.java", 'String cmd = "curl https://cloud.tavall.org/node-enrollment/v1/bootstrap.sh";\n')
        write("deploy/apache/cloud.tavall.org.conf", "<VirtualHost *:443>\n    ServerName cloud.tavall.org\n    ProxyPass /node-enrollment/ http://127.0.0.1:7452/node-enrollment/\n</VirtualHost>\n")
        self.git("add", "-A")
        status, findings = evaluate(self.root, engine_rule)
        self.assertEqual("FINDINGS", status)
        self.assertEqual(3, len(findings), findings)


if __name__ == "__main__":
    unittest.main()
