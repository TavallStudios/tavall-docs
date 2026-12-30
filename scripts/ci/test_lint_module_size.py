"""Behavioral tests for module.max-files-per-module (Docs #201).

Mirrors test_lint_duplication.py: fixture repositories are real git repos in
temp dirs and the engine runs through lint_shadow.evaluate. Ceilings are
WARN 60 / FINDING 300 main files (measured, see rules_module_size.py).
"""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from lint_shadow import ScopedSnapshot, evaluate
from tavall_lint.ast_helpers import RepoSnapshot


class ModuleSizeLintTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        doc = self.root / "docs/quality/RULES.md"
        doc.parent.mkdir(parents=True)
        self.original = b"# Policy\n\n## Subject\n\nA rule.\n"
        doc.write_bytes(self.original)
        self.git("init", "-q", "-b", "feature")
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=lint@example.invalid", "commit", "-qm", "Docs: Add fixture")
        self.rule = {
            "id": "module.max-files-per-module",
            "lifecycle": "shadow",
            "policyStatus": "proposed",
            "engine": "module-max-files-per-module",
            "authority": {
                "path": "docs/quality/RULES.md",
                "section": "Subject",
                "startLine": 3,
                "endLine": 5,
                "revision": self.git("rev-parse", "HEAD"),
                "documentSha256": sha256(self.original).hexdigest(),
                "sectionSha256": sha256(b"## Subject\n\nA rule.\n").hexdigest(),
            },
            "evidence": "Caller-owned evidence.",
        }

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def put(self, rel: str, content) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self.git("add", rel)
        return path

    def check(self, snapshot=None):
        return evaluate(self.root, self.rule, snapshot=snapshot)

    def add_module(self, module: str, main: int, test: int = 0, packages=("org/tavall/alpha",)):
        prefix = f"{module}/" if module else ""
        self.put(f"{prefix}build.gradle.kts", "// fixture module\n")
        idx = 0
        while idx < main:
            pkg = packages[idx % len(packages)]
            self.put(
                f"{prefix}src/main/java/{pkg}/Type{idx}.java",
                f"package {pkg.replace('/', '.')};\nclass Type{idx} {{}}\n",
            )
            idx += 1
        for n in range(test):
            self.put(
                f"{prefix}src/test/java/org/tavall/alpha/Type{n}Test.java",
                f"package org.tavall.alpha;\nclass Type{n}Test {{}}\n",
            )

    def test_01_under_threshold_boundary_and_tests_counted_separately(self):
        # Exactly at the WARN ceiling passes; test files never count toward it.
        self.add_module("mod-a", main=60, test=100)
        status, findings = self.check()
        self.assertEqual("PASS", status)
        self.assertEqual([], findings)

    def test_02_warn_tier_names_counts_ceiling_and_clusters(self):
        self.add_module("mod-a", main=40, test=3)
        self.put("mod-a/src/main/java/org/tavall/beta/Extra.java", "package org.tavall.beta;\nclass Extra {}\n")
        # 40 alpha by construction order packages cycle; rebuild deterministically below.
        status, findings = self.check()
        self.assertEqual("PASS", status)  # 41 files: still under WARN ceiling
        self.assertEqual([], findings)

        # Push over the WARN ceiling with a beta cluster: 40 alpha + 21 beta = 61.
        for n in range(20):
            self.put(f"mod-a/src/main/java/org/tavall/beta/Beta{n}.java", "package org.tavall.beta;\nclass Beta%d {}\n" % n)
        status, findings = self.check()
        self.assertEqual("FINDINGS", status)
        self.assertEqual(1, len(findings), findings)
        finding = findings[0]
        self.assertTrue(finding.startswith("mod-a/build.gradle.kts:1: WARN module 'mod-a'"), finding)
        self.assertIn("has 61 main files", finding)
        self.assertIn("(test: 3 files under src/test)", finding)
        self.assertIn("exceeding the WARN ceiling of 60", finding)
        self.assertIn("FINDING ceiling 300", finding)
        self.assertIn("org.tavall.alpha (40)", finding)
        self.assertIn("org.tavall.beta (21)", finding)

    def test_03_finding_tier_boundary(self):
        self.add_module("big", main=300)
        status, findings = self.check()
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("WARN module 'big'" in f and "has 300 main files" in f for f in findings), findings)

        self.put("big/src/main/java/org/tavall/alpha/OneMore.java", "package org.tavall.alpha;\nclass OneMore {}\n")
        status, findings = self.check()
        self.assertEqual("FINDINGS", status)
        self.assertTrue(
            any("FINDING module 'big'" in f and "has 301 main files" in f and "ceiling of 300" in f for f in findings),
            findings,
        )

    def test_04_module_scoping_and_nested_modules(self):
        self.add_module("parent", main=2)
        self.add_module("parent/child", main=61)
        self.add_module("other", main=61)
        status, findings = self.check()
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("WARN module 'parent/child'" in f for f in findings), findings)
        self.assertTrue(any("WARN module 'other'" in f for f in findings), findings)
        # Nested child files are not counted against the parent module.
        self.assertFalse(any("WARN module 'parent' has" in f or "FINDING module 'parent' has" in f for f in findings), findings)

        scoped = [p for p in RepoSnapshot(self.root).files() if p.as_posix().startswith("other/")]
        status, findings = self.check(snapshot=ScopedSnapshot(self.root, scoped))
        self.assertEqual("FINDINGS", status)
        self.assertTrue(all("module 'other'" in f for f in findings), findings)

        scoped = [p for p in RepoSnapshot(self.root).files() if p.as_posix().startswith("parent/") and not p.as_posix().startswith("parent/child/")]
        status, findings = self.check(snapshot=ScopedSnapshot(self.root, scoped))
        self.assertEqual("PASS", status)

    def test_05_no_gradle_modules_not_applicable(self):
        self.put("src/main/java/org/tavall/Lonely.java", "package org.tavall;\nclass Lonely {}\n")
        status, findings = self.check()
        self.assertEqual("NOT_APPLICABLE", status)
        self.assertTrue(findings)

    def test_06_root_module(self):
        self.add_module("", main=61, test=2)
        status, findings = self.check()
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("build.gradle.kts:1: WARN module '(root)'" in f and "has 61 main files" in f for f in findings), findings)


if __name__ == "__main__":
    unittest.main()
