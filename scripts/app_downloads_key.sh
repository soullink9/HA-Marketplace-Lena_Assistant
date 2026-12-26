#!/usr/bin/env bash
# Prints the name GitHub keeps the app build's downloads under, from what the build asks for: the Gradle files,
# without the app's own version, which changes with every release while the libraries stay the same.
#
#   scripts/app_downloads_key.sh android      (the folder of the Gradle project)
#
# Used by .github/workflows/build.yml, which keeps the downloads, and release.yml, which only uses them.
set -euo pipefail
project="${1:?Usage: app_downloads_key.sh <the Gradle project folder>}"
asked_for=$(cat "$project/settings.gradle.kts" "$project/build.gradle.kts" "$project/app/build.gradle.kts" \
  | sed -E '/^ *version(Code|Name) = /d')
echo "app-downloads-$(sha256sum <<< "$asked_for" | cut -c1-16)"
