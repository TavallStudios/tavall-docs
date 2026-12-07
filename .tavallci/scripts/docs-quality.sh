#!/bin/sh
set -eu
python3 --version
exec bash scripts/ci/verify all
