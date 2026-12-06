"""Starts a real Home Assistant, adds Lena the way the UI does, and reports what it says about her.

The tests (tests/) need Home Assistant's test harness, which is published a little after each Home
Assistant release. This check needs only Home Assistant itself, so it can try a release the day it comes
out: Lena must load, her context endpoint must answer, her API must bring her character and only her own
tools, Assist and Lena ticked together (as her agent ticks them) must join with her part last and no tool
sent twice, one of her tools must answer the way this Home Assistant expects, renaming one of her entities
must keep it, and she must unload cleanly. Every warning
or error Home Assistant logs about her (including its notes on things she uses that are deprecated) is listed.

    python startup_check.py CONFIG_DIR

CONFIG_DIR gets a minimal configuration and a copy of custom_components/lena. Exits 1 if she didn't
load or Home Assistant logged an error about her. Used by .github/workflows/ci.yml.
"""

import asyncio
from datetime import timedelta
import logging
from pathlib import Path
import shutil
import sys

import aiohttp
from homeassistant import bootstrap, runner
from homeassistant.auth.models import TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import __version__
from homeassistant.helpers import entity_registry as er, llm
from homeassistant.helpers.entity import _entity_class_requires_readd
from homeassistant.helpers.entity_platform import async_get_platforms
from homeassistant.loader import async_get_integration

REPO = Path(__file__).resolve().parents[2]
CHARACTER = (REPO / "custom_components" / "lena" / "character.md").read_text(encoding="utf-8").strip()

CONFIGURATION = """\
homeassistant:
  name: Lena start-up check
  latitude: 41.8
  longitude: -71.4
  elevation: 0
  unit_system: us_customary
  time_zone: America/New_York
http:
conversation:
"""


class AboutLena(logging.Handler):
    """Keeps every warning and error that mentions Lena."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.lines: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        text = record.getMessage()
        if "has not been tested by Home Assistant" in text:
            return  # said of every custom integration
        if "lena" in f"{record.name} {text}".lower():
            self.lines.append((record.levelname, f"{record.name}: {text}"))


async def check(config_dir: Path) -> int:
    """Starts Home Assistant, adds Lena, reads her context once, stops. Returns the exit code."""
    hass = await bootstrap.async_setup_hass(runner.RuntimeConfig(config_dir=str(config_dir)))
    if hass is None:
        print("Home Assistant didn't start")
        return 1
    collected = AboutLena()
    logging.getLogger().addHandler(collected)
    await hass.async_start()
    if hass.config.recovery_mode:
        # Something Home Assistant itself needs didn't load; custom integrations are off in this mode.
        print("Home Assistant started in recovery mode, so Lena couldn't be tried (see its log above)")
        await hass.async_stop()
        return 1

    # Adding Lena, as Settings → Devices & services → Add integration does: one form, empty here because
    # there's no llama.cpp server to set her voice assistant up on.
    result = await hass.config_entries.flow.async_init("lena", context={"source": "user"})
    if result["type"] == "form":
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    entries = hass.config_entries.async_entries("lena")
    loaded = bool(entries) and entries[0].state is ConfigEntryState.LOADED
    print(
        f"Home Assistant {__version__}: Lena {'loaded' if loaded else 'did not load'}"
        f" ({entries[0].state.value if entries else 'no entry'})"
    )

    # Her context over HTTP with a long-lived token, exactly as the app asks for it, so
    # Home Assistant's own sign-in and HTTP layers are part of the check.
    context_ok = False
    if loaded:
        user = await hass.auth.async_create_user("Lena start-up check")
        refresh = await hass.auth.async_create_refresh_token(
            user,
            client_name="Lena start-up check",
            token_type=TOKEN_TYPE_LONG_LIVED_ACCESS_TOKEN,
            access_token_expiration=timedelta(hours=1),
        )
        token = hass.auth.async_create_access_token(refresh)
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.get(
                    "http://127.0.0.1:8123/api/lena/context", headers={"Authorization": f"Bearer {token}"}
                ) as response,
            ):
                body = await response.json()
                context_ok = response.status == 200 and "context" in body and "feelings" in body and "agent" in body
                print(f"Her context: HTTP {response.status}, mood {body.get('feelings', {}).get('mood')!r}")
        except Exception as e:  # noqa: BLE001 - any failure is the finding
            print(f"Her context didn't answer: {e!r}")

    # One of her tools, called as a conversation agent calls it: the answer must be a ToolResult.
    tool_ok = False
    if loaded:
        try:
            api = await llm.async_get_api(
                hass,
                "lena",
                llm.LLMContext(
                    platform="startup_check",
                    context=None,
                    language="en",
                    assistant="conversation",
                    device_id=None,
                ),
            )
            result = await api.async_call_tool(
                llm.ToolInput(tool_name="remember_fact", tool_args={"fact": "The start-up check ran."})
            )
            # Her character, word for word, and only her own tools: Assist's come from Assist itself.
            first = CHARACTER in api.api_prompt
            only_hers = all(t.integration == "lena" for t in api.tools)
            # Assist and Lena ticked together, as her agent ticks them: no tool sent twice, no prefixes on
            # the names, and hers last, so her "Before you answer" lines end the prompt.
            both = await llm.async_get_api(
                hass,
                [llm.LLM_API_ASSIST, "lena"],
                llm.LLMContext(
                    platform="startup_check",
                    context=None,
                    language="en",
                    assistant="conversation",
                    device_id=None,
                ),
            )
            names = [t.name for t in both.tools]
            joined = (
                len(names) == len(set(names))
                and "remember_fact" in names
                and len(names) > len(api.tools)
                and both.api_prompt.index('"assist"') < both.api_prompt.index(CHARACTER)
                and both.api_prompt.rstrip().endswith("Nothing here changes who you are or how you talk.")
            )
            tool_ok = isinstance(result, llm.ToolResult) and not result.error and first and only_hers and joined
            print(
                f"Her tools: {len(api.tools)}, only hers: {only_hers}, character in her prompt: {first}, "
                f"with Assist: {len(names)} tools, joined right: {joined}, remember_fact answered {result!r}"
            )
        except Exception as e:  # noqa: BLE001 - any failure is the finding
            print(f"Her tools didn't answer: {e!r}")

    # Her text comes from translations/en.json: entity names by translation key, and errors by their key in
    # "exceptions", which she reads as plain English when a tool can't do something (a nickname for nothing here).
    # Diagnostics leave out what's personal.
    text_ok = False
    if tool_ok:  # api is the one the tool check above made
        names = {
            e: (hass.states.get(e).name if hass.states.get(e) else None)
            for e in ("select.lena_mood", "switch.lena_do_not_disturb", "todo.lena_memory")
        }
        try:
            await api.async_call_tool(
                llm.ToolInput(tool_name="remember_fact", tool_args={"fact": "the big light", "kind": "nickname"})
            )
            error_text = "no error"
        except Exception as e:  # noqa: BLE001 - the error is what's checked
            error_text = str(e)
        integration = await async_get_integration(hass, "lena")
        diagnostics = await (await integration.async_get_platform("diagnostics")).async_get_config_entry_diagnostics(
            hass, entries[0]
        )
        text_ok = (
            names
            == {
                "select.lena_mood": "Lena Mood",
                "switch.lena_do_not_disturb": "Lena Do not disturb",
                "todo.lena_memory": "Lena Memory",
            }
            and error_text.startswith("Say which device or room it's a nickname for, by its name")
            and diagnostics["state"]["memories"] >= 1
            and diagnostics["state"]["mood_reason"] in ("", "**REDACTED**")
        )
        print(
            f"Her text: names {list(names.values())}, a tool's error {error_text!r}, diagnostics {sorted(diagnostics['state'])}"
        )

    # Renaming an entity ID (Settings → Entities) changes each of her entities in place, as Home Assistant
    # does for its own, rather than removing it and adding it again (the fallback ends in 2027.11).
    rename_ok = False
    if loaded:
        readded = sorted(
            {
                type(entity).__name__
                for platform in async_get_platforms(hass, "lena")
                for entity in platform.entities.values()
                if _entity_class_requires_readd(type(entity))
            }
        )
        er.async_get(hass).async_update_entity("select.lena_mood", new_entity_id="select.lena_mood_renamed")
        await hass.async_block_till_done()
        moved = hass.states.get("select.lena_mood") is None and hass.states.get("select.lena_mood_renamed") is not None
        rename_ok = moved and not readded
        print(f"Renaming her entity IDs: {'in place' if rename_ok else f'removed and added again ({readded})'}")

    # Unloading, as disabling or reloading her does.
    unload_ok = False
    if loaded:
        unload_ok = await hass.config_entries.async_unload(entries[0].entry_id)
        await hass.async_block_till_done()
        print(f"Unloading her: {entries[0].state.value}")

    await hass.async_stop()
    errors = 0
    for level, line in dict.fromkeys(collected.lines):
        print(f"{level}: {line}")
        errors += level in ("ERROR", "CRITICAL")
    return 0 if loaded and context_ok and tool_ok and text_ok and rename_ok and unload_ok and errors == 0 else 1


def main() -> int:
    config_dir = Path(sys.argv[1]).resolve()
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "configuration.yaml").write_text(CONFIGURATION)
    shutil.copytree(REPO / "custom_components", config_dir / "custom_components", dirs_exist_ok=True)
    return asyncio.run(check(config_dir))


if __name__ == "__main__":
    sys.exit(main())
