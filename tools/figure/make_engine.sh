#!/usr/bin/env bash
# Makes the 3D engine in the app (android/app/src/main/assets/figure/engine/three.min.js): the parts of three.js that
# engine.js names, as one small file older web views can read too (three.js itself has no small build any more).
# Only for moving to a newer three.js; the file is in the repository, so building the app downloads nothing.
#
#   tools/figure/make_engine.sh        (needs Node; downloads three and esbuild from npm)
#
# To move to a newer version, change it here, run this, look at a model with tools/figure/preview.py, and change the
# version in THIRD_PARTY_NOTICES.md.
set -euo pipefail
three=0.188.0
esbuild=0.28.2
here="$(cd "$(dirname "$0")" && pwd)"
to="$here/../../android/app/src/main/assets/figure/engine"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cp "$here/engine.js" "$work/"
cd "$work"
npm init -y >/dev/null
npm install --silent --no-audit --no-fund --save-exact "three@$three" "esbuild@$esbuild"
npx esbuild engine.js --bundle --minify --format=esm --target=es2020 --legal-comments=inline --outfile=three.min.js
mkdir -p "$to"
cp three.min.js "$to/three.min.js"
cp node_modules/three/LICENSE "$to/three-LICENSE.txt"
echo "three.js $three: $(wc -c < "$to/three.min.js") bytes"
