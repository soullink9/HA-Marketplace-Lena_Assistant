"""Checks a release tag against Lena's version, and writes the release's notes.

Used by both release workflows (.gitea/workflows/release.yml and .github/workflows/release.yml):
    python3 scripts/release_notes.py <tag> <owner/repo on GitHub> <notes file>
(the tag is v<version>, whether the release was started from the Run workflow button or by pushing a tag).
The notes always point at the public copy on GitHub, also in a release made on Gitea.

1. The tag must name the version every part of the project carries (project_versions below): the app, the
   Home Assistant integration. A leading "v" is ignored. A
   mismatch fails the release, so an APK is never published under the wrong version.
2. Lena's versions are dates (since December 2026; 0.7.2 was the last 0.x): the release date in US Eastern time
   as YEAR.MONTH.DAY without leading zeros (2026.12.5), with a fourth number from 2 for a second release on the
   same day (2026.12.5.2). That is how Home Assistant numbers its own releases, and it sorts correctly for Home
   Assistant, the Marketplace and Python; a suffix such as -R2 would sort as a pre-release. Anything else is
   refused.
3. CHANGELOG.md must have a section for it ("## 2026.12.5"; older ones read "## [0.6.12] - 2026-11-08"),
   matched on the whole version, so 0.6.1 never takes 0.6.11's section.
4. The notes are short install steps for each part, then that changelog section. Links in the changelog are
   relative to the repository; they're made absolute (at the tag) so they work on the release page.

Prints, for the workflow:
    prerelease=false   (always: Lena has no pre-releases; printed so both workflows read it the same way)
    title=v2026.12.5   (Lena's releases are titled like their tag)
    apk=lena-v2026.12.5.apk   (the APK's name in the release; the app's updater takes any .apk it finds)
Exits non-zero, with the reason, when the release must not go ahead.
"""

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
# A date version, checked strictly: a real month and day, no leading zeros, a same-day number from 2.
DATE_VERSION = re.compile(r"[0-9]{4}\.(1[0-2]|[1-9])\.(3[01]|[12][0-9]|[1-9])(\.([2-9]|[1-9][0-9]+))?")
# Any of Lena's versions, the date ones and the 0.x ones before them, as changelog headings and update lines name them.
ANY_VERSION = r"\d+\.\d+\.\d+(?:\.\d+)?"


def _search(path, pattern):
    """The first group of `pattern` in a file of the repository, or None when it isn't there."""
    match = re.search(pattern, (ROOT / path).read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else None


def project_versions():
    """Every place the project's one version is written, and what each says. They must all agree;
    tools/check.py checks the same on every change, this checks it again at release time."""
    manifest = json.loads((ROOT / "custom_components/lena/manifest.json").read_text(encoding="utf-8"))
    return {
        "android/app/build.gradle.kts (versionName)": _search(
            "android/app/build.gradle.kts", r'versionName = "([^"]+)"'
        ),
        "custom_components/lena/manifest.json": manifest.get("version"),
    }


def changelog_section(version, text=None):
    """CHANGELOG.md's section for `version` (the text under "## [<version>] - <date>"), or None.
    The version has to match the heading's whole version: 0.6.1 doesn't take 0.6.11's section.
    `text` is the changelog to read, for the tests; normally the repository's."""
    if text is None:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = re.compile(rf"^## \[?{re.escape(version)}\]?(?=\s|$).*$", re.M)
    start = heading.search(text)
    if not start:
        return None
    following = re.compile(r"^## ", re.M).search(text, start.end())
    end = following.start() if following else len(text)
    return text[start.end() : end].strip()


# Every release's changelog section ends with what to update, one line per part, so people know at a
# glance what to do: "Lena HA Integration: Need to update", "Lena Android App: No update needed (oldest
# working v0.7.0)". A part that needs no update names the oldest version of it that still works: the last
# release that said "Need to update" for it, which saves reading every release since to find out whether
# yours is new enough. tools/check.py checks the newest section has every line, and that each version
# named follows from the sections before it.
UPDATE_PARTS = ("Lena HA Integration", "Lena Android App")
# Parts only some people run. A section may leave one out until the first that names it; from then on every one says.
OPTIONAL_PARTS = ("Lena Voice Server",)
# Parts Lena once had, which a release removed ("Modelfile: Removed: you can delete it", in 0.7.0, when
# she moved to Home Assistant's Assist). Older sections still list them, and the chain is checked through
# them up to their removal; after it, they're never mentioned again.
REMOVED_PARTS = ("Modelfile", "Open WebUI Tools", "Open WebUI Filters", "Voice Bridge")
NEED_UPDATE = "Need to update"
REMOVED = "Removed: you can delete it"
NO_UPDATE = re.compile(rf"No update needed \(oldest working v({ANY_VERSION})\)")


def update_answers(section, parts=UPDATE_PARTS + OPTIONAL_PARTS + REMOVED_PARTS):
    """What a changelog section says for each part: "need", a version ("0.6.31", for "No update needed
    (oldest working v0.6.31)"), "removed", or None when the line is missing or says something else, such
    as a bare "No update needed" without the version."""
    answers = {}
    for part in parts:
        line = re.compile(rf"^\s*(?:[-*]\s*)?\**{re.escape(part)}\**:\s*\**(.+?)\**\s*$", re.M)
        found = line.search(section or "")
        said = found.group(1).strip() if found else ""
        no_update = NO_UPDATE.fullmatch(said)
        if said == NEED_UPDATE:
            answers[part] = "need"
        elif said == REMOVED:
            answers[part] = "removed"
        elif no_update:
            answers[part] = no_update.group(1)
        else:
            answers[part] = None
    return answers


def missing_update_lines(section):
    """The parts a changelog section doesn't say plainly whether to update (empty when it says for all).
    Lena's parts can't be removed, so "Removed" for one of them counts as not saying."""
    return [part for part, said in update_answers(section, UPDATE_PARTS).items() if said in (None, "removed")]


def _version_key(version):
    """ "0.6.9" as (0, 6, 9), so versions compare as numbers, part by part: 0.6.9 comes before 0.6.10, any 0.x
    before 2026.12.5, and 2026.12.5 before 2026.12.5.2 before 2026.12.6."""
    return tuple(int(n) for n in version.split("."))


def oldest_working_problems(text=None):
    """Every "oldest working" version in CHANGELOG.md that doesn't follow from the releases before it,
    as sentences (empty when they all do). Going from the oldest release up: a part's oldest working
    version is the last release that said "Need to update" for it, and a release that says "No update
    needed" must name that one. The oldest section with a What to update list is where it starts, so
    its versions can only be checked to be older releases that exist. Sections without a list (from
    before the rule) are skipped. Once a release says a part was removed, no later release may name it.
    Once a release names one of the OPTIONAL_PARTS, every later one has to.
    `text` is the changelog to read, for the tests."""
    if text is None:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = list(re.finditer(rf"^## \[?v?({ANY_VERSION})\]?(?=\s|$).*$", text, re.M))
    versions = [h.group(1) for h in headings]
    problems = []
    oldest = {}  # part -> its oldest working version so far
    removed = {}  # part -> the release that removed it
    for version in sorted(versions, key=_version_key):
        section = changelog_section(version, text) or ""
        if "### What to update" not in section:
            continue
        for part, said in update_answers(section).items():
            if part in removed:
                if said is not None:
                    problems.append(f"{version}: names {part}, which v{removed[part]} removed")
                continue
            if said == "removed":
                if part not in REMOVED_PARTS:
                    problems.append(f"{version}: says {part} was removed, but it's one of Lena's parts")
                removed[part] = version
            elif said == "need":
                oldest[part] = version
            elif said is None:
                # For the others, missing_update_lines reports it for the newest section.
                if part in OPTIONAL_PARTS and part in oldest:
                    problems.append(f"{version}: doesn't say whether to update {part}")
            elif said not in versions or _version_key(said) >= _version_key(version):
                problems.append(f"{version}: {part} names v{said}, which isn't an earlier release")
            elif part in oldest and said != oldest[part]:
                problems.append(
                    f"{version}: {part} names v{said}, but the last release that needed it was v{oldest[part]}"
                )
            else:
                oldest[part] = said
    return problems


def absolute_links(text, repo, tag):
    """Relative links (docs/app/Installation.md, README.md#...) as links to the repository at the tag."""

    def fix(m):
        target = m[2]
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            return m[0]  # already absolute, or a link within the page
        path, _, anchor = target.partition("#")
        if path in ("", "README.md"):
            url = f"https://github.com/{repo}/tree/{tag}"
        else:
            url = f"https://github.com/{repo}/blob/{tag}/{path}"
        return f"[{m[1]}]({url}{'#' + anchor if anchor else ''})"

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", fix, text)


def release_title(version):
    """The release's name: the same as its tag ("v2026.12.5")."""
    return f"v{version}"


def apk_name(version):
    """The APK's file name in the release, the same on Gitea and GitHub."""
    return f"lena-v{version}.apk"


def install_steps(repo, tag, version):
    """How to get each part of this release; every part ships in every release, and the changelog below
    says which of them changed."""
    apk_url = f"https://github.com/{repo}/releases/download/{tag}/{apk_name(version)}"
    return (
        "## Install\n\n"
        f"- **The app:** in Lena, Settings → tap **Software version** → **Updates**. For a first install, "
        f"download [{apk_name(version)}]({apk_url}) on an Android 11 or newer phone and open it "
        "([Installation](docs/app/Installation.md)); `SHA256SUMS` below lets you check the file.\n"
        "- **Home Assistant integration:** update **Lena** under Settings → Updates (from the Marketplace) and restart "
        "Home Assistant. By hand: download "
        f"[lena.zip](https://github.com/{repo}/releases/download/{tag}/lena.zip), unzip it into your Home Assistant's "
        "`custom_components` folder (it holds the `lena` folder) and restart "
        "([Installation](docs/home-assistant/Installation.md)).\n\n"
    )


def main():
    """Check the tag, write the notes file, and tell the workflow the release's title, its APK's name and
    that it isn't a pre-release."""
    tag, repo, notes_file = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    version = tag[1:] if tag[:1] in ("v", "V") else tag

    versions = project_versions()
    app = versions["android/app/build.gradle.kts (versionName)"]
    disagree = [f"{where} says {found}" for where, found in versions.items() if found != app]
    if disagree:
        sys.exit(
            f"The parts' versions disagree (the app is {app}): " + "; ".join(disagree) + ". Make them match first."
        )
    if not DATE_VERSION.fullmatch(version):
        sys.exit(
            f"{version} isn't a date version like 2026.12.5 (or 2026.12.5.2 for a second release that day): "
            "no leading zeros, no suffix"
        )
    if version != app:
        sys.exit(f"{version} isn't the project's version ({app}): release {app}, or change the version first")
    section = changelog_section(version)
    if not section:
        sys.exit(f'CHANGELOG.md has no section for {version} ("## {version}"): add one first')

    notes = install_steps(repo, tag, version) + "## What's in it\n\n" + section + "\n"
    notes_file.write_text(absolute_links(notes, repo, tag), encoding="utf-8")
    print("prerelease=false")
    print(f"title={release_title(version)}")
    print(f"apk={apk_name(version)}")


if __name__ == "__main__":
    main()
