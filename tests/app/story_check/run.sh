#!/usr/bin/env bash
# Checks how a story is told (Teller.kt) away from Android: paragraph after paragraph with the next one's sound made
# ahead, stopping in the middle and going on with the same sentence, waiting for one that's still being written, and
# what someone says in the middle of it. Plain Kotlin, so it runs on any computer with kotlinc or Gradle (Gradle's own
# Kotlin compiler, as commands_check does).
#
#   tests/app/story_check/run.sh        (nothing is downloaded)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
src="$repo/android/app/src/main/kotlin/io/github/soullink9/lena"
sources=("$src/Teller.kt" "$src/CutIn.kt" "$here/StoryCheck.kt")

if command -v kotlinc >/dev/null; then
  coroutines="$(cd "$(dirname "$(readlink -f "$(command -v kotlinc)")")/../lib" && pwd)/kotlinx-coroutines-core-jvm.jar"
  kotlinc -nowarn -classpath "$coroutines" "${sources[@]}" -include-runtime -d "$work/check.jar" 2>&1 | grep -v "^warning" || true
  java -cp "$work/check.jar:$coroutines" StoryCheckKt
elif command -v gradle >/dev/null; then
  lib="$(cd "$(dirname "$(readlink -f "$(command -v gradle)")")/../lib" && pwd)"
  lib_jar() { find "$lib" -maxdepth 1 -name "$1-[0-9]*.jar" | head -1; }
  stdlib="$(lib_jar kotlin-stdlib)"
  coroutines="$(lib_jar kotlinx-coroutines-core-jvm)"
  compiler="$(lib_jar kotlin-compiler-embeddable):$stdlib:$(lib_jar kotlin-script-runtime):$(lib_jar kotlin-reflect)"
  compiler="$compiler:$(lib_jar kotlin-daemon-embeddable):$(lib_jar trove4j):$(lib_jar annotations):$coroutines"
  java -cp "$compiler" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -nowarn -no-stdlib -no-reflect \
    -classpath "$stdlib:$coroutines" "${sources[@]}" -d "$work/classes" 2>&1 | grep -v "^warning" || true
  java -cp "$work/classes:$stdlib:$coroutines" StoryCheckKt
else
  echo "Neither kotlinc nor Gradle is installed here; skipping the story check (CI runs it)." >&2
  exit 0
fi
