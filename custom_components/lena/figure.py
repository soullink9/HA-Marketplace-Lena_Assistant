"""Her 3D figure: one model of her (lena.glb) that every display running the Lena app can show.

There's none yet, and until there is nothing in Lena says so: the context has no figure, so the app shows no
setting for it. Dropping the file in is all it takes, here and in the app (docs/development/Figure.md):

- <configuration folder>/lena/lena.glb: your own. It stays when Lena is updated, and wins over the other.
- custom_components/lena/lena.glb: one that comes with Lena, for everybody.

The file is looked at each time an app asks how she is (view.py, once a minute), so there's nothing to restart.
"""

import logging
from pathlib import Path
import struct
from typing import NamedTuple

from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from . import access

_LOGGER = logging.getLogger(__name__)

NAME = "lena.glb"
SHIPPED = Path(__file__).parent / NAME

# A display has to download it, keep it in memory and draw it all day.
MAX_BYTES = 40 * 1024 * 1024

# The files already complained about, by version, so the log has each problem once and not every minute.
_reported: set[str] = set()


class Figure(NamedTuple):
    """A model that can be shown."""

    path: Path
    version: str  # changes whenever the file does, so the app knows to fetch it again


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


def look_for(own: Path) -> Figure | None:
    """The model to show: the household's [own], else the one that comes with Lena. Reads files, so not in the
    event loop.
    """
    for path in (own, SHIPPED):
        try:
            stat = path.stat()
            version = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
            problem = _problem(path, stat.st_size)
        except FileNotFoundError:
            continue
        except OSError as err:
            version, problem = str(path), f"it can't be read ({err})"
        if problem is None:
            return Figure(path, version)
        if version not in _reported:
            _reported.add(version)
            _LOGGER.warning("Lena's 3D model %s isn't used: %s", path, problem)
    return None


async def find(hass: HomeAssistant) -> Figure | None:
    """The model to show, or None while there isn't one."""
    return await hass.async_add_executor_job(look_for, Path(hass.config.path("lena", NAME)))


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
