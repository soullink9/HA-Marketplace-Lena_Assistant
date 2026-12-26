# Tests

All of Lena's tests are here: `home-assistant/` runs the integration in a real Home Assistant, `app/` holds the
app's checks (plain Kotlin and Java, run without a device) and `release/` the release scripts' tests. Run everything
from the repository root. Each suite prints `PASS` or `FAIL` per check and exits non-zero if anything failed.

| Command | What it checks |
|---|---|
| `python3 tools/check.py` | Offline, in seconds: versions, feelings, defaults, private data, approved dependencies, and `tests/release/test_release.py` |
| `python3 tests/release/test_release.py` | The release scripts in `scripts/`, including publishing to a fake Gitea server |
| `scripts/test_home_assistant.sh latest` (or `2026.12`) | The integration in a real Home Assistant (`tests/home-assistant/tests`); it pip installs, so use a virtualenv |
| `scripts/start_home_assistant.sh` | The newest Home Assistant on PyPI starting with Lena |
| `tests/app/commands_check/run.sh` | What she understands on her own (timers, alarms, "stop") on example sentences |
| `tests/app/pairing_check/run.sh` | Set up from your phone: Lena's QR codes against ones a QR reader read back, the page the device serves used as a phone would, and the page's cipher (in Node, when it's installed) against Java's; and the WebSocket client, with a message of several megabytes and one in two parts |
| `tests/app/camera_check/run.sh` | Camera mode: the cameras and sensors it finds in UniFi Protect's entities, and what each view shows as motion comes and goes |
| `tests/app/call_check/run.sh` | Calls between rooms: the connection against a pretend Home Assistant (what goes first, what's left out, coming back with its key), the other side's voice when the network comes in fits and starts, and what counts as "answer" or "not now" |
| `tests/app/home_check/run.sh` | The TV's Home page: the favorites and rooms it makes of Home Assistant's floors, areas and entities, what each card says, and what OK does (never unlocking or opening a way in) |
| `tests/app/connection_check/run.sh` | Connections: which failed requests are tried again (never a POST that may have reached the server), when a question that got no reply is looked for instead of failing, how an answer being written is followed, and how her answer is cut into sentences to speak while it's still being written; and that the slideshow logs photos it can't show once for each reason |
| `tests/app/figure_check/run.sh` | Her 3D figure ([docs/development/Figure.md](../docs/development/Figure.md)): where she is, sits and flies on every size of screen, what she does with her words, her mouth, giving up on a model that crashes the app; and in Node, when it's installed, which expressions go with each feeling and which motion comes next |
| `tests/app/frontend_check/run.sh` | The app's wake word front end against the original C, bit for bit |

`test_release.py` covers:

- `release_notes.py`: the tag must match the app and the integration; versions with a suffix are refused; the changelog section is matched on the whole version; the notes start
  with install steps and every link in them is absolute, pointing at GitHub at the tag.
- `check_bundle.py`, on small bundle-shaped files it makes: 64-bit code aligned to 16 KB passes, 4 KB or 32-bit only is refused.
- `check_apk.py`, on small APK-shaped files it makes: an APK signed with an APK signature and naming Lena's package
  and version passes; one that's unsigned, debug-signed, of another version or app, missing its code, wrongly
  named, or missing from (or wrong in) `SHA256SUMS` is refused.
- `publish_gitea_release.py`, against a fake Gitea server on `127.0.0.1`: a new release with its tag on the
  released commit, both files uploaded byte for byte; running it again updates the release and replaces its
  files rather than doubling them; a refused token, `GITEA_INTERNAL_URL`, a missing token and a missing file.
- `missing_releases.py`, on made-up tags, releases and runs: only Lena's versions newer than the newest released
  are started, oldest first and at most three at once (no betas, v2.x tags or tags without a changelog section);
  with no releases only the newest; one already running (matched by its branch or its title) is left to its run,
  and one that failed is reported, or started again when asked; a
  draft counts as missing; and only the newest of Lena's versions is marked Latest.

What this does and does not prove:

- It exercises the scripts' own code paths, the way both release workflows call them.
- It does **not** build a real APK or talk to a real Gitea, so it can't catch a change in Android's APK format or
  Gitea's API. The first release after changing them is the real test; it's safe to run again for the same tag.
