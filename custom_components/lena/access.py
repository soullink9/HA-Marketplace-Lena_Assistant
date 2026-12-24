"""Who may use Lena's web addresses (/api/lena/...): Home Assistant's admins, and the users an admin picks
in Lena's options (Configure → Privacy and memory).

Home Assistant lets every signed-in user call any web address an integration adds. Lena's give out her
memory (what the household told her about each other), who's home, the house's photos, and let a caller
speak for a display. In a household with children's or guests' accounts that's too much, so only admins
get in by default; the accounts the Lena app signs in with are added there when they aren't admins.
"""

from typing import TYPE_CHECKING

from aiohttp import web
from homeassistant.auth.models import User
from homeassistant.components.http import KEY_HASS_USER
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .const import CONF_ACCESS_USERS
from .runtime import loaded_core

if TYPE_CHECKING:
    from .core import LenaCore  # core.py loads hub.py, which uses this module


def allowed(core: LenaCore, user: User | None) -> bool:
    """Whether this Home Assistant user may use Lena's web addresses: an admin, or a user chosen in her
    options. A request without a user (it can't happen behind requires_auth) is refused.
    """
    if user is None or not user.is_active:
        return False
    return user.is_admin or user.id in (core.opt(CONF_ACCESS_USERS) or [])


def refused(view: HomeAssistantView, request: web.Request) -> web.Response | None:
    """The 403 answer for a user who may not use Lena's web addresses, or None to go on. Before she's set
    up there's nothing to give out, and the view says so itself.
    """
    core = loaded_core(request.app[KEY_HASS])
    if core is None or allowed(core, request.get(KEY_HASS_USER)):
        return None
    return view.json_message(
        "This Home Assistant user may not use Lena. An admin can allow it in Lena's options (Who may use Lena), "
        "or sign in with an admin account.",
        status_code=403,
    )
