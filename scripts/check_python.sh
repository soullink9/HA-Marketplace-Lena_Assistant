#!/usr/bin/env bash
# ruff on all of the repository's Python: lint, then formatting (it changes nothing; run `ruff format` yourself).
# Installs ruff from requirements-ci.txt, pinned by version and hash, so every runner checks with the same ruff.
#
#   scripts/check_python.sh
#
# Used by the workflows on Gitea (.gitea/workflows/test.yml, release.yml) and GitHub (ci.yml, release.yml).
# It pip installs, so run it in a container or a virtualenv.
set -euo pipefail
cd "$(dirname "$0")/.."
export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
python -m pip install -q --require-hashes --only-binary=:all: -r requirements-ci.txt
ruff check .
ruff format --check .
