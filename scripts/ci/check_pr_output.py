#!/usr/bin/env python3
"""Run pr.output-schema-by-type and pr.inline-photo-visual-verification against one pull request.

  check_pr_output.py --pr TavallStudios/tavall-web#123
  check_pr_output.py --body-file body.md [--files changed.txt] [--comment-file c.md ...]

`--pr` reads the body, changed files and comments through the authenticated `gh` CLI.
Exit 0 = PASS or NOT_APPLICABLE, 1 = FINDINGS, 2 = usage or read error.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tavall_lint.rules_pr_output import (  # noqa: E402
    inline_photo_problems,
    output_schema_problems,
    parse_files,
    requires_visual_verification,
)

PR_REF = re.compile(r"^([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)$")


def fetch_pr(ref: str) -> tuple[str, list[str], list[str]]:
    match = PR_REF.fullmatch(ref)
    if not match:
        raise ValueError("--pr must look like owner/repo#number")
    repo, number = match.groups()
    out = subprocess.run(["gh", "pr", "view", number, "-R", repo, "--json", "body,files,comments"],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    return (data.get("body") or "", [f["path"] for f in data.get("files") or []],
            [c.get("body") or "" for c in data.get("comments") or []])


def evaluate(body: str, changed: list[str], comments: list[str]) -> dict[str, dict]:
    schema = output_schema_problems(body, changed)
    report = {"pr.output-schema-by-type": {"status": "FINDINGS" if schema else "PASS", "findings": schema}}
    if requires_visual_verification(body, changed):
        photo = inline_photo_problems(body, comments)
        report["pr.inline-photo-visual-verification"] = {"status": "FINDINGS" if photo else "PASS", "findings": photo}
    else:
        report["pr.inline-photo-visual-verification"] = {"status": "NOT_APPLICABLE", "findings": []}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pr")
    parser.add_argument("--body-file")
    parser.add_argument("--files")
    parser.add_argument("--comment-file", action="append", default=[])
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        if args.pr:
            body, changed, comments = fetch_pr(args.pr)
        elif args.body_file:
            body = Path(args.body_file).read_text(encoding="utf-8")
            changed = parse_files(Path(args.files).read_text(encoding="utf-8")) if args.files else []
            comments = [Path(p).read_text(encoding="utf-8") for p in args.comment_file]
        else:
            parser.error("give --pr or --body-file")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"check_pr_output: {error}", file=sys.stderr)
        return 2
    report = evaluate(body, changed, comments)
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        for rule, result in report.items():
            print(f"{result['status']:<15} {rule}")
            for finding in result["findings"]:
                print(f"  - {finding}")
    return 1 if any(r["status"] == "FINDINGS" for r in report.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
