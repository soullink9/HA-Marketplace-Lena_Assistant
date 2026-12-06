"""Checks a built lena.zip the way it's installed: unzipped into Home Assistant's custom_components folder.

    python3 scripts/check_package.py dist/lena.zip

It must hold one folder, lena/, with exactly the files of custom_components/lena (byte for byte), a manifest for
the lena domain at the repository's version, and the brand icons at their sizes (256 and 512 pixels square).
Exits non-zero, with the reasons, when anything is off. Standard library only.
"""

import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "custom_components" / "lena"


def png_size(data: bytes) -> tuple[int, int] | None:
    """A PNG's width and height, from its header."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def problems(zip_path: Path) -> list[str]:
    """Everything wrong with the zip, or an empty list."""
    found = []
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        contents = {name: archive.read(name) for name in names}
    tops = {name.split("/", 1)[0] for name in names}
    if tops != {"lena"}:
        found.append(f"the zip must hold only the lena/ folder (found {sorted(tops)})")
    expected = {
        f"lena/{p.relative_to(SOURCE).as_posix()}": p.read_bytes()
        for p in SOURCE.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    if missing := sorted(set(expected) - set(contents)):
        found.append(f"missing from the zip: {', '.join(missing)}")
    if extra := sorted(set(contents) - set(expected)):
        found.append(f"not part of the integration: {', '.join(extra)}")
    if changed := sorted(n for n in set(expected) & set(contents) if expected[n] != contents[n]):
        found.append(f"different from custom_components/lena: {', '.join(changed)}")
    try:
        manifest = json.loads(contents.get("lena/manifest.json", b"{}"))
    except json.JSONDecodeError:
        manifest = {}
    repository_version = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8")).get("version")
    if manifest.get("domain") != "lena":
        found.append(f"the manifest's domain must be lena (got {manifest.get('domain')!r})")
    if manifest.get("version") != repository_version:
        found.append(f"the manifest's version must be {repository_version} (got {manifest.get('version')!r})")
    for name, side in (("icon.png", 256), ("icon@2x.png", 512)):
        size = png_size(contents.get(f"lena/brand/{name}", b""))
        if size != (side, side):
            found.append(f"lena/brand/{name} must be a {side}x{side} PNG (got {size})")
    return found


def main(args: list[str]) -> int:
    """Checks the zip named on the command line."""
    if len(args) != 1:
        print(__doc__)
        return 2
    found = problems(Path(args[0]))
    for problem in found:
        print(f"::error::{problem}")
    if not found:
        print(f"{args[0]} is a complete lena integration")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
