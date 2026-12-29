# Contributing

This is a personal project shared in case it helps someone, so replies and merges may be slow. Issues and pull requests are still welcome.

## Changing a default setting

Where every setting starts (on a new install, and after Return to defaults) is in [`adjustments/defaults.env`](adjustments/defaults.env): each setting's name, with comments above it saying where it is in Settings, its possible values and its current default. Type the new value after its `=` and commit; it's applied before the next build. See [adjustments/README.md](adjustments/README.md).

## Reporting a problem

Open an issue using the bug report template, and include:

- Which part is affected: the app, the Home Assistant integration (her character, feelings, memory, tools, her agent) or Piper.
- Versions: the app version (bottom of its settings), Android version and phone, Home Assistant and llama.cpp, the model her agent uses and your GPU.
- What you said or did, what you expected, and what happened.
- For Home Assistant prompt problems, the rendered prompt: **Settings → Voice assistants → your assistant → Debug** shows what was sent.
- Relevant log lines (Home Assistant, or the app's **Settings → Logs**), with anything private removed.

## Development rules

These apply to every change, by people and by AI assistants alike.

**Versions**
- One version for everything. The app, the Home Assistant integration and the changelog always carry the same version and move together, so every part of a release is known to work with every other. `tools/check.py` fails if they disagree.
- Versions are dates, the way Home Assistant numbers its own releases: the release date in US Eastern time as `YEAR.MONTH.DAY` without leading zeros (`2026.12.5`, never `2026.12.05`), and a fourth number from 2 for a second release on the same day (`2026.12.5.2`). No suffixes such as `-R2` or `-beta`: Home Assistant and the Marketplace would read them as pre-releases and not offer the update. Any date version sorts above the 0.x versions Lena had until 0.7.2, so updates keep coming. `tools/check.py` and the release scripts refuse anything else. The app's `versionCode` always goes up by one per release.

**Code and documentation**
- Consistent naming: follow the names already used for the same thing elsewhere (Kotlin `camelCase` and `PascalCase`, Python `snake_case`, settings keys `snake_case`), and call one concept by one name everywhere: in code, settings, the app's words and the docs.
- Documentation moves with the code: when a function, class or piece of logic changes, its comment, the docs pages that describe it and the changelog change in the same commit.
- Readable over clever: plain steps over dense one-liners, named helpers over nested expressions, and a comment that says why wherever the reason isn't obvious.
- Nothing breaks: refactors and new features keep existing behavior and pass `tools/check.py`, the Home Assistant tests and the app build.
- The integration stays at **Platinum** on Home Assistant's [Integration Quality Scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/): strict typing (mypy), at least 95% test coverage, errors raised with translated messages, and `custom_components/lena/quality_scale.yaml` saying how each rule is met. A change that touches a rule updates its line there.

**Workflow**
- [Conventional Commits](https://www.conventionalcommits.org/) for every commit: `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `build:`, `ci:`, `chore:`, `perf:`, optionally with a scope such as `feat(app):` or `fix(integration):`. Turn on the check once per clone with `git config core.hooksPath tools/git-hooks`.
- No telemetry, ever: nothing in Lena may send usage data, analytics, crash reports or anything else home, and no library, image, build tool or example config that does is allowed. Where something Lena uses or documents has telemetry or an automatic outside check, turn it off and say how in the docs ([Privacy and Security](docs/app/Privacy-and-Security.md#no-telemetry)).
- Pinned, everywhere: GitHub actions by full commit SHA with the tag (or branch and date) in a comment, the Gitea workflows' images by digest, and ruff by version and every wheel's hash in `requirements-ci.txt`. To update one, look up the new SHA, digest or hashes, read what changed (and whether it sends telemetry), and replace every occurrence. Gitea's workflows use no `uses:` at all, and every workflow starts its `env:` with `GH_TELEMETRY: "false"` and `DO_NOT_TRACK: "1"`; `tools/check.py` checks all three.
- On GitHub, only `build.yml` may write to the Actions cache, because releases are built with the downloads it keeps there. It must never run for pull requests. Every other workflow says `cache-mode: none`, or `read` for the job that uses it (`tools/check.py` checks this too).
- No new libraries or dependencies without the owner's approval. `tools/check.py` lists the approved ones and fails on anything else; an approved addition goes on that list and in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) in the same change.

## How the repository is laid out

The full map is in [Development](docs/development/Development.md#layout); in short:

| Folder | What's in it |
|---|---|
| `android/` | The app (Gradle project) |
| `custom_components/lena/` | The Home Assistant integration |
| `voice/chatterbox/` | Her voice server, published as a Docker image ([Her voice with feeling](docs/voice/Chatterbox.md)) |
| `llama-cpp/`, `voice/piper/` | Example Docker Compose files for llama.cpp's llama-server and Piper |
| `tools/` | Checks and helpers you run yourself (`check.py`, `defaults.py`), and in `tools/devices/` the scripts for a wall display tablet or TV |
| `scripts/` | What the workflows run, on Gitea and GitHub alike: the release scripts and the build and test steps |
| `tests/` | Every test: `home-assistant/` (the integration in a real Home Assistant), `app/` (the app's checks) and `release/` (the release scripts) ([tests/README.md](tests/README.md)) |
| `.gitea/workflows/` | Testing and releasing on the Gitea runner, where the project lives |
| `.github/workflows/` | The same on GitHub, the public mirror, plus Home Assistant's and the Marketplace's own checks |

## Checking a change

```sh
pip install pyyaml
python3 tools/check.py                 # offline, seconds; also runs tests/release/test_release.py
tests/app/commands_check/run.sh            # timers and alarms by voice (needs kotlinc or Gradle)
tests/app/camera_check/run.sh              # camera mode's choices (needs kotlinc or Gradle)
tests/app/call_check/run.sh                # calls between rooms: the connection and the sound (needs kotlinc or Gradle)
tests/app/home_check/run.sh                # the TV's Home page (needs kotlinc or Gradle)
tests/app/connection_check/run.sh          # when failed requests are tried again (needs kotlinc or Gradle)
tests/app/onthego_check/run.sh            # conversations in the car and on a watch (needs Gradle)
tests/app/presence_check/run.sh            # wake word loudness and display state (needs kotlinc or Gradle)
tests/app/story_check/run.sh               # telling a story, stopping in it and going on (needs kotlinc or Gradle)
tests/app/games_check/run.sh               # a game on the display (needs kotlinc or Gradle)
tests/app/echo_check/run.sh                # hearing you while she speaks (needs kotlinc or Gradle)
tests/app/room_check/run.sh                # tuning her to a room (needs kotlinc or Gradle)
tests/app/figure_check/run.sh              # her 3D figure: where she is, what she does, her faces (kotlinc or Gradle; Node for the faces)
tests/app/voice_check/run.sh               # what the voice model hears, against Kaldi, and a question's sound (needs kotlinc or Gradle)
tests/app/tone_check/run.sh                # how something was said, as nine numbers (needs kotlinc or Gradle)
tests/app/pairing_check/run.sh             # Set up from your phone: QR codes, the page, its cipher (kotlinc or Gradle; Node for the cipher)
tests/app/frontend_check/run.sh            # the wake word front end against the original C (needs g++ and a JDK)
scripts/check_python.sh                # ruff check and format check of all the Python (in a virtualenv: it pip installs)
scripts/test_home_assistant.sh latest  # the integration in a real Home Assistant: mypy (strict), the tests, 95% coverage (in a virtualenv: it pip installs)
scripts/start_home_assistant.sh        # the newest Home Assistant started with Lena (in a virtualenv: it pip installs)
```

`ruff format .` formats the code the way the check expects. The settings are in `pyproject.toml`; ruff itself is pinned in `requirements-ci.txt`.

Every push runs all of these, plus the app build, on the Gitea runner (`.gitea/workflows/test.yml`); GitHub runs its own copy when the mirror pushes.

## Releasing

The project lives on Gitea, which push-mirrors to GitHub. GitHub is the public copy: people install from its releases, and the app updates itself from them. Releasing works the same when GitHub can't be reached; GitHub catches up when the mirror next pushes.

1. Set the new version everywhere (see [Development](docs/development/Development.md#things-that-must-stay-in-step); `tools/check.py` catches a mismatch) and rename `## [Unreleased]` in `CHANGELOG.md` to `## 2026.12.5`; check its **What to update** list at the end. Apply any waiting default changes (`python3 tools/defaults.py apply`). Commit (`feat: <what users get>, release 2026.12.5`) and tag it: `git tag -a v2026.12.5 -m "v2026.12.5"`.
2. Push `main` and the tag to Gitea together: `git push origin main v2026.12.5` (never the tag alone). Or, on Gitea, **Actions → Release → Run workflow** with the version without the v (`2026.12.5`), which makes the tag itself.
3. Gitea's release workflow (`.gitea/workflows/release.yml`) checks the version against every part and the changelog, runs every test, builds and signs the APK, checks it (`scripts/check_apk.py`) and publishes the Gitea release with the APK and `SHA256SUMS`. It creates the tag when you used the button. With a `REGISTRY_TOKEN` secret it then publishes the voice server's image in Gitea's own registry (`<Gitea's host>/<owner>/lena-voice`).
4. The push mirror takes the tag to GitHub, where `.github/workflows/release.yml` does the same and publishes the GitHub release, then the voice server's Docker image, `ghcr.io/soullink9/lena-voice`, tagged with the version and, for the newest, `latest` (`scripts/publish_voice_image.sh`). The image is built only when `voice/chatterbox/` changed; otherwise the one that's there gets the new version's name. It has its own **Run workflow** button with the same version box, for releasing from GitHub alone.
5. Nothing to do on GitHub. The tag usually starts its release by itself; when it doesn't (GitHub starts nothing for a push that brings more than three tags at once, which happens with several releases between two mirror pushes), `.github/workflows/catch-up-releases.yml` does. It runs after every mirror push and every 6 hours, finds Lena's versions with a tag but no release (newer than the newest released, see `scripts/missing_releases.py`), and starts the release workflow on each tag. Only the newest version is marked Latest, whatever order they finish in. It starts them on main, so today's release workflow builds each tag's own code. A release run that failed isn't started again by itself: the catch-up run shows a warning, and once it's fixed, **Actions → Catch up releases → Run workflow** with **Also start again the versions whose release run failed** ticked starts those again (re-running the failed run would run the old workflow again). If GitHub still refuses to create a release (HTTP 403), add a `RELEASE_TOKEN` Actions secret on GitHub, a fine-grained token with **Contents: Read and write** on this repository only, and the release workflow publishes with it instead.

Both refuse to publish when anything is off: a version mismatch, no changelog section, a default change waiting, a test failing, or an APK that isn't signed with your key. Release titles are the same as the tag, with a lowercase v (`v2026.12.5`); there are no pre-releases. Each release carries the signed APK, its `SHA256SUMS` and `lena.zip` (the integration, for installing by hand).

A change that touches only documentation (the README, `docs/`, the root `.md` files) is a plain `docs:` commit with no release: note it under `## Unreleased` in the changelog if readers should know, and the next release takes it along. Anything else (the integration, the app, tests, scripts, workflows, pins) is released.

What GitHub needs, once: after the first release with the voice server's image, open the package (your profile → **Packages → lena-voice → Package settings → Change visibility**) and make it **Public**, so people can pull it without signing in. The job's own token publishes it; there's nothing else to add.

What Gitea needs, once: Actions enabled for the repository; the `KEYSTORE_B64` and `KEYSTORE_PASSWORD` secrets (the same as GitHub's, see [Installation](docs/app/Installation.md#2-add-the-secrets)); a `RELEASE_TOKEN` secret only if the job's own token can't create releases; the `GITEA_INTERNAL_URL` Actions variable if the runner reaches Gitea at another address than its public one; and the push mirror to GitHub. For the voice server's image in Gitea's registry too, which is optional: a `REGISTRY_TOKEN` secret, an access token (**Settings → Applications**) with only **package: Read and write** (Gitea's job token can't publish packages); and a runner that lets the job use its Docker, with `/var/run/docker.sock` under `container.valid_volumes` in act_runner's `config.yaml`. The job pushes to the address the runner knows Gitea by, over plain HTTP if that address starts with `http://`; people pull from Gitea's public address, where it's the same image. Every tag must be on Gitea: the mirror makes GitHub's tags match Gitea's, so a tag only on GitHub would be deleted there and its release turned into a draft.

## Changing things

- Read [ARCHITECTURE.md](ARCHITECTURE.md) for how the parts fit together, then the [Development](docs/development/Development.md) page: the layout, what must stay in step and the checks to run. For the app, also read [App development](docs/development/App.md).
- Run `python3 tools/check.py` before committing (see [Checking a change](#checking-a-change)).
- Keep comments readable by someone new to the project. Every function and class gets a short comment, and it explains why (the reason for a choice, the trap it avoids), not just what the code already says. Prefer plain, step-by-step code over clever one-liners.
- Add a line to the next release's section of `CHANGELOG.md` (one changelog for the whole project), and keep its **What to update** list at the end right: one line per part (the integration, the app and the voice server), each `Need to update` or `No update needed (oldest working vX.Y.Z)`:

  ```
  ### What to update

  - Lena HA Integration: Need to update
  - Lena Android App: No update needed (oldest working v0.7.0)
  - Lena Voice Server: No update needed (oldest working v2026.12.23)
  ```

  The oldest working version is the last release whose list said `Need to update` for that part: the oldest copy of it that still works with this release. When your change doesn't touch a part, copy its version from the previous release's line; when it does, say `Need to update`, and later releases name this one. This tells people whether theirs is new enough without reading every release since. (Releases before 0.7.0 also list the Modelfile, the Open WebUI files and the voice bridge; 0.7.0 removed them and says `Removed: you can delete it` for each.)

  `tools/check.py` fails while the newest release's section is missing a part, says a bare `No update needed`, or any section names a version that isn't the last release that needed that part.
- Never put private data in the repository: IP addresses, tokens, signing keys, real names, or the contents of a real memory list. Use `Alex` and `Sam` in examples.

### Personality and Home Assistant

- Her character lives only in `custom_components/lena/character.md`, moved word for word from the old Modelfile; her Lena API sends it first in her prompt. It's the owner's: don't change it unless asked, and compare any change with `tools/personality_check.py --runs 3` before and after.
- She runs on Home Assistant's own llama.cpp agent and Assist pipeline, which her setup creates (`assistant.py`). Use what Home Assistant already does before building anything.
- If you add or rename a feeling, follow [Her feelings](docs/personality/Moods.md#adding-or-removing-one); `tools/check.py` tells you what's out of step.
- Nothing in Home Assistant is set up in YAML: the integration creates what it needs and is configured in the UI.
- The integration is built for the latest Home Assistant release only (now 2026.12, the `homeassistant` in `hacs.json`), and is installed from Home Assistant's Marketplace. Write it against that release's API and add no code or tests for older releases; when the owner moves to a newer Home Assistant, raise the minimum in `hacs.json` and the last release in the workflows' test matrix together (`tools/check.py` keeps them equal), and remove whatever only the old release needed.

### The Marketplace

- Lena is a custom repository in Home Assistant's Marketplace (the README's badge adds it). `hacs.json` names her and her minimum Home Assistant, now **Home Assistant 2026.12**; the Marketplace hides a release from anyone on an older Home Assistant. It doesn't set `zip_release`, so the Marketplace installs `custom_components/lena/` straight from the release's tag; `lena.zip` on each release is for installing by hand.
- The minimum is written in five places that must agree, and `tools/check.py` fails if they don't: `hacs.json`, the README's and the [Home Assistant installation](docs/home-assistant/Installation.md) page's **Needs** lines, the blueprint's `min_version`, and this section.
- hassfest and the Marketplace's own check run on GitHub only (`.github/workflows/ci.yml` and `validate.yml`). The Marketplace's check needs the GitHub repository's description and topics.

### Only the latest Home Assistant

- See the last bullet of the section above: no code, shims or tests for older releases, and new Home Assistant behaviour is opted in to straight away.

### The app

- The app targets Android 16 (`targetSdk` 36), compiles against Android 17 (`compileSdk` 37) and installs on Android 11 and later (`minSdk` 30), for Android TV boxes like the Nvidia Shield. Put anything newer than Android 11 behind a version check (`Compat.kt`, or a plain `Build.VERSION` check where it's used once); release builds fail on a call that isn't. Don't add code for Android 10 or older.
- Keep it talking only to the user's own Home Assistant (and, for updates, GitHub or their own Gitea). No analytics, no new third-party services, and new libraries only when there's a good reason.
- Raise `versionCode` and `versionName` in `android/app/build.gradle.kts` for anything you plan to release. `versionCode` must always go up, even if the version name starts again.

## Licensing

- Lena is licensed under the [GPL-3.0](LICENSE). By contributing, you agree that your contribution is licensed under it too.
- Add third-party code, models or assets only when their licence allows redistribution under these terms, and list them in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) with their licence. Licences that must travel with the app go in `android/app/src/main/assets/wakeword/licenses/` (or a similar `licenses/` folder next to the asset).
- Never commit secrets. Configuration that differs per person goes in the apps' settings or in environment variables; [.env.example](.env.example) lists the ones the project reads.

## Code of Conduct and security

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md). Report a vulnerability privately, as [SECURITY.md](SECURITY.md) says, never in a public issue.
