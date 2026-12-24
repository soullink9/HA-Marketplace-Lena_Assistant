"""Finding a photo album in Home Assistant's media (Immich, My media): a folder at a time, for Configure > Displays."""

from dataclasses import dataclass

from homeassistant.components.media_player import BrowseMedia
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

# Sources that never hold a photo, only sound, video or live pictures. At the top they all look alike, so they're known by
# name; one that isn't here is offered.
NO_PHOTOS = {"camera", "image", "netatmo", "radio_browser", "reolink", "tts", "unifiprotect", "xbox"}
# Further down, a folder says what's in it.
SOUND_OR_VIDEO = ("audio", "music", "video")


class AlbumError(HomeAssistantError):
    """A folder that can't be opened: gone, or its source doesn't answer."""


@dataclass
class Folder:
    """One folder: its name, the folders in it (by their media source id) and how many photos it has itself."""

    title: str
    folders: dict[str, str]
    photos: int


async def browse(hass: HomeAssistant, media_id: str | None) -> Folder:
    """Opens a folder, or the top (every source there is) without a [media_id]. Raises AlbumError when it can't."""
    from homeassistant.components import media_source  # only when it's there

    try:
        found = await media_source.async_browse_media(hass, media_id, content_filter=is_photo)
    except Exception as error:  # noqa: BLE001 - a source can fail in its own ways; the page says it couldn't be opened
        raise AlbumError(str(error)) from error
    children = found.children or []
    return Folder(
        title=found.title or "",
        folders={
            child.media_content_id: child.title for child in children if child.can_expand and may_hold_photos(child)
        },
        photos=sum(1 for child in children if not child.can_expand and is_photo(child)),
    )


def may_hold_photos(folder: BrowseMedia) -> bool:
    """Whether it makes sense to look for photos in a folder: not in one for sound or video."""
    if folder.media_content_id.removeprefix("media-source://") in NO_PHOTOS:
        return False
    kinds = (folder.media_content_type, folder.media_class, folder.children_media_class)
    return not any(str(kind or "").lower().startswith(SOUND_OR_VIDEO) for kind in kinds)


def is_photo(item: BrowseMedia) -> bool:
    """Whether a media item is a photo. Sources report it differently: some give a MIME type, some only
    a media class.
    """
    return (
        str(getattr(item, "media_content_type", "") or "").startswith("image/")
        or str(getattr(item, "media_class", "")) == "image"
    )
