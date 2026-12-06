from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from lint_shadow import evaluate, load_pack


class ShadowLintTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.doc = self.root / "docs/quality/RULES.md"
        self.doc.parent.mkdir(parents=True)
        self.original = b"# Policy\n\n## Subject\n\nA rule.\n"
        self.doc.write_bytes(self.original)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=lint@example.invalid",
                 "commit", "-qm", "Docs: Add fixture")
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

    def test_adapter_reports_findings_without_rewriting_the_subject(self):
        self.assertEqual(("PASS", []), evaluate(self.root, self.rule, "Docs: Add recipe"))
        status, findings = evaluate(self.root, self.rule, "fix: wording")
        self.assertEqual("FINDINGS", status)
        self.assertIn("Conventional Commit", findings[0])

    def test_changed_authority_never_reports_success(self):
        self.doc.write_text("# Updated\n")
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
        self.assertEqual(("DEFERRED", ["Caller-owned evidence"]),
                         evaluate(self.root, suspended, None))

    def test_readme_reports_only_a_real_duplicate_documentation_index(self):
        readme = self.root / "README.md"
        rule = self.rule | {"engine": "readme-documentation"}
        readme.write_text("## Documentation\n\n```md\n## Documentation Index\n```\n", encoding="utf-8")
        self.assertEqual(("PASS", []), evaluate(self.root, rule, None))
        with readme.open("a", encoding="utf-8") as stream:
            stream.write("\n### Documentation Index ###\n")
        self.assertEqual("FINDINGS", evaluate(self.root, rule, None)[0])

    def test_pack_rejects_duplicate_rule_ids(self):
        path = self.doc.parent / "tavall-lint-rules.json"
        path.write_text(json.dumps({
            "schema": "tavall.lint.rule-pack/1",
            "mode": "shadow",
            "rules": [self.rule, self.rule],
        }))
        with self.assertRaisesRegex(ValueError, "unique"):
            load_pack(self.root)


if __name__ == "__main__":
    unittest.main()
