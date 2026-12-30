#!/usr/bin/env python3
"""Shows a 3D model of Lena the way her app would, in a browser on this computer, and says what's missing in it.

    python3 tools/figure/preview.py lena.glb            opens the preview (Ctrl+C ends it)
    python3 tools/figure/preview.py lena.glb --check    only the checks, no browser

The page draws with the app's own code (android/app/src/main/assets/figure), so what works here works there. It reads
the file again on each reload, so exporting from Blender over the same file is enough. The outfits in a folder "outfits"
beside a model that says it wears them are there to try on. What a model needs is in docs/development/Figure.md. Python's standard library only; nothing leaves this computer.
"""

import argparse
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import struct
import sys
import webbrowser

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / "android" / "app" / "src" / "main" / "assets" / "figure"
TYPES = {".js": "text/javascript", ".json": "application/json", ".html": "text/html; charset=utf-8"}

# The most a display takes (MAX_BYTES in custom_components/lena/figure.py), and what's comfortable for a wall tablet
# or an Nvidia Shield that shows her all day.
MOST_MB = 40
GOOD_MB = 15
GOOD_TRIANGLES = 60_000
GOOD_TEXTURE = 2048

ANIMATIONS = ("Idle", "Listening", "Thinking", "Talking", "Flying")
# Done once, between those (FigureActs.kt, FigureTravel.kt, FigureNooks.kt and FigureShow.kt in the app).
ONCE = (
    *("TakeOff", "Land", "SitDown", "Sit", "StandUp", "PointLeft", "PointRight", "PointUp", "PointDown", "LookLeft"),
    *("LookRight", "Greeting", "Curtsy", "Nod", "ShakeHead", "Shrug", "Laugh", "Cheer", "Startled", "Wink", "Twirl"),
    "Yawn",
)


def contents(file: Path) -> dict:
    """The description inside a .glb; raises ValueError, saying why, for anything else."""
    data = file.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError("it isn't a .glb file (in Blender: File > Export > glTF 2.0, Format: glTF Binary)")
    version, length, size = struct.unpack("<III", data[4:16])
    if version != 2:
        raise ValueError(f"it's glTF {version}, and Lena needs glTF 2")
    if length != len(data):
        raise ValueError("it isn't complete: export or copy it again")
    return json.loads(data[20 : 20 + size])


def picture_size(data: bytes) -> tuple[int, int] | None:
    """The width and height of a PNG or JPEG, or None for another kind."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    at = 2
    while data[:2] == b"\xff\xd8" and at + 9 < len(data):
        marker, size = data[at + 1], struct.unpack(">H", data[at + 2 : at + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[at + 5 : at + 9])
            return width, height
        at += 2 + size
    return None


def plain(name: str) -> str:
    """A name as the app compares it (plain in figure.js)."""
    return "".join(ch for ch in name.split("|")[-1] if ch not in " _.-").lower()


def outfits(file: Path) -> list[Path]:
    """What there is to wear for a model that has its clothes in files of their own (_outfits in figure.py)."""
    with file.open("rb") as model:
        bare = b'"wears"' in model.read(4096)
    return sorted(file.with_name("outfits").glob("*.glb")) if bare else []


def check(file: Path) -> tuple[list[str], list[str]]:
    """What keeps the model from being shown, and what could be better."""
    try:
        model = contents(file)
    except ValueError as err:
        return [str(err)], []
    wrong, notes = [], []
    megabytes = file.stat().st_size / 1024 / 1024
    if megabytes > MOST_MB:
        wrong.append(f"it's {megabytes:.0f} MB, and the most a display takes is {MOST_MB} MB")
    elif megabytes > GOOD_MB:
        notes.append(f"it's {megabytes:.0f} MB; {GOOD_MB} MB or less is easier on a wall tablet")

    compressed = {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_texture_basisu"}
    for name in sorted(compressed & set(model.get("extensionsRequired", []))):
        wrong.append(f"it's compressed ({name}), which the app can't read: export it without compression")
    if any(
        "uri" in item and not item["uri"].startswith("data:")
        for item in model.get("images", []) + model.get("buffers", [])
    ):
        wrong.append("it needs other files beside it: export it as one glTF Binary file")

    triangles = 0
    for mesh in model.get("meshes", []):
        for piece in mesh["primitives"]:
            points = piece.get("indices", piece["attributes"].get("POSITION"))
            triangles += model["accessors"][points]["count"] // 3
    if not triangles:
        wrong.append("there's nothing to see in it")
    elif triangles > GOOD_TRIANGLES:
        notes.append(f"it has {triangles:,} triangles; {GOOD_TRIANGLES:,} or fewer is easier on a wall tablet")

    data = file.read_bytes()
    start = 20 + struct.unpack("<I", data[12:16])[0] + 8  # the pictures are in the part after the description
    for image in model.get("images", []):
        if "bufferView" not in image:
            continue
        view = model["bufferViews"][image["bufferView"]]
        at = start + view.get("byteOffset", 0)
        size = picture_size(data[at : at + view["byteLength"]])
        if size and max(size) > GOOD_TEXTURE:
            notes.append(
                f"its picture {image.get('name', '')} is {size[0]}x{size[1]}; {GOOD_TEXTURE} is plenty at her size"
            )

    animations = {plain(one.get("name", "")) for one in model.get("animations", [])}
    notes += [f'no "{name}" animation' for name in ANIMATIONS + ONCE if plain(name) not in animations]

    shapes = set()
    for mesh in model.get("meshes", []):
        shapes |= {plain(name) for name in mesh.get("extras", {}).get("targetNames", [])}
    faces = json.loads((ASSETS / "faces.json").read_text(encoding="utf-8"))["faces"]
    for face, ways in faces.items():
        if not any(plain(name) in shapes for way in ways for name in way):
            notes.append(f'no "{face}" expression')
    return wrong, notes


def server(file: Path, port: int) -> ThreadingHTTPServer:
    """Serves the preview page, the app's own drawing code and the model, to this computer only."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/":
                source = HERE / "preview.html"
            elif path == "/model/lena.glb":
                source = file
            elif path.startswith("/model/outfits/"):
                source = next((one for one in outfits(file) if one.name == path.rpartition("/")[2]), file.parent)
            elif path == "/check.json":
                wrong, notes = check(file)
                said = {
                    "file": file.name,
                    "wrong": wrong,
                    "notes": notes,
                    "outfits": [one.stem for one in outfits(file)],
                }
                return self.answer(json.dumps(said).encode(), TYPES[".json"])
            else:
                source = (ASSETS / path.removeprefix("/figure/")).resolve()
                if not path.startswith("/figure/") or not source.is_relative_to(ASSETS):
                    return self.send_error(404)
            if not source.is_file():
                return self.send_error(404)
            return self.answer(source.read_bytes(), TYPES.get(source.suffix, "application/octet-stream"))

        def answer(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            """Quiet: the terminal is for the checks."""

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> int:
    """Checks the model, then shows it."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--check", action="store_true", help="only check it, without the preview")
    parser.add_argument("--port", type=int, default=8765)
    asked = parser.parse_args()
    if not asked.file.is_file():
        print(f"{asked.file} isn't there")
        return 1

    wrong, notes = check(asked.file)
    for line in wrong:
        print(f"WON'T WORK  {line}")
    for line in notes:
        print(f"note        {line}")
    if not wrong:
        print("The app can show this model." + (" The notes are things it does without." if notes else ""))
    if asked.check:
        return 1 if wrong else 0

    serving = server(asked.file, asked.port)
    address = f"http://127.0.0.1:{serving.server_port}/"
    print(f"Preview: {address} (Ctrl+C ends it)")
    webbrowser.open(address)
    with contextlib.suppress(KeyboardInterrupt):
        serving.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
