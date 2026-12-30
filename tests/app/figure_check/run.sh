#!/usr/bin/env bash
# Checks her 3D figure away from Android and without a model: where she is and flies on every screen, what she
# does with her words, how she comes and goes, where she hides, how her mouth follows her voice, and when a device gives up on a model (Figure.kt, FigureActs.kt, FigureTravel.kt, FigureNooks.kt, FigureWays.kt, Dots.kt); and, in Node when it's installed, which
# expressions go with how she feels (assets/figure/figure.js) and that the bundled engine is whole.
#
#   tests/app/figure_check/run.sh        (nothing is downloaded; needs kotlinc or Gradle)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
src="$repo/android/app/src/main/kotlin/io/github/soullink9/lena"
sources=("$src/Figure.kt" "$src/FigureActs.kt" "$src/FigureTravel.kt" "$src/FigureNooks.kt" "$src/FigureWays.kt" "$src/Presence.kt" "$src/Dots.kt" "$here/FigureCheck.kt")

if command -v node >/dev/null; then
  # As the page loads them: modules, whatever Node makes of a folder without a package.json.
  mkdir "$work/figure"
  cp -r "$repo/android/app/src/main/assets/figure/." "$work/figure/"
  echo '{"type": "module"}' > "$work/package.json"
  cp "$here/figure_check.mjs" "$work/"
  node "$work/figure_check.mjs"
else
  echo "Node isn't installed here; skipping the page's part of the figure check (GitHub's runner has it)." >&2
fi

if command -v kotlinc >/dev/null; then
  kotlinc -nowarn "${sources[@]}" -include-runtime -d "$work/check.jar" 2>&1 | grep -v "^warning" || true
  java -jar "$work/check.jar"
elif command -v gradle >/dev/null; then
  lib="$(cd "$(dirname "$(readlink -f "$(command -v gradle)")")/../lib" && pwd)"
  lib_jar() { find "$lib" -maxdepth 1 -name "$1-[0-9]*.jar" | head -1; }
  stdlib="$(lib_jar kotlin-stdlib)"
  compiler="$(lib_jar kotlin-compiler-embeddable):$stdlib:$(lib_jar kotlin-script-runtime):$(lib_jar kotlin-reflect)"
  compiler="$compiler:$(lib_jar kotlin-daemon-embeddable):$(lib_jar trove4j):$(lib_jar annotations):$(lib_jar kotlinx-coroutines-core-jvm)"
  java -cp "$compiler" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -nowarn -no-stdlib -no-reflect \
    -classpath "$stdlib" "${sources[@]}" -d "$work/classes" 2>&1 | grep -v "^warning" || true
  java -cp "$work/classes:$stdlib" FigureCheckKt
else
  echo "Neither kotlinc nor Gradle is installed here; skipping the figure check (CI runs it)." >&2
  exit 0
fi
