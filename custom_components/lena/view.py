"""GET /api/lena/context: how Lena feels and what she remembers, for the Lena app.

An admin's long-lived access token can read it, or one of a user chosen in her options (access.py).
Also carries the weather, for the Lena app's display, and "agent", the conversation agent her setup made
(assistant.py), so the app talks to her without being told which agent she is, and "talking", the one that
answers what's spoken to her (conversation.py) with the agent it answers for, and "voice", her voice with feeling
(tts.py) with the everyday voice it speaks for, and "figure" or "dressed", which 3D model of her there is
to show and what it wears (figure.py), both null while there's none. Add ?memory=0 to leave her memory out, or ?reasons=0
to leave out why she feels the way she does.
"""

import re

from aiohttp import web
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from . import access, albums, assistant, figure, immich
from .conversation import talking_entity
from .runtime import loaded_core
from .tts import voice_for_app


class LenaContextView(HomeAssistantView):
    """GET /api/lena/context, for admins and the users chosen in her options (the Lena app calls it with
    its token).
    """

    url = "/api/lena/context"
    name = "api:lena:context"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Her context as ready-made text plus the parts as JSON. 404 until she's set up, so callers
        can tell the integration is missing.
        """
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        core = loaded_core(hass)
        if core is None:
            return self.json_message("Lena isn't set up", status_code=404)
        f = core.feelings
        her_figure = await figure.told(hass, core)
        return self.json(
            {
                # The time, who's home, feelings, memory: what Assist gets with her character.
                "context": core.context(
                    with_reasons=request.query.get("reasons") != "0",
                    memory=request.query.get("memory") != "0",
                ),
                "feelings": {
                    "mood": f.mood,
                    "mood_reason": f.mood_reason,
                    "energy": f.energy,
                    "moment": f.moment,
                    "moment_reason": f.moment_reason,
                },
                "memory": core.memories(),
                "snoozed": core.snoozes(),  # worries snoozed for a while (lena.snooze_worries)
                "weather": core.weather_now(),
                "agent": assistant.lena_agent(hass),
                "talking": talking_entity(hass),  # null: spoken questions go to her agent too
                "voice": voice_for_app(hass),  # null: her voice with feeling is off
                **her_figure,  # "figure" and "dressed"; both null: no 3D model of her, so the app says nothing of one
            }
        )


class LenaMediaView(HomeAssistantView):
    """GET /api/lena/media: Home Assistant's media, for the Lena app's photo slideshow.

    ?id=<media-source://...> lists a folder (no id: the top level, such as Immich and My media):
    {"title", "children": [{"id", "title", "folder", "photo"}]}. Add &photos=1 to get the folder's
    photos instead, as addresses on this Home Assistant: {"title", "photos": ["/immich/...", ...]}.
    Add &long=<dots> for how long the longer side of the screen is; from PREVIEW_LONG up, Immich's photos come
    as sharp as it has them (LenaPhotoView).
    ?missing=</immich/...> says why a photo from that list can't be shown: {"why"}, null when it isn't
    known (Home Assistant's own answer is a bare 404 whatever the reason).
    An admin's token works, or one of a user chosen in her options (access.py).
    """

    url = "/api/lena/media"
    name = "api:lena:media"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        """Browses Home Assistant's media for the app's photo frame: a folder's children, or with
        photos=1 every photo in it (up to MAX_PHOTOS). With missing=, why a photo can't be shown instead.
        """
        hass = request.app[KEY_HASS]
        if denied := access.refused(self, request):  # admins and the users chosen in her options
            return denied
        if loaded_core(hass) is None:
            return self.json_message("Lena isn't set up", status_code=404)
        if missing := request.query.get("missing"):
            return self.json({"why": await immich.why_not_shown(hass, missing)})
        if "media_source" not in hass.config.components:
            return self.json_message("Home Assistant's media browser isn't set up", status_code=404)
        from homeassistant.components import media_source  # only when it's there

        media_id = request.query.get("id") or None
        try:
            folder = await media_source.async_browse_media(hass, media_id, content_filter=albums.is_photo)
        except Exception as err:  # noqa: BLE001 - shown to the person picking an album
            return self.json_message(f"Couldn't open that: {err}", status_code=400)
        children = folder.children or []

        if request.query.get("photos") != "1":
            return self.json(
                {
                    "title": folder.title,
                    "children": [
                        {
                            "id": c.media_content_id,
                            "title": c.title,
                            "folder": c.can_expand,
                            "photo": albums.is_photo(c),
                        }
                        for c in children
                    ],
                }
            )

        try:
            long = int(request.query.get("long", "0"))
        except ValueError:
            return self.json_message("long is a number of dots", status_code=400)
        photos: list[str] = []
        for c in children:
            if c.can_expand or not albums.is_photo(c):
                continue
            try:
                resolved = await media_source.async_resolve_media(hass, c.media_content_id, None)
            except Exception:  # noqa: BLE001 - skip what can't be shown
                continue
            photos.append(_screen_sized(resolved.url, long))
            if len(photos) >= MAX_PHOTOS:
                break
        return self.json({"title": folder.title, "photos": photos})


MAX_PHOTOS = 5000

# Immich serves originals at /immich/<account>/<asset>/fullsize/<type>: often huge, or HEIC.
# Its "preview" size is a JPEG made for screens.
_IMMICH = re.compile(r"^/immich/([^/]+)/([^/]+)/fullsize/")
# That preview has 1440 dots the short way unless Immich is set otherwise, so a photo of the usual 4:3 is this long.
PREVIEW_LONG = 1920


def _screen_sized(url: str, long: int = 0) -> str:
    """Immich serves full-size originals by default; the screen-sized preview is enough for most screens and many
    times smaller to send to a tablet. A screen that's longer than that, such as a 4K TV, gets the sharpest there is.
    """
    if m := _IMMICH.match(url):
        if long > PREVIEW_LONG:
            return f"/api/lena/photo/{m.group(1)}/{m.group(2)}"
        return f"/immich/{m.group(1)}/{m.group(2)}/preview/image/jpeg"
    return url


class LenaPhotoView(HomeAssistantView):
    """GET /api/lena/photo/<account>/<asset>: an Immich photo with as many dots as Immich has (immich.sharpest).

    An admin's token works, or one of a user chosen in her options (access.py).
    """

    url = "/api/lena/photo/{account}/{asset}"
    name = "api:lena:photo"
    requires_auth = True

    async def get(self, request: web.Request, account: str, asset: str) -> web.Response:
        """The picture, or 404 when Immich gives none; /api/lena/media?missing= then says why."""
        if denied := access.refused(self, request):
            return denied
        if (picture := await immich.sharpest(request.app[KEY_HASS], account, asset)) is None:
            return self.json_message("Immich has no picture of it", status_code=404)
        return web.Response(body=picture.body, content_type=picture.content_type)
