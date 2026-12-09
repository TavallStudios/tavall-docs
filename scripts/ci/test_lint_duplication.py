"""Behavioral tests for the dup.* duplication rule family (Docs #199).

Mirrors test_lint_shadow.py: fixture repositories are real git repos in temp
dirs, engines run through lint_shadow.evaluate, and autofixes run through
apply_duplication_fixes plus one end-to-end ``check --fix`` run.
"""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from lint_shadow import evaluate, run
from tavall_lint.rules_duplication import apply_duplication_fixes


def _clone_body(var: str, total: str) -> str:
    # Structurally varied statements: identical across files after normalization
    # (only identifiers differ), but no 40-token window repeats within one file.
    lines = [
        f"    int {total} = {var} + 1;",
        f"    {total} += {var};",
        f"    {total} = {total} * 2 - {var};",
        f"    if ({total} > {var}) {total}++;",
        f"    {total} = Math.max({total}, {var});",
        f"    {total} -= 1;",
        f"    {total} = {total} / 2 + {var};",
        f"    for (int i = 0; i < 2; i++) {total} += i;",
        f"    {total} = (int) ({total} + {var} * 3);",
        f"    while ({total} < {var}) {total}++;",
        f"    {total} = -{total} + {var};",
        f"    return {total};",
    ]
    return "\n".join(lines)


class DuplicationLintTest(unittest.TestCase):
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
            "id": "dup.fixture",
            "lifecycle": "binding-ready",
            "policyStatus": "approved",
            "engine": "dup-code-clone-blocks",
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

    def put(self, rel: str, content) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        self.git("add", rel)
        return path

    def check(self, engine: str):
        return evaluate(self.root, self.rule | {"engine": engine})

    def test_01_code_clone_blocks(self):
        a = self.put(
            "src/main/java/org/tavall/A.java",
            "package org.tavall;\nclass A {\n  int run(int value) {\n" + _clone_body("value", "total") + "\n  }\n}\n",
        )
        b = self.put(
            "src/main/java/org/tavall/B.java",
            "package org.tavall;\nclass B {\n  int other(int input) {\n" + _clone_body("input", "sum") + "\n  }\n}\n",
        )
        status, findings = self.check("dup-code-clone-blocks")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("src/main/java/org/tavall/B.java:") and "A.java" in f for f in findings), findings)

        # Negative: one file only, and a test-tree copy is excluded.
        (self.root / "src/main/java/org/tavall/B.java").unlink()
        self.git("rm", "-q", "--cached", "src/main/java/org/tavall/B.java")
        self.put(
            "src/test/java/org/tavall/BTestCopy.java",
            "package org.tavall;\nclass BTestCopy {\n  int other(int input) {\n" + _clone_body("input", "sum") + "\n  }\n}\n",
        )
        self.assertEqual("PASS", self.check("dup-code-clone-blocks")[0])
        self.assertTrue(a.is_file() and b.is_file() is False)

    def test_02_java_type_name_across_modules(self):
        self.put("settings.gradle.kts", 'include(":mod-a")\ninclude(":mod-b")\n')
        self.put("mod-a/src/main/java/org/tavall/Widget.java", "package org.tavall;\npublic class Widget {}\n")
        self.assertEqual("PASS", self.check("dup-java-type-name-across-modules")[0])
        self.put("mod-b/src/main/java/org/tavall/Widget.java", "package org.tavall;\npublic class Widget {}\n")
        status, findings = self.check("dup-java-type-name-across-modules")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("mod-b" in f and "mod-a" in f for f in findings), findings)

    def test_03_http_route_mapping(self):
        self.put(
            "src/main/java/org/tavall/ItemController.java",
            "package org.tavall;\n"
            '@RequestMapping("/items")\n'
            "class ItemController {\n"
            '  @GetMapping("/all")\n'
            "  void all() {}\n"
            "}\n",
        )
        self.assertEqual("PASS", self.check("dup-http-route-mapping")[0])
        self.put(
            "src/main/java/org/tavall/OtherController.java",
            "package org.tavall;\n"
            "class OtherController {\n"
            '  @GetMapping("/items/all")\n'
            "  void allAgain() {}\n"
            "}\n",
        )
        status, findings = self.check("dup-http-route-mapping")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("GET /items/all" in f for f in findings), findings)

    def test_04_config_keys(self):
        self.put("app.properties", "alpha=1\nbeta=2\n")
        self.put("app.json", '{\n  "alpha": 1,\n  "beta": 2\n}\n')
        self.put("app.toml", "[tool]\nalpha = 1\nbeta = 2\n")
        self.assertEqual("PASS", self.check("dup-config-keys")[0])

        self.put("app.properties", "alpha=1\nbeta=2\nalpha=3\n")
        status, findings = self.check("dup-config-keys")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("app.properties:1:" in f and "last value at line 3" in f for f in findings), findings)

        self.put("app.json", '{\n  "alpha": 1,\n  "alpha": 2\n}\n')
        status, findings = self.check("dup-config-keys")
        self.assertTrue(any("app.json:3:" in f for f in findings), findings)

        self.put("app.toml", "[tool]\nalpha = 1\nalpha = 2\n")
        status, findings = self.check("dup-config-keys")
        self.assertTrue(any("app.toml:3:" in f for f in findings), findings)

    def test_05_gradle_dependency_and_include(self):
        self.put(
            "build.gradle.kts",
            'dependencies {\n    implementation("g:a:1")\n    implementation("g:b:2")\n}\n',
        )
        self.put("settings.gradle.kts", 'include(":a")\ninclude(":b")\n')
        self.assertEqual("PASS", self.check("dup-gradle-dependency-and-include")[0])

        self.put(
            "build.gradle.kts",
            'dependencies {\n    implementation("g:a:1")\n    implementation("g:b:2")\n    implementation("g:a:1")\n}\n',
        )
        status, findings = self.check("dup-gradle-dependency-and-include")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("g:a:1" in f for f in findings), findings)

        self.put("settings.gradle.kts", 'include(":a")\ninclude(":b", ":a")\n')
        status, findings = self.check("dup-gradle-dependency-and-include")
        self.assertTrue(any("include ':a'" in f for f in findings), findings)

    def test_06_ci_source_pins(self):
        self.put(
            ".tavallci/ci.yaml",
            "source:\n  pins:\n    - TavallStudios/one\n    - TavallStudios/two\n",
        )
        self.assertEqual("PASS", self.check("dup-ci-source-pins")[0])
        self.put(
            ".tavallci/ci.yaml",
            "source:\n  pins:\n    - TavallStudios/one\n    - TavallStudios/two\n    - TavallStudios/one\n",
        )
        status, findings = self.check("dup-ci-source-pins")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(".tavallci/ci.yaml:5:" in f for f in findings), findings)

    def test_07_java_imports(self):
        self.put(
            "src/main/java/org/tavall/Clean.java",
            "package org.tavall;\nimport java.util.List;\nimport java.util.Map;\nclass Clean {}\n",
        )
        self.assertEqual("PASS", self.check("dup-java-imports")[0])
        self.put(
            "src/main/java/org/tavall/Clean.java",
            "package org.tavall;\nimport java.util.List;\nimport java.util.Map;\nimport java.util.List;\nclass Clean {}\n",
        )
        status, findings = self.check("dup-java-imports")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("src/main/java/org/tavall/Clean.java:4:") for f in findings), findings)

    def test_08_doc_headings_and_paragraphs(self):
        long_paragraph = (
            "This shared paragraph explains the canonical setup procedure in enough detail "
            "that two documents quoting it verbatim clearly duplicate the same guidance text. "
            "Keeping a single canonical copy prevents the two copies from drifting apart over time."
        )
        self.assertGreaterEqual(len(long_paragraph), 200)
        self.put("docs/guide.md", "# Guide\n\n## Setup\n\nUnique intro text.\n\n## Usage\n\nMore text.\n")
        self.assertEqual("PASS", self.check("dup-doc-headings-and-paragraphs")[0])

        self.put("docs/guide.md", "# Guide\n\n## Setup\n\nUnique intro text.\n\n## Usage\n\nMore text.\n\n## Setup\n\nRepeated heading.\n")
        status, findings = self.check("dup-doc-headings-and-paragraphs")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("duplicate heading 'Setup'" in f for f in findings), findings)

        self.put("docs/a.md", f"# A\n\n{long_paragraph}\n")
        self.put("docs/b.md", f"# B\n\n{long_paragraph}\n")
        status, findings = self.check("dup-doc-headings-and-paragraphs")
        self.assertTrue(any("docs/b.md:" in f and "docs/a.md:" in f for f in findings), findings)

    def test_09_plugin_skill_agent_ids(self):
        self.put("plugins/one/skills/alpha/SKILL.md", "---\nname: alpha\n---\n# Alpha\n")
        self.put("plugins/one/agents/worker/AGENT.md", "---\nid: worker-one\n---\n# Worker\n")
        self.put("plugins/one/registry.yaml", "agents:\n  - id: worker-two\n")
        self.assertEqual("PASS", self.check("dup-plugin-skill-agent-ids")[0])

        self.put("plugins/two/skills/alpha-copy/SKILL.md", "---\nname: alpha\n---\n# Alpha copy\n")
        status, findings = self.check("dup-plugin-skill-agent-ids")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("duplicate skill name 'alpha'" in f for f in findings), findings)

        self.put("plugins/two/agents/worker-copy/AGENT.md", "---\nid: worker-one\n---\n# Worker copy\n")
        status, findings = self.check("dup-plugin-skill-agent-ids")
        self.assertTrue(any("duplicate agent id 'worker-one'" in f for f in findings), findings)

    def test_10_workflow_manifest_ids(self):
        self.put("a/workflow.json", '{\n  "id": "wf-one",\n  "name": "One"\n}\n')
        self.assertEqual("PASS", self.check("dup-workflow-manifest-ids")[0])
        self.put("b/tavall-workflow.json", '{\n  "workflows": [\n    {"id": "wf-one"}\n  ]\n}\n')
        status, findings = self.check("dup-workflow-manifest-ids")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("duplicate workflow id 'wf-one'" in f for f in findings), findings)

    def test_11_test_bodies(self):
        body_a = "assertEquals(expectedValue, service.computeResult(inputValue)); assertTrue(resultFlag);"
        body_b = "assertEquals(otherExpected, service.differentCall(argument, true)); assertFalse(otherFlag); fail(fixtureMessage);"
        self.put(
            "src/test/java/org/tavall/SampleTest.java",
            "package org.tavall;\n"
            "class SampleTest {\n"
            f"  @Test void firstTest() {{ {body_a} }}\n"
            f"  @Test void secondTest() {{ {body_b} }}\n"
            "}\n",
        )
        self.assertEqual("PASS", self.check("dup-test-bodies")[0])

        body_a_copy = "assertEquals(want, service.calculate(given)); assertTrue(flag);"
        self.put(
            "src/test/java/org/tavall/SampleTest.java",
            "package org.tavall;\n"
            "class SampleTest {\n"
            f"  @Test void firstTest() {{ {body_a} }}\n"
            f"  @Test void secondTest() {{ {body_a_copy} }}\n"
            f"  @Test void firstTest() {{ {body_b} }}\n"
            "}\n",
        )
        status, findings = self.check("dup-test-bodies")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("body identical to 'firstTest'" in f for f in findings), findings)
        self.assertTrue(any("duplicate @Test method name 'firstTest'" in f for f in findings), findings)

    def test_12_lint_inventory(self):
        def entry(rid, title, engine):
            return {"id": rid, "title": title, "engine": engine, "scope": "All applicable repositories"}

        clean = {"rules": [entry("a.one", "One", "eng-one"), entry("a.two", "Two", "eng-two")]}
        self.put("docs/quality/tavall-lint-rules.json", json.dumps(clean) + "\n")
        self.assertEqual("PASS", self.check("dup-lint-inventory")[0])

        dirty = {"rules": [
            entry("a.one", "One", "eng-one"),
            entry("a.one", "One copy", "eng-copy"),
            entry("a.two", "One", "eng-two"),
            entry("a.three", "Three", "eng-one"),
        ]}
        self.put("docs/quality/tavall-lint-rules.json", json.dumps(dirty) + "\n")
        status, findings = self.check("dup-lint-inventory")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any("duplicate rule id 'a.one'" in f for f in findings), findings)
        self.assertTrue(any("identical rule titles" in f for f in findings), findings)
        self.assertTrue(any("share engine 'eng-one'" in f for f in findings), findings)

    def test_13_binary_assets(self):
        payload = b"x" * 5000
        self.put("img/a.png", payload)
        self.assertEqual("PASS", self.check("dup-binary-assets")[0])
        self.put("img/b.png", b"y" * 5000)
        self.assertEqual("PASS", self.check("dup-binary-assets")[0])
        self.put("img/b.png", payload)
        status, findings = self.check("dup-binary-assets")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(f.startswith("img/b.png:1:") and "img/a.png" in f for f in findings), findings)

    def test_14_ignore_file_lines(self):
        self.put(".gitignore", "# comment\n# comment\nbuild/\ndist/\n")
        self.assertEqual("PASS", self.check("dup-ignore-file-lines")[0])
        self.put(".gitignore", "# comment\nbuild/\ndist/\nbuild/\n")
        status, findings = self.check("dup-ignore-file-lines")
        self.assertEqual("FINDINGS", status)
        self.assertTrue(any(".gitignore:4:" in f for f in findings), findings)

    def test_15_autofix_properties_keeps_last_gradle_and_settings(self):
        props = self.put("app.properties", "alpha=old\nbeta=keep\nalpha=new\n")
        applied = apply_duplication_fixes(self.root, [Path("app.properties")])
        self.assertEqual(1, len(applied))
        self.assertEqual("beta=keep\nalpha=new\n", props.read_text(encoding="utf-8"))
        self.assertEqual([], apply_duplication_fixes(self.root, [Path("app.properties")]))

        build = self.put(
            "build.gradle.kts",
            'dependencies {\n    implementation("g:a:1")\n    implementation("g:b:2")\n    implementation("g:a:1")\n}\n',
        )
        applied = apply_duplication_fixes(self.root, [Path("build.gradle.kts")])
        self.assertEqual(1, len(applied))
        self.assertEqual(
            'dependencies {\n    implementation("g:a:1")\n    implementation("g:b:2")\n}\n',
            build.read_text(encoding="utf-8"),
        )

        settings = self.put("settings.gradle.kts", 'include(":a")\ninclude(":b", ":a")\ninclude(":a")\n')
        applied = apply_duplication_fixes(self.root, [Path("settings.gradle.kts")])
        self.assertEqual(1, len(applied))
        self.assertEqual('include(":a")\ninclude(":b")\n', settings.read_text(encoding="utf-8"))

    def test_16_autofix_ci_pins_imports_and_ignore_lines(self):
        ci = self.put(
            ".tavallci/ci.yaml",
            "source:\n  pins:\n    - TavallStudios/one\n    - TavallStudios/two\n    - TavallStudios/one\n",
        )
        applied = apply_duplication_fixes(self.root, [Path(".tavallci/ci.yaml")])
        self.assertEqual(1, len(applied))
        self.assertEqual(
            "source:\n  pins:\n    - TavallStudios/one\n    - TavallStudios/two\n",
            ci.read_text(encoding="utf-8"),
        )

        # Same repository but not byte-identical line: reported, never auto-removed.
        ci2 = self.put(
            ".tavallci/ci.yaml",
            "source:\n  pins:\n    - TavallStudios/one\n    - TavallStudios/two\n    - TavallStudios/one # again\n",
        )
        self.assertEqual("FINDINGS", self.check("dup-ci-source-pins")[0])
        self.assertEqual([], apply_duplication_fixes(self.root, [Path(".tavallci/ci.yaml")]))
        self.assertIn("# again", ci2.read_text(encoding="utf-8"))

        java = self.put(
            "src/main/java/org/tavall/Clean.java",
            "package org.tavall;\nimport java.util.List;\nimport java.util.Map;\nimport java.util.List;\nclass Clean {}\n",
        )
        applied = apply_duplication_fixes(self.root, [Path("src/main/java/org/tavall/Clean.java")])
        self.assertEqual(1, len(applied))
        self.assertEqual(
            "package org.tavall;\nimport java.util.List;\nimport java.util.Map;\nclass Clean {}\n",
            java.read_text(encoding="utf-8"),
        )

        ignore = self.put(".gitignore", "# keep\nbuild/\ndist/\nbuild/\n")
        applied = apply_duplication_fixes(self.root, [Path(".gitignore")])
        self.assertEqual(1, len(applied))
        self.assertEqual("# keep\nbuild/\ndist/\n", ignore.read_text(encoding="utf-8"))

    def test_17_report_only_rules_have_no_autofix_and_check_fix_e2e(self):
        # JSON/TOML config duplicates are report-only: fixer must not touch them.
        js = self.put("app.json", '{\n  "alpha": 1,\n  "alpha": 2\n}\n')
        self.assertEqual([], apply_duplication_fixes(self.root, [Path("app.json")]))
        self.assertIn('"alpha": 2', js.read_text(encoding="utf-8"))

        # End-to-end: check --fix applies dup fixes then reports clean.
        self.put(
            "src/main/java/org/tavall/Clean.java",
            "package org.tavall;\nimport java.util.List;\nimport java.util.List;\nclass Clean {}\n",
        )
        buf = StringIO()
        with redirect_stdout(buf):
            code = run([
                "check", "--mode", "shadow", "--target", str(self.root), "--no-baseline",
                "--rule", "dup.java-imports", "--fix",
            ])
        self.assertEqual(0, code)
        self.assertEqual("PASS", self.check("dup-java-imports")[0])
        self.assertIn("fixesApplied", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
