"""Unit tests for pr.output-schema-by-type and pr.inline-photo-visual-verification."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_pr_output import evaluate  # noqa: E402
from tavall_lint.ast_helpers import RepoSnapshot  # noqa: E402
from tavall_lint.rules_pr_output import (  # noqa: E402
    PR_OUTPUT_SCHEMAS,
    check_pr_inline_photo_visual_verification,
    check_pr_output_schema_by_type,
    inline_photo_problems,
    is_ui_path,
    output_schema_problems,
    pr_context,
    requires_visual_verification,
)

HEAD = "0123456789abcdef0123456789abcdef01234567"
BASE = "https://github.com/TavallStudios/tavall-web/blob/" + HEAD + "/evidence/"
DESKTOP = BASE + "workspace-tools-desktop-1440x900.png?raw=true"
MOBILE = BASE + "workspace-tools-mobile-390x844.png?raw=true"

UI_BODY = f"""PR-Output-Type: ui-frontend

## Summary
Fix Workspace tools card layout.

## Changes
- Cards wrap at narrow widths.

## Tests
- tested-head: {HEAD}
- preview-url: https://preview.tavall.org/workspace

## Visual verification
![Workspace tools desktop 1440x900]({DESKTOP})
![Workspace tools mobile 390x844]({MOBILE})

- layout-geometry: overflow=0 overlap=0
- vision-inspection: PASS workspace-tools-desktop-1440x900.png workspace-tools-mobile-390x844.png
"""


def body_for(kind: str) -> str:
    schema = PR_OUTPUT_SCHEMAS[kind]
    lines = [f"PR-Output-Type: {kind}", ""]
    lines += [f"## {s}\nText.\n" for s in schema["sections"]]
    lines += [f"- {k}: {HEAD if k == 'tested-head' else 'value ' + k}" for k in schema["keys"]]
    return "\n".join(lines) + "\n"


class OutputSchemaTest(unittest.TestCase):
    def test_every_type_passes_with_its_sections_and_keys(self):
        for kind in PR_OUTPUT_SCHEMAS:
            with self.subTest(kind=kind):
                self.assertEqual([], output_schema_problems(body_for(kind)))

    def test_missing_type_and_unknown_type(self):
        self.assertIn("PR-Output-Type", output_schema_problems("## Summary\nx\n")[0])
        self.assertIn("unknown PR output type", output_schema_problems("PR-Output-Type: misc\n")[0])

    def test_missing_section_key_and_placeholder_are_findings(self):
        body = body_for("backend-service").replace("## Tests\nText.\n", "").replace(
            "- regression-baseline: value regression-baseline", "- regression-baseline: TBD")
        findings = output_schema_problems(body)
        self.assertIn("backend-service: missing `## Tests` section", findings)
        self.assertTrue(any("placeholder value `TBD`" in f for f in findings))

    def test_tested_head_must_be_a_full_sha(self):
        body = body_for("docs-rules").replace(HEAD, "abc1234")
        self.assertIn("`tested-head` must name the exact 40-character commit the evidence covers", output_schema_problems(body))

    def test_ui_path_diff_adds_ui_frontend_schema_to_other_types(self):
        findings = output_schema_problems(body_for("backend-service"), ["web/src/main/resources/static/app.css"])
        self.assertTrue(any(f.startswith("ui-frontend: missing `## Visual verification`") for f in findings))
        self.assertTrue(any("layout-geometry" in f for f in findings))

    def test_fenced_examples_do_not_count(self):
        body = "```\nPR-Output-Type: docs-rules\n```\n"
        self.assertIn("PR-Output-Type", output_schema_problems(body)[0])

    def test_ui_path_classification(self):
        for path in ("app/frontend/src/Card.ts", "web/src/main/resources/x.js", "docs/atlas/ATLAS.html",
                     "styles/site.scss", "web/src/main/java/WorkspacePage.java", "x/templates/Row.java"):
            self.assertTrue(is_ui_path(path), path)
        for path in ("scripts/ci/lint.py", "src/server.js", "docs/a.md", "web/src/test/x.css", "svc/Service.java"):
            self.assertFalse(is_ui_path(path), path)


class InlinePhotoTest(unittest.TestCase):
    def test_verified_inline_desktop_and_mobile_photos_pass(self):
        self.assertEqual([], inline_photo_problems(UI_BODY))
        self.assertEqual([], output_schema_problems(UI_BODY))

    def test_link_only_photo_list_is_rejected(self):
        body = UI_BODY.replace("![Workspace tools desktop 1440x900]", "[Workspace tools desktop 1440x900]").replace(
            "![Workspace tools mobile 390x844]", "[Workspace tools mobile 390x844]")
        findings = inline_photo_problems(body)
        self.assertTrue(findings[0].startswith("no inline screenshot"))
        self.assertTrue(any("link-only" in f for f in findings))

    def test_missing_mobile_viewport(self):
        body = UI_BODY.replace(f"![Workspace tools mobile 390x844]({MOBILE})\n", "")
        self.assertTrue(any("no mobile-viewport photo" in f for f in inline_photo_problems(body)))

    def test_overlap_or_overflow_blocks_merge(self):
        # Owner Image 8 (2026-12-13): overlapping card text and a horizontal scrollbar shipped.
        body = UI_BODY.replace("overflow=0 overlap=0", "overflow=1 overlap=6")
        self.assertIn("visual defect measured (overflow=1, overlap=6); fix the layout and recapture before merge",
                      inline_photo_problems(body))

    def test_missing_geometry_and_vision_attestation(self):
        body = "\n".join(line for line in UI_BODY.splitlines() if "layout-geometry" not in line and "vision-inspection" not in line)
        findings = inline_photo_problems(body)
        self.assertTrue(any("missing `- layout-geometry" in f for f in findings))
        self.assertTrue(any("missing `- vision-inspection" in f for f in findings))

    def test_vision_inspection_must_name_every_photo_and_fail_blocks(self):
        body = UI_BODY.replace(" workspace-tools-mobile-390x844.png\n", "\n")
        self.assertIn("`vision-inspection` does not name inline photo(s): workspace-tools-mobile-390x844.png",
                      inline_photo_problems(body))
        failed = UI_BODY.replace("vision-inspection: PASS", "vision-inspection: FAIL overlap in cards;")
        self.assertTrue(any("reported FAIL" in f for f in inline_photo_problems(failed)))

    def test_local_paths_are_not_pr_evidence(self):
        body = UI_BODY.replace(DESKTOP, "/home/ubuntu/shots/workspace-tools-desktop-1440x900.png")
        self.assertTrue(any("is a local path" in f for f in inline_photo_problems(body)))

    def test_html_img_and_evidence_comment_count(self):
        body = UI_BODY.split("## Visual verification")[0] + "## Visual verification\nSee evidence comment.\n"
        comment = (f'<img alt="desktop" src="{DESKTOP}">\n<img alt="mobile" src="{MOBILE}">\n'
                   "- layout-geometry: overflow=0 overlap=0\n"
                   "- vision-inspection: PASS workspace-tools-desktop-1440x900.png workspace-tools-mobile-390x844.png\n")
        self.assertEqual([], inline_photo_problems(body, [comment]))

    def test_media_exempt_needs_reason_and_skips(self):
        self.assertFalse(requires_visual_verification("PR-Output-Type: ui-frontend\nmedia-exempt: whitespace only\n", ["a.css"]))
        self.assertTrue(requires_visual_verification("PR-Output-Type: docs-rules\n", ["site/index.html"]))
        self.assertFalse(requires_visual_verification("PR-Output-Type: docs-rules\n", ["docs/a.md"]))


class EngineContextTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="lint-pr-output-"))
        (self.root / "README.md").write_text("# x\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        self.snap = RepoSnapshot(self.root)

    def write(self, name: str, text: str) -> str:
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_no_pr_context_is_not_applicable(self):
        self.assertIsNone(pr_context(self.snap, {}))

    def test_body_file_context_runs_both_engines(self):
        import os
        env = {"TAVALL_PR_BODY_FILE": self.write("body.md", UI_BODY.replace("overflow=0", "overflow=2")),
               "TAVALL_PR_FILES_FILE": self.write("files.json", json.dumps(["web/static/app.css"]))}
        saved = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            self.assertEqual("PASS", check_pr_output_schema_by_type(self.snap)[0])
            status, findings = check_pr_inline_photo_visual_verification(self.snap)
            self.assertEqual("FINDINGS", status)
            self.assertTrue(any("overflow=2" in f for f in findings))
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_github_event_context(self):
        event = self.write("event.json", json.dumps({"pull_request": {"body": body_for("docs-rules"), "base": {}}}))
        ctx = pr_context(self.snap, {"GITHUB_EVENT_PATH": event})
        self.assertEqual([], output_schema_problems(ctx.body, ctx.changed))

    def test_cli_report_shape(self):
        report = evaluate(body_for("docs-rules"), ["docs/a.md"], [])
        self.assertEqual("PASS", report["pr.output-schema-by-type"]["status"])
        self.assertEqual("NOT_APPLICABLE", report["pr.inline-photo-visual-verification"]["status"])


if __name__ == "__main__":
    unittest.main()
