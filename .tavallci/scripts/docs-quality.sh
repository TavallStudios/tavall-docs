#!/bin/sh
set -eu
python3 --version
# Thread trailer check: warn-only for the first release (never blocks).
base="${TAVALL_CI_BASE_REF:-HEAD~1}"
if git rev-parse --verify -q "${base}" >/dev/null 2>&1; then
    python3 scripts/ci/check_thread_trailer.py --git-range "${base}..HEAD" --warn-only || true
fi
exec bash scripts/ci/verify all
