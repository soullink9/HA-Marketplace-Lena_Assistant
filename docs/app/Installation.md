# Installation

[← Back to README](../../README.md)

Lena isn't on any app store. You build it in your own GitHub repository, signed with a key only you hold, and install the APK yourself.

## 1. Make your signing key (once)

Android only installs an update over an app signed with the same key, so you make one key and keep it forever.

On Linux or macOS (on Windows, use the Git Bash terminal that comes with Git for Windows), in an empty folder:

```sh
openssl req -x509 -newkey rsa:4096 -nodes -days 36500 -subj "/CN=Lena" \
  -keyout lena.key -out lena.crt
openssl pkcs12 -export -name lena -inkey lena.key -in lena.crt -out lena.jks
rm lena.key lena.crt
base64 -w0 lena.jks > lena.jks.b64
```

The second command asks for a password twice. On a Mac, use `base64 -i lena.jks -o lena.jks.b64` for the last line.

If you have Java installed, `keytool` works too:

```sh
keytool -genkeypair -keystore lena.jks -storetype PKCS12 -alias lena \
  -keyalg RSA -keysize 4096 -validity 36500 -dname "CN=Lena"
```

The key's alias must be `lena`, and the key password must match the keystore password (both commands above do this for you).

**Keep `lena.jks` and its password safe**, for example in your password manager. If you lose them, you'll have to uninstall Lena (and sign in again) before installing a build made with a new key. Delete `lena.jks.b64` once it's saved as a secret.

## 2. Add the secrets

In your repository: **Settings → Secrets and variables → Actions → New repository secret**.

| Secret | Value |
|---|---|
| `KEYSTORE_B64` | The full contents of `lena.jks.b64` |
| `KEYSTORE_PASSWORD` | The password you chose |

Without these, builds still work but are debug-signed with a throwaway key, and each one has to be uninstalled before the next will install. The build shows a warning when this happens.

## 3. Build

Every push to `main` builds the app. To build by hand: **Actions → Build APK → Run workflow**.

- **Test builds** (pushes to `main`) appear under the run's **Artifacts** as `lena-apk`, a zip holding `lena-<commit>.apk` and `SHA256SUMS`.
- **Releases** are built when you run **Actions → Release → Run workflow** with the version (or push a version tag). They appear under **Releases** with the APK attached directly. See [Development](../development/App.md#making-a-release).

If you keep your copy on your own Gitea and push-mirror it to GitHub, add the same two secrets to the Gitea repository too (**Settings → Actions → Secrets**): its release workflow signs the APK as well. See [CONTRIBUTING](../../CONTRIBUTING.md#releasing).

## 4. Install

Download the APK on your phone and open it. Android asks once to allow installs from your browser or file manager.

To check the file, compare its SHA-256 with the `SHA256SUMS` file from the same build.

Lena needs **Android 11** or newer, on a phone, a tablet or Android TV (the Nvidia Shield included). On a TV she runs as the wall display: see [Lena on Android TV](Android-TV.md).

## 5. First run

Lena opens on its settings screen. She needs the [Lena integration](../home-assistant/Installation.md) set up in Home Assistant first, with **Set up Lena's voice assistant** ticked.

1. Tap **Set up from your phone** and scan the code with another phone, then **Sign in with Home Assistant** on the page that opens (Lena makes herself a long-lived token). Or open **Home Assistant** here and enter its address, starting with `https://`, and a token you made (your Home Assistant profile → Security → Long-lived access tokens).
2. **Test connection**, then go back. She finds her agent in Home Assistant by herself.
3. Allow notifications when asked, if you want scheduled prompt, timer and house alert notifications.

What's the same on every display (her wake word, her look, the screensaver) is set once in Home Assistant, on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display); the first wall display to connect brings what it had. On a phone, add quick prompts and scheduled prompts in Settings. The app icon now opens your Home Assistant dashboards.

## 6. Make Lena your assistant

**Settings → Apps → Default apps → Digital assistant app → Lena.** The **Make Lena your digital assistant** button in Lena's settings takes you there. On Samsung phones the path is **Settings → Apps → Choose default apps → Digital assistant app**.

How you trigger the assistant depends on your phone and navigation style: usually long-pressing the power button, long-pressing home, or swiping up from a bottom corner.

## Updating

**From the app:** Settings → tap **Software version** → **Updates**. Releases come from this repository's public releases, so there's nothing to set up (building your own fork? Point `UpdateSource.GitHub.REPO` in `UpdateSource.kt` at your repository). Then:

1. **Check for updates**, then **Download**. The APK is checked against the release's `SHA256SUMS`, and that it's Lena, newer, and signed with your key; anything else is thrown away.
2. **Let Lena install apps** (Android's "Install unknown apps" for Lena) and, if **Auto Blocker** stops the install (Samsung: Settings → Security and privacy → Auto Blocker), turn it off; the button opens Security and privacy, where it's listed. You can leave for those settings and come back: the download waits.
3. **Install**. Android asks you to confirm. Once the update is in, the downloaded APK is deleted, and if you turned Auto Blocker off, Lena reminds you to turn it back on.

**From your own Gitea instead:** if Lena's repository lives on your Gitea (pushed or mirrored there, with its release workflow), type its address once in Home Assistant, on the [Displays page](../home-assistant/Integration.md#the-same-on-every-display) under **Your Gitea address, for the app's updates**: your Gitea and account, like `https://gitea.example.com/you`, or the repository's own address. Lena then checks and downloads the latest release there, the same way and with the same checks, so it still only installs a build signed with your key. The repository must be visible without signing in, and the address must be https. Empty the box to go back to GitHub.

**Re-download and install** gets the latest release again even when it's the version you have, checked the same way: to repair an install, or after a version number was reset. Android compares the **build number** (`versionCode` in `android/app/build.gradle.kts`), not the version name, so if the version name starts again, `versionCode` must keep going up; Android refuses to install a lower build number over a higher one, and Lena says so instead of downloading for nothing.

**By hand:** install the new APK over the old one. Your settings and token stay. If Android says the app isn't installed or conflicts with an existing one, see [Troubleshooting](Troubleshooting.md#an-update-wont-install).

## Changing your settings later

Long-press Lena's icon and tap **Settings**, or use **Lena settings** at the bottom of Home Assistant's menu on the wall display.
