#!/usr/bin/env bash
# Runs whole conversations with her in the car and on a watch (OnTheGo.kt) away from Android, with a made-up
# microphone, voice and Home Assistant: when she listens again, when it's over, and what happens when her voice or
# the connection fails partway. Plain Kotlin with coroutines, so it runs on any computer with Gradle (its own Kotlin
# compiler and coroutines, as commands_check does).
#
#   tests/app/onthego_check/run.sh        (nothing is downloaded)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../../.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
src="$repo/android/app/src/main/kotlin/io/github/soullink9/lena"
sources=("$src/OnTheGo.kt" "$src/Goodbye.kt" "$src/Sentences.kt" "$here/OnTheGoCheck.kt")

if command -v gradle >/dev/null; then
  lib="$(cd "$(dirname "$(readlink -f "$(command -v gradle)")")/../lib" && pwd)"
  lib_jar() { find "$lib" -maxdepth 1 -name "$1-[0-9]*.jar" | head -1; }
  stdlib="$(lib_jar kotlin-stdlib)"
  coroutines="$(lib_jar kotlinx-coroutines-core-jvm)"
  compiler="$(lib_jar kotlin-compiler-embeddable):$stdlib:$(lib_jar kotlin-script-runtime):$(lib_jar kotlin-reflect)"
  compiler="$compiler:$(lib_jar kotlin-daemon-embeddable):$(lib_jar trove4j):$(lib_jar annotations):$coroutines"
  java -cp "$compiler" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -nowarn -no-stdlib -no-reflect \
    -classpath "$stdlib:$coroutines" "${sources[@]}" -d "$work/classes" 2>&1 | grep -v "^warning" || true
  java -cp "$work/classes:$stdlib:$coroutines" OnTheGoCheckKt
else
  echo "Gradle isn't installed here; skipping the on-the-go check (CI runs it)." >&2
  exit 0
fi
