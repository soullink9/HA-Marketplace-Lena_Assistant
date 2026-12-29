"""Her 3D figure: one model of her (lena.glb) that every display running the Lena app can show, and what she wears.

She's off on every display until someone turns her on there, and only then is the model downloaded. Another model
only has to be dropped in, here and in the app (docs/development/Figure.md):

- <configuration folder>/lena/lena.glb: your own. It stays when Lena is updated, and wins over the other.
- custom_components/lena/lena.glb: one that comes with Lena, for everybody.

The one that comes with Lena has its clothes in files of their own, in the folder "outfits" beside it, so a display only
gets what she wears today (wardrobe.py). An outfit in <configuration folder>/lena/outfits goes over the one with the same
name. Any other model has its clothes on.

The files are looked at each time an app asks how she is (view.py, once a minute), so there's nothing to restart.
"""

from functools import lru_cache
import hashlib
import logging
from pathlib import Path
import struct
from typing import TYPE_CHECKING, Any, NamedTuple

from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from . import access
from .looks import Shown

if TYPE_CHECKING:
    from .core import LenaCore

_LOGGER = logging.getLogger(__name__)

NAME = "lena.glb"
SHIPPED = Path(__file__).parent / NAME
OUTFITS = "outfits"

# A display has to download it, keep it in memory and draw it all day.
MAX_BYTES = 40 * 1024 * 1024

# The files already complained about, by version, so the log has each problem once and not every minute.
_reported: set[str] = set()


class Outfit(NamedTuple):
    """Something she can wear."""

    path: Path
    version: str


class Figure(NamedTuple):
    """A model that can be shown."""

    path: Path
    version: str  # changes with what's in the file, so the app knows to fetch it again
    outfits: dict[str, Outfit]  # by name
    bare: bool  # it has its clothes in those, and is never shown without any


@lru_cache(maxsize=64)
def _version(path: Path, changed: int, size: int) -> str:
    """What's in the file, in a few letters. An update of Lena writes every file again, and most are the same ones: the
    displays needn't download those. [changed] and [size] are only there to look again when the file was written.
    """
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()[:16]


def _problem(path: Path, size: int) -> str | None:
    """Why this file can't be used, or None. A .glb starts with "glTF", its format's version and its own length,
    which also tells a file that's still being copied from a whole one.
    """
    if size > MAX_BYTES:
        return f"it's {size / 1024 / 1024:.0f} MB, and the most a display takes is {MAX_BYTES // 1024 // 1024} MB"
    with path.open("rb") as file:
        head = file.read(12)
    if len(head) < 12 or head[:4] != b"glTF":
        return "it isn't a glTF binary (.glb) file"
    _, version, length = struct.unpack("<4sII", head)
    if version != 2:
        return f"it's glTF {version}, and Lena needs glTF 2"
    if length != size:
        return "it isn't complete"
    return None


@lru_cache(maxsize=8)
def _bare(path: Path, version: str) -> bool:
    """Whether the model says that it's to be dressed: "wears" on the first thing in it (docs/development/Figure.md).
    [version] is only there to look again at another file.
    """
    with path.open("rb") as file:
        return b'"wears"' in file.read(4096)


def _usable(path: Path) -> str | None:
    """The version of the file, or None when there's none that can be used; the log says why, once."""
    try:
        stat = path.stat()
        problem = _problem(path, stat.st_size)
        if problem is None:
            return _version(path, stat.st_mtime_ns, stat.st_size)
        about = f"{path}-{stat.st_mtime_ns:x}-{stat.st_size:x}"
    except FileNotFoundError:
        return None
    except OSError as err:
        about, problem = str(path), f"it can't be read ({err})"
    if about not in _reported:
        _reported.add(about)
        _LOGGER.warning("Lena's 3D model %s isn't used: %s", path, problem)
    return None


def _outfits(folder: Path) -> dict[str, Outfit]:
    """What there is to wear in a folder, by name."""
    return {
        path.stem: Outfit(path, version)
        for path in sorted(folder.glob("*.glb"))
        if (version := _usable(path)) is not None
    }


def look_for(own: Path) -> Figure | None:
    """The model to show: the household's [own], else the one that comes with Lena. Reads files, so not in the
    event loop.
    """
    for path in (own, SHIPPED):
        if version := _usable(path):
            outfits = _outfits(path.parent / OUTFITS) | _outfits(own.parent / OUTFITS)
            return Figure(path, version, outfits, _bare(path, version))
    return None


async def find(hass: HomeAssistant) -> Figure | None:
    """The model to show, or None while there isn't one."""
    return await hass.async_add_executor_job(look_for, Path(hass.config.path("lena", NAME)))


async def told(hass: HomeAssistant, core: LenaCore) -> dict[str, Any]:
    """What the app is told: "figure", the version of a model that's whole as it is, or "dressed", one with clothes of its
    own: {"version", "outfit", "outfit_version"}. They're apart because an older app only knows the first, and would
    show the other without anything on. She's told as well (looks.py), so she knows what she looks like.
    """
    model = await find(hass)
    ours = model is not None and model.path == SHIPPED
    if model is None or not model.bare:
        core.looks.shown = Shown(ours) if model else None
        return {"figure": model.version if model else None, "dressed": None}
    if (outfit := await core.wardrobe.outfit(model.outfits)) is None:  # nobody's shown, rather than half of her
        core.looks.shown = None
        return {"figure": None, "dressed": None}
    core.looks.shown = Shown(ours, outfit, model.outfits[outfit].path.parent == SHIPPED.parent / OUTFITS)
    dressed = {"version": model.version, "outfit": outfit, "outfit_version": model.outfits[outfit].version}
    return {"figure": None, "dressed": dressed}


class LenaFigureView(HomeAssistantView):
    """GET /api/lena/figure: the model itself, for the Lena app. 404 when there's none."""

    url = "/api/lena/figure"
    name = "api:lena:figure"
    requires_auth = True

    async def get(self, request: web.Request) -> web.StreamResponse:
        """Sends the file."""
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        if (figure := await find(request.app[KEY_HASS])) is None:
            return self.json_message("There's no 3D model of Lena here", status_code=404)
        return web.FileResponse(figure.path, headers={"Content-Type": "model/gltf-binary"})


class LenaOutfitView(HomeAssistantView):
    """GET /api/lena/figure/outfit/<name>: one of her outfits, for the Lena app. 404 when it isn't there."""

    url = "/api/lena/figure/outfit/{outfit}"
    name = "api:lena:figure:outfit"
    requires_auth = True

    async def get(self, request: web.Request, outfit: str) -> web.StreamResponse:
        """Sends the file: only one of those that were found, whatever [outfit] says."""
        if denied := access.refused(self, request):
            return denied
        figure = await find(request.app[KEY_HASS])
        if figure is None or outfit not in figure.outfits:
            return self.json_message("Lena has nothing like that to wear", status_code=404)
        return web.FileResponse(figure.outfits[outfit].path, headers={"Content-Type": "model/gltf-binary"})
