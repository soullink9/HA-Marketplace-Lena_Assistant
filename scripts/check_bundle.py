"""Checks the app bundle (.aab) Google Play takes, for what Play refuses.

Used by scripts/build_apk.sh, after every build:
    python3 scripts/check_bundle.py lena-v2026.12.21.aab
Before uploading one to Google Play:
    python3 scripts/check_bundle.py --play lena-v2026.12.21.aab

1. It's a bundle that opens, and names Lena's package and the repository's version.
2. Its native code (the wake word's LiteRT) comes in 64-bit too, and its 64-bit libraries work on devices with
   16 KB memory pages: every loadable part aligned to at least 16 KB
   (https://developer.android.com/guide/practices/page-sizes).
3. Permissions Play doesn't allow an app like Lena (NOT_FOR_PLAY). She has them while she's installed from her own
   releases, so a build only says they're there; with --play they're a failure.

Python's standard library only. Exits non-zero, with every problem found, when the bundle isn't right.
"""

from pathlib import Path
import struct
import sys
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_apk import PACKAGE  # noqa: E402 - the scripts folder, added just above
import release_notes  # noqa: E402

MANIFEST = "base/manifest/AndroidManifest.xml"
PAGE = 16 * 1024
TWINS = {"armeabi-v7a": "arm64-v8a", "x86": "x86_64"}  # each 32-bit kind of code, and the 64-bit one it needs beside it
NOT_FOR_PLAY = {
    "REQUEST_INSTALL_PACKAGES": "her own updater: on Play, only Play may update an app",
    "USE_EXACT_ALARM": "only for alarm clock and calendar apps; SCHEDULE_EXACT_ALARM on every Android replaces it",
}


def alignments(library):
    """The alignment of each loadable part (PT_LOAD) of a native library, from its ELF program headers."""
    wide = library[4] == 2  # 64-bit
    if wide:
        start = struct.unpack_from("<Q", library, 32)[0]
        size, count = struct.unpack_from("<HH", library, 54)
    else:
        start = struct.unpack_from("<I", library, 28)[0]
        size, count = struct.unpack_from("<HH", library, 42)
    found = []
    for i in range(count):
        at = start + i * size
        if struct.unpack_from("<I", library, at)[0] == 1:
            found.append(
                struct.unpack_from("<Q", library, at + 48)[0] if wide else struct.unpack_from("<I", library, at + 28)[0]
            )
    return found


def problems_in(path):
    """Everything about the bundle that's wrong wherever it goes (an empty list: it's fine)."""
    version = release_notes.project_versions()["android/app/build.gradle.kts (versionName)"]
    try:
        archive = ZipFile(path)
    except (OSError, BadZipFile) as e:
        return [f"not a bundle that opens: {e}"]
    problems = []
    with archive:
        names = archive.namelist()
        if MANIFEST not in names:
            return [f"missing {MANIFEST}: it isn't an app bundle"]
        # A bundle's manifest is a protocol buffer, where text is plain UTF-8.
        manifest = archive.read(MANIFEST)
        if PACKAGE.encode() not in manifest:
            problems.append(f"its manifest doesn't name {PACKAGE}: it isn't Lena")
        if version.encode() not in manifest:
            problems.append(f"its manifest doesn't say version {version}, the repository's: rebuild it")
        libraries = [n for n in names if n.startswith("base/lib/") and n.endswith(".so")]
        kinds = {n.split("/")[2] for n in libraries}
        for narrow, wide in TWINS.items():
            if narrow in kinds and wide not in kinds:
                problems.append(f"has {narrow} code but no {wide}: Play needs 64-bit code too")
        for name in libraries:
            library = archive.read(name)
            if library[4] == 2 and min(alignments(library), default=PAGE) < PAGE:
                problems.append(f"{name} isn't aligned to 16 KB: it won't load on devices with 16 KB memory pages")
    return problems


def not_for_play(path):
    """The permissions in the bundle that Play doesn't allow Lena, as (name, why)."""
    with ZipFile(path) as archive:
        manifest = archive.read(MANIFEST)
    return [(name, why) for name, why in NOT_FOR_PLAY.items() if f"android.permission.{name}".encode() in manifest]


def main():
    """Check the bundle named on the command line, and report."""
    args = [a for a in sys.argv[1:] if a != "--play"]
    if len(args) != 1:
        sys.exit("Usage: check_bundle.py [--play] <aab>")
    path = args[0]
    problems = problems_in(path)
    if not problems:
        blockers = [f"asks for {name} ({why})" for name, why in not_for_play(path)]
        if "--play" in sys.argv:
            problems = blockers
        elif blockers:
            print("Not for Google Play yet:\n  " + "\n  ".join(blockers))
    if problems:
        sys.exit(f"{path} isn't right:\n  " + "\n  ".join(problems))
    print(f"{path}: Lena's app bundle, with 64-bit code that works with 16 KB memory pages")


if __name__ == "__main__":
    main()
