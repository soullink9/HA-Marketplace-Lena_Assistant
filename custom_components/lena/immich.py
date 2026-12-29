"""Asking Immich itself about a photo, through the Immich integration's own connection details.

around.py asks what a photo shows; view.py asks why one can't be shown, and for one as sharp as Immich has it. Home Assistant answers a photo it
can't get with a bare 404 whatever Immich said (deleted, no permission, no preview made yet), so only Immich
can say why.
"""

import asyncio
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
import json
import re
from typing import Any

from aiohttp import ClientError, ClientResponse
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .replies import as_dict, as_str

ANSWER_MAX = 1024 * 1024  # bytes of Immich's answer read at most; an asset's details are a few kilobytes
PICTURE_MAX = 40 * 1024 * 1024  # and of a picture; the biggest cameras' JPEGs are about 30 MB
_PHOTO = re.compile(r"^(?:/immich|/api/lena/photo)/([^/]+)/([^/]+)")
# The kinds of picture every Android the app runs on can show, and Immich gives out as they are.
SHOWN_EVERYWHERE = ("image/jpeg", "image/png", "image/webp")
# Immich's asset IDs are UUIDs; anything else isn't put into a request to it.
_ASSET_ID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


@dataclass
class Answer:
    """What Immich said: the HTTP status, the kind of content and, unless it's a picture, the content."""

    status: int
    content_type: str
    body: bytes


def find(photo: str) -> tuple[str, str] | None:
    """The Immich account and asset in a photo's address on Home Assistant, or None when it isn't one."""
    if not (m := _PHOTO.match(photo)) or not _ASSET_ID.match(m.group(2)):
        return None
    return m.group(1), m.group(2)


def account_entry(hass: HomeAssistant, account: str) -> ConfigEntry[Any] | None:
    """Home Assistant's Immich integration for this account."""
    return hass.config_entries.async_entry_for_domain_unique_id("immich", account)


async def ask(hass: HomeAssistant, entry: ConfigEntry[Any], path: str, params: dict[str, str] | None = None) -> Answer:
    """GETs /api/<path> from Immich. Raises ClientError or TimeoutError when it can't be reached, and
    ValueError when the answer is too big. A picture's content isn't read.
    """
    async with asyncio.timeout(10), _get(hass, entry, path, params) as reply:
        if reply.status == 200 and reply.content_type != "application/json":
            return Answer(reply.status, reply.content_type, b"")
        body = await reply.content.read(ANSWER_MAX + 1)
    if len(body) > ANSWER_MAX:
        raise ValueError("Immich's answer is too big")
    return Answer(reply.status, reply.content_type, body)


def _get(
    hass: HomeAssistant, entry: ConfigEntry[Any], path: str, params: dict[str, str] | None
) -> AbstractAsyncContextManager[ClientResponse]:
    """GETs /api/<path> from Immich."""
    data = entry.data
    url = f"{'https' if data.get('ssl') else 'http'}://{data.get('host')}:{data.get('port')}/api/{path}"
    session = async_get_clientsession(hass, bool(data.get("verify_ssl", True)))
    # No redirects: the request carries Immich's API key, which must never go to another address.
    return session.get(
        url,
        params=params,
        headers={"x-api-key": data.get("api_key", ""), "Accept": "application/json, application/octet-stream"},
        allow_redirects=False,
    )


async def sharpest(hass: HomeAssistant, account: str, asset: str) -> Answer | None:
    """The photo with the most dots Immich has it in and every display can show: the photo itself, for a HEIC or a
    camera's raw file the full-size JPEG if Immich makes those, and otherwise its preview. None when it has none.

    Home Assistant's own address for the full size won't do. It asks for the photo as edited in Immich, and for one
    that never was, Immich then answers with the preview.
    """
    entry = account_entry(hass, account)
    if entry is None or entry.state is not ConfigEntryState.LOADED or not _ASSET_ID.match(asset):
        return None
    try:
        about = as_dict(json.loads((await ask(hass, entry, f"assets/{asset}")).body))
    except ClientError, TimeoutError, ValueError:
        return None  # the app asks why_not_shown for the reason
    whole = about.get("isEdited") is True or about.get("originalMimeType") in SHOWN_EVERYWHERE
    return await _picture(
        hass, entry, f"assets/{asset}/{'original' if whole else 'thumbnail'}", {} if whole else {"size": "fullsize"}
    ) or await _picture(hass, entry, f"assets/{asset}/thumbnail", {"size": "preview"})


async def _picture(hass: HomeAssistant, entry: ConfigEntry[Any], path: str, params: dict[str, str]) -> Answer | None:
    """A picture from Immich, as edited there. None unless it's one that's SHOWN_EVERYWHERE, within PICTURE_MAX and
    here in time for the app, which waits 30 seconds for both tries.
    """
    try:
        async with asyncio.timeout(12), _get(hass, entry, path, {**params, "edited": "true"}) as reply:
            if reply.status != 200 or reply.content_type not in SHOWN_EVERYWHERE:
                return None
            body = bytearray()
            async for piece in reply.content.iter_chunked(256 * 1024):
                body += piece
                if len(body) > PICTURE_MAX:
                    return None
            return Answer(reply.status, reply.content_type, bytes(body))
    except ClientError, TimeoutError:
        return None


async def why_not_shown(hass: HomeAssistant, photo: str) -> str | None:
    """Why Home Assistant has no picture for this photo, in words and with what to do about it. Asks Immich
    for the same picture Home Assistant asks it for. None when the photo isn't Immich's.

    The sentence never names the photo, so photos with the same reason are one entry in the app's log.
    """
    if (found := find(photo)) is None:
        return None
    account, asset = found
    if (entry := account_entry(hass, account)) is None:
        return (
            "Home Assistant's Immich integration no longer has this account. Pick the album again in Lena's settings."
        )
    if entry.state is not ConfigEntryState.LOADED:
        return "Home Assistant's Immich integration isn't running. Settings → Devices & services → Immich says why."
    try:
        answer = await ask(hass, entry, f"assets/{asset}/thumbnail", {"size": "preview", "edited": "true"})
    except TimeoutError:
        return "Immich didn't answer Home Assistant in time."
    except ClientError as err:
        return f"Home Assistant can't reach Immich ({type(err).__name__})."
    except ValueError as err:
        return f"{err}."
    said = _message(answer.body)
    quote = f' (it says "{said}")' if said else ""
    match answer.status:
        case 200:
            return "Home Assistant couldn't get them, but Immich gives them when asked directly."
        case 400:
            return (
                f"Immich doesn't have them any more, or the account Home Assistant uses may not see them{quote}. "
                "Check whether they're in Immich's trash, or belong to someone else."
            )
        case 401:
            return f"Immich doesn't accept Home Assistant's API key{quote}. Give the Immich integration a new one."
        case 403:
            return (
                f"Home Assistant's API key for Immich isn't allowed to view photos{quote}. "
                "In Immich, give the key the asset.view permission."
            )
        case 404:
            return (
                f"Immich has no preview pictures for them{quote}. In Immich, go to Administration → Job Queues → "
                "Generate Thumbnails and run Missing."
            )
        case status if status >= 500:
            return f"Immich failed with HTTP {status}{quote}. Its own log says why."
        case status:
            return f"Immich answered HTTP {status}{quote}."


def _message(body: bytes) -> str:
    """Immich's own words in an error answer, on one line and cut short; blank when there are none."""
    try:
        said = as_dict(json.loads(body)).get("message")
    except ValueError:
        return ""
    return " ".join(as_str(said).split())[:200]
