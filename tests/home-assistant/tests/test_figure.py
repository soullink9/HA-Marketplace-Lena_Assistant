"""Her 3D figure (figure.py): nothing anywhere until there's a model, and the right one once there is."""

from pathlib import Path
import struct

from homeassistant.core import HomeAssistant
import pytest

from custom_components.lena import figure, wardrobe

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


async def her(client) -> tuple[str | None, dict | None]:
    """The whole of what the app is told about her: a model as it is, and one with clothes of its own."""
    said = await (await client.get("/api/lena/context")).json()
    return said["figure"], said["dressed"]


BARE = b'{"nodes":[{"extras":{"wears":"outfits"}}]}'


def hang(shipped: Path, name: str, data: bytes) -> Path:
    """Puts an outfit beside the model that comes with Lena."""
    folder = shipped.parent / figure.OUTFITS
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.glb").write_bytes(data)
    return folder / f"{name}.glb"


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
    for url in ("/api/lena/figure", "/api/lena/figure/outfit/fairy-dress"):
        assert (await client.get(url, headers={"Authorization": f"Bearer {token}"})).status == 403


async def test_dressed(hass: HomeAssistant, hass_client, nothing_shipped: Path, monkeypatch) -> None:
    """A model with clothes of its own is told apart from one that's whole, always with something to wear."""
    monkeypatch.setattr(wardrobe, "choose", lambda *args, **kwargs: ["pajamas", "fairy-dress"])
    await setup(hass)
    client = await hass_client()
    nothing_shipped.write_bytes(model(BARE))
    assert await her(client) == (None, None)  # nothing to wear, so nobody's shown
    dress = hang(nothing_shipped, "fairy-dress", model(b"petals"))
    whole, dressed = await her(client)
    assert whole is None  # what an older app looks at: it would show her without the dress
    assert dressed and dressed["outfit"] == "fairy-dress"
    response = await client.get("/api/lena/figure/outfit/fairy-dress")
    assert response.status == 200
    assert await response.read() == model(b"petals")
    # Another dress under the same name is fetched again; she isn't.
    dress.write_bytes(model(b"longer petals"))
    _, again = await her(client)
    assert again["version"] == dressed["version"]
    assert again["outfit_version"] != dressed["outfit_version"]
    hang(nothing_shipped, "pajamas", model(b"stars"))
    assert (await her(client))[1]["outfit"] == "pajamas"


async def test_written_again(hass: HomeAssistant, hass_client, nothing_shipped: Path) -> None:
    """An update of Lena writes every file again: what's in them is the same, so no display downloads them again."""
    import os

    await setup(hass)
    client = await hass_client()
    nothing_shipped.write_bytes(model(b"her"))
    first = await offered(client)
    os.utime(nothing_shipped, (1, 1))
    assert await offered(client) == first


async def test_outfits_of_the_households_own(hass: HomeAssistant, nothing_shipped: Path) -> None:
    """One in the configuration folder goes over the one with the same name, and joins the others."""
    nothing_shipped.write_bytes(model(BARE))
    hang(nothing_shipped, "fairy-dress", model(b"everyone's"))
    hang(nothing_shipped, "christmas", model(b"red"))
    own = Path(hass.config.path("lena", figure.NAME))
    own.parent.mkdir(exist_ok=True)
    ours = hang(own, "fairy-dress", model(b"ours"))
    found = figure.look_for(own)
    assert found and found.bare
    assert found.path == nothing_shipped
    assert found.outfits["fairy-dress"].path == ours
    assert set(found.outfits) == {"fairy-dress", "christmas"}


async def test_an_outfit_that_isnt_there(hass: HomeAssistant, hass_client, nothing_shipped: Path) -> None:
    """Only what was found is sent, whatever name is asked for."""
    await setup(hass)
    client = await hass_client()
    assert (await client.get("/api/lena/figure/outfit/fairy-dress")).status == 404
    nothing_shipped.write_bytes(model(BARE))
    hang(nothing_shipped, "fairy-dress", model())
    assert (await client.get("/api/lena/figure/outfit/tutu")).status == 404
    for name in ("..%2Fshipped", "..%2F..%2Fsecrets.yaml"):  # Home Assistant itself refuses most of these
        assert (await client.get(f"/api/lena/figure/outfit/{name}")).status in (400, 404)
