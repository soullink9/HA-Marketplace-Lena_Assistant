#!/bin/sh
# Installs what requirements.txt lists, each package checked against its hash: all of it, or only the packages whose
# line starts with $1. For the Dockerfile, which installs the biggest ones in steps of their own.
#
#   sh install.sh [nvidia-cudnn]
set -eu
cd "$(dirname "$0")"
part=$(mktemp)
# A package is the line with its name and the indented lines under it (its hashes).
awk -v start="${1:-}" '/^[a-z0-9]/ { wanted = index($0, start) == 1 } wanted' requirements.txt > "$part"
if ! [ -s "$part" ]; then
  echo "requirements.txt has nothing that starts with ${1:-anything}" >&2
  exit 1
fi
pip install --no-deps --require-hashes --only-binary=:all: -r "$part"
rm "$part"
