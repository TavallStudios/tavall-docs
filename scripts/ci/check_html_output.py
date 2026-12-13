#!/usr/bin/env python3
"""Validate a portable report, a Workflow manifest, or both."""
import argparse
import json
from pathlib import Path
from tavall_lint.rules_html_output import check, manifest_errors, POINT

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('html', type=Path, nargs='?')
parser.add_argument('--manifest', type=Path)
parser.add_argument('--output-point')
parser.add_argument('--changed', action='append', default=[])
args = parser.parse_args()
if not args.html and (not args.manifest or args.changed or args.output_point):
    parser.error('provide a report or a standalone --manifest')
try:
    manifest = json.loads(args.manifest.read_text()) if args.manifest else None
    errors = check(args.html.read_text(), args.changed, manifest, args.output_point) if args.html else {
        POINT: manifest_errors(manifest)}
except (OSError, ValueError) as error:
    parser.error(str(error))
print(json.dumps(errors, indent=2))
raise SystemExit(int(any(errors.values())))
