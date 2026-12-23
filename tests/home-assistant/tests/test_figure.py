"""Her 3D figure (figure.py): nothing anywhere until there's a model, and the right one once there is."""

from pathlib import Path
import struct

from homeassistant.core import HomeAssistant
import pytest

from custom_components.lena import figure

from .test_lena import setup


def model(body: bytes = b"", *, version: int = 2, missing: int = 0) -> bytes:
    """The smallest thing with a .glb's header; [missing]: how many bytes haven't been copied yet."""
    return struct.pack("<4sII", b"glTF", version, 12 + len(body) + missing) + body


@pytest.fixture(autouse=True)
def nothing_shipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """As if Lena came without a model, whether or not she does by now; returns where one would be."""
    shipped = tmp_path / "shipped.glb"
    monkeypatch.setattr(figure, "SHIPPED", shipped)
    return shipped


def put(hass: HomeAssistant, data: bytes) -> Path:
    """Drops a model into the configuration folder."""
    own = Path(hass.config.path("lena", figure.NAME))
    own.parent.mkdir(exist_ok=True)
    own.write_bytes(data)
    return own


async def offered(client) -> str | None:
    """Which model the app is told about."""
    return (await (await client.get("/api/lena/context")).json())["figure"]


async def test_without_a_model(hass: HomeAssistant, hass_client) -> None:
    """The app is told there's none, so it says nothing of it."""
    await setup(hass)
    client = await hass_client()
    assert await offered(client) is None
    assert (await client.get("/api/lena/figure")).status == 404


async def test_dropping_one_in(hass: HomeAssistant, hass_client, nothing_shipped: Path) -> None:
    """It's there without a restart, a new file is a new version, and the household's own wins."""
    await setup(hass)
    client = await hass_client()
    nothing_shipped.write_bytes(model(b"everyone's"))
    shipped = await offered(client)
    assert shipped
    own = put(hass, model(b"ours"))
    first = await offered(client)
    assert first and first != shipped
    response = await client.get("/api/lena/figure")
    assert response.status == 200
    assert response.headers["Content-Type"] == "model/gltf-binary"
    assert await response.read() == model(b"ours")
    put(hass, model(b"ours, new hair"))
    assert await offered(client) not in (None, first)
    own.unlink()
    assert await offered(client) == shipped


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"PNG", "isn't a glTF binary"),
        (model(version=1), "needs glTF 2"),
        (model(b"half", missing=100), "isn't complete"),
        (model(b"x" * 200), "the most a display takes"),
    ],
)
async def test_a_file_that_wont_do(
    hass: HomeAssistant, hass_client, monkeypatch, caplog, data: bytes, why: str
) -> None:
    """It's left alone, and the log says why, once."""
    monkeypatch.setattr(figure, "MAX_BYTES", 200)
    figure._reported.clear()
    await setup(hass)
    client = await hass_client()
    put(hass, data)
    assert await offered(client) is None
    assert await offered(client) is None
    assert caplog.text.count(why) == 1


async def test_a_file_that_cant_be_read(hass: HomeAssistant, hass_client, monkeypatch, caplog) -> None:
    """A folder or a disk that refuses is said once, and breaks nothing else."""
    figure._reported.clear()
    await setup(hass)
    client = await hass_client()
    put(hass, model())

    def refuse(path: Path, size: int) -> str | None:
        raise PermissionError("no")

    monkeypatch.setattr(figure, "_problem", refuse)
    assert await offered(client) is None
    assert await offered(client) is None
    assert caplog.text.count("can't be read") == 1


async def test_only_who_may_use_lena(hass: HomeAssistant, hass_client_no_auth) -> None:
    """The model is asked for with the same rights as everything else of hers."""
    from pytest_homeassistant.common import CLIENT_ID, MockUser

    await setup(hass)
    put(hass, model())
    kid = MockUser(name="Kid").add_to_hass(hass)
    token = hass.auth.async_create_access_token(await hass.auth.async_create_refresh_token(kid, CLIENT_ID))
    client = await hass_client_no_auth()
    assert (await client.get("/api/lena/figure", headers={"Authorization": f"Bearer {token}"})).status == 403
