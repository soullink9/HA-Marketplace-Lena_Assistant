#!/usr/bin/env bash
# Installs the Android SDK the app's build needs, straight from Google, for a runner that doesn't have one (the
# Gitea runner's jobs run in the official gradle:9.9.4-jdk21 image, which has Gradle and a JDK but no SDK).
#
#   scripts/android_sdk.sh            (installs into $ANDROID_HOME, default /opt/android-sdk)
#
# Every part is downloaded from dl.google.com by curl and checked against its SHA-256 before it's unpacked. Google's
# sdkmanager isn't used for that: it takes a download that was cut off for a whole one, then stops with "Error reading
# Zip content from a SeekableByteChannel", and it doesn't check what it got against Google's checksum. It only accepts
# the licences here. Nothing comes from GitHub.
#
# The platform is Android 17's (compileSdk 37.0). From Android 17 on, Google names each platform with its minor level:
# android-37.0, and there is no android-37. The app's build.gradle.kts names the same minor level, so Gradle uses this
# platform. The build tools are the version the Android Gradle Plugin asks for. If a newer plugin asks for another one,
# it fetches that by itself during the build, unchecked, so change the version here with the plugin's.
#
# To move to newer parts: the command-line tools' Linux file name and SHA-256 are on developer.android.com/studio
# ("Command line tools only"). The other files are named, with a SHA-1, in
# https://dl.google.com/android/repository/repository2-3.xml: check the file against that, then put its SHA-256 here.
# A newer platform also needs its details in package.xml below.
set -euo pipefail
sdk="${ANDROID_HOME:-/opt/android-sdk}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# part <where it goes in the SDK> <Google's file> <its SHA-256>
part() {
  local to="$sdk/$1" zip="$2" sha256="$3"
  if [ -e "$to" ]; then echo "$1 is already there"; return; fi
  if ! curl -fsSL --retry 3 --retry-all-errors -o "$work/$zip" "https://dl.google.com/android/repository/$zip"; then
    echo "::error::$zip didn't download completely from dl.google.com (curl says why above)"
    exit 1
  fi
  if ! echo "$sha256  $work/$zip" | sha256sum -c -; then
    echo "::error::$zip isn't the file Google publishes ($(stat -c %s "$work/$zip") bytes arrived), so it isn't installed"
    exit 1
  fi
  mkdir "$work/unpacked"
  unzip -q "$work/$zip" -d "$work/unpacked"
  mkdir -p "$(dirname "$to")"
  mv "$work/unpacked"/* "$to"   # each of Google's zips holds one folder
  rm -r "$work/unpacked" "$work/$zip"
}

part cmdline-tools/latest commandlinetools-linux-15859902_latest.zip \
  4e4c464f145a7512b57d088ac6c278c03c9eea610886b35a5e0804e74eedf583
part platforms/android-37.0 platform-37.0_r02.zip \
  840b23e827f96e64aea4c89a1194aac3dc5f6bad37edb231c5c795d890330e8d
part build-tools/36.0.0 build-tools_r36_linux.zip \
  5d9ac77fb6ff43d9da518a337b4fcf8f9097113df531d99ccefe80ef7ce8250b
part platform-tools platform-tools_r37.0.4-linux.zip \
  dc3b78d8707b2163a510bc6a4715315e7735df71282d5112544fceeb96ad9ec8

# sdkmanager would have written this next to the platform. Without it the Android Gradle Plugin takes the platform for
# android-37, not 37.0, and downloads it a second time during the build.
cat > "$sdk/platforms/android-37.0/package.xml" <<'XML'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<common:repository xmlns:common="http://schemas.android.com/repository/android/common/02"
    xmlns:sdk="http://schemas.android.com/sdk/android/repo/repository2/04"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <localPackage path="platforms;android-37.0" obsolete="false">
    <type-details xsi:type="sdk:platformDetailsType">
      <api-level>37.0</api-level>
      <codename></codename>
      <extension-level>22</extension-level>
      <base-extension>true</base-extension>
      <layoutlib api="15"/>
    </type-details>
    <revision><major>2</major></revision>
    <display-name>Android SDK Platform 37.0</display-name>
  </localPackage>
</common:repository>
XML

# The licences must be accepted once per SDK, or Gradle refuses to build. (yes stops when sdkmanager has read
# enough, which isn't a failure.)
{ yes || true; } | "$sdk/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$sdk" --licenses > /dev/null
echo "Android SDK ready in $sdk"
