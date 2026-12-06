"""Builds dist/lena.zip, the integration as one zip for installing by hand, attached to every release.

    python3 scripts/build_package.py

The zip holds one folder, lena/, with exactly the files of custom_components/lena (no __pycache__), so it unzips
straight into Home Assistant's custom_components folder. Files go in a fixed order with a fixed date and
permissions, so the same code always gives the same bytes. Then scripts/check_package.py checks it.
The Marketplace doesn't use the zip (hacs.json has no zip_release): it installs the folder from the release's tag.
Standard library only, like every script the workflows run.
"""

from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "custom_components" / "lena"
ZIP = ROOT / "dist" / "lena.zip"
FIXED_DATE = (1980, 1, 1, 0, 0, 0)  # the earliest date a zip can hold


def integration_files() -> list[Path]:
    """The integration's files, sorted, without Python's caches."""
    return sorted(
        path
        for path in SOURCE.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    )


def build() -> Path:
    """Writes dist/lena.zip and returns its path."""
    ZIP.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in integration_files():
            info = zipfile.ZipInfo(f"lena/{path.relative_to(SOURCE).as_posix()}", date_time=FIXED_DATE)
            info.external_attr = 0o644 << 16  # rw-r--r--, whatever the checkout's permissions
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes(), compresslevel=9)
    return ZIP


def main() -> int:
    """Builds the zip, then checks it the way it's installed."""
    built = build()
    print(f"Built {built.relative_to(ROOT)} ({built.stat().st_size} bytes)")
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_package.py"), str(built)], check=False
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
