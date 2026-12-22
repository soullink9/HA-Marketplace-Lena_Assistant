#!/usr/bin/env bash
# Tests the Lena integration in a real Home Assistant: installs Home Assistant's own test harness
# (pytest-homeassistant, released with each Home Assistant version and pinning it), and what Lena loads at the
# versions that release pins; checks her code with mypy in strict mode; then runs tests/home-assistant/tests and
# fails if they cover less than 95% of her code (Home Assistant's quality scale, Silver and up).
#
#   scripts/test_home_assistant.sh latest     the newest Home Assistant release
#   scripts/test_home_assistant.sh 2026.12    the newest patch of that release (the one Lena targets, hacs.json)
#
# Lena supports only the Home Assistant release in hacs.json and newer; an older one is refused.
#
# Used by the workflows on Gitea (.gitea/workflows/test.yml, release.yml) and GitHub (ci.yml,
# release.yml), so every runner tests the same way. It pip installs, so run it in a container or a virtualenv.
# Everything comes from PyPI, so it works when GitHub can't be reached.
#
# Failures and anything Home Assistant says Lena should change are also printed as ::error / ::warning lines,
# which GitHub and Gitea show on the run.
set -euo pipefail
release="${1:-latest}"
repo="$(cd "$(dirname "$0")/.." && pwd)"
log="$(mktemp)"
export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1  # containers run as root; that's fine here

# The harness carries its Home Assistant version as its own, so the newest one for this release (or the newest of
# all for "latest") is the Home Assistant to test on. Prints that version, or nothing for a release older than
# hacs.json's or one that isn't out.
harness=$(python - "$release" "$repo/hacs.json" <<'PY'
import json, sys, urllib.request

release, hacs = sys.argv[1], sys.argv[2]


def numbers(version: str) -> list[int]:
    return [int(x) if x.isdigit() else -1 for x in version.split(".")]


minimum = numbers(json.load(open(hacs))["homeassistant"])[:2]
info = json.load(urllib.request.urlopen("https://pypi.org/pypi/pytest-homeassistant/json"))
versions = [v for v in info["releases"] if all(x >= 0 for x in numbers(v)) and not info["releases"][v][0].get("yanked")]
if release != "latest":
    versions = [v for v in versions if v.startswith(release + ".")]
versions = [v for v in versions if numbers(v)[:2] >= minimum]
if versions:
    print(max(versions, key=numbers))
PY
)
if [ -z "$harness" ]; then
  echo "::error title=No Home Assistant to test on::There's no pytest-homeassistant for $release on PyPI (Lena needs $(python -c "import json; print(json.load(open('$repo/hacs.json'))['homeassistant'])") or newer)."
  exit 1
fi
echo "Test harness pytest-homeassistant $harness"
pip install -q "pytest-homeassistant==$harness"
# Home Assistant's own dependencies leave some of theirs unpinned (home-assistant-bluetooth asks only for
# habluetooth>=4.0), so a plain install takes whatever is newest on PyPI, which this Home Assistant and its harness
# were never tested with (habluetooth 10.0, out 2026-12-20, dropped what the harness patches, and every test
# errored). Its package_constraints.txt pins all of them, as Home Assistant's own installs do.
constraints=$(python -c "import homeassistant, pathlib; print(pathlib.Path(homeassistant.__file__).parent / 'package_constraints.txt')")
# Her tools are called through the conversation integration, each display is an Assist satellite with
# Home Assistant's timers, she looks through the camera integration and answers through the llama.cpp one:
# install what those load, at the versions this Home Assistant pins, and bring the harness's own dependencies
# to those versions.
reqs=$(python "$repo/tests/home-assistant/requirements.py" conversation assist_satellite intent camera llama_cpp)
echo "Installing: $reqs"
# shellcheck disable=SC2086 # one word per requirement
pip install -q -c "$constraints" "pytest-homeassistant==$harness" $reqs
pip install -q --require-hashes --only-binary=:all: -r "$repo/tests/home-assistant/requirements-tools.txt"
ha=$(python -c "import homeassistant.const as c; print(c.__version__)")
echo "Home Assistant $ha"

# Strict typing (pyproject.toml's [tool.mypy]), against this Home Assistant's own types.
cd "$repo"
if ! python -m mypy 2>&1 | tee "$log"; then
  msg=$(grep -E "error:" "$log" | head -40 | sed ':a;N;$!ba;s/%/%25/g;s/\n/%0A/g')
  echo "::error title=mypy (Home Assistant $ha)::${msg:-see the log}"
  exit 1
fi

cd "$repo/tests/home-assistant"
# Warnings are logged as they happen, so Home Assistant's notes about Lena using something deprecated (they
# name "custom integration 'lena'") can be picked out below.
if ! python -m coverage run --rcfile="$repo/pyproject.toml" -m pytest -q -p no:cacheprovider -W default -o log_cli=true \
  --log-cli-level=WARNING 2>&1 | tee "$log"; then
  # The failures as one message on the run, so they can be read without opening the full log.
  msg=$(grep -E "^(FAILED|ERROR)|Error|assert |^E  " "$log" | head -80 | sed ':a;N;$!ba;s/%/%25/g;s/\n/%0A/g')
  echo "::error title=Tests failed (Home Assistant $ha)::${msg:-see the log}"
  exit 1
fi
echo "::notice title=Home Assistant $ha::$(tail -1 "$log")"
# Anything this Home Assistant says Lena should change before a later release, as a warning on the run (once each).
{ grep -iE "custom integration 'lena'|custom_components/lena.*(deprecat|will stop working|no longer)" "$log" || true; } \
  | sed 's/^.*\(Detected\|custom_components\)/\1/' | sort -u | head -20 \
  | while read -r line; do echo "::warning title=Home Assistant $ha says::$line"; done
# At least 95% of her code run by the tests (pyproject.toml's [tool.coverage]); the report lists what isn't.
if ! python -m coverage report --rcfile="$repo/pyproject.toml" | tee "$log"; then
  echo "::error title=Test coverage (Home Assistant $ha)::$(tail -1 "$log"), below the 95% the quality scale asks for"
  exit 1
fi
