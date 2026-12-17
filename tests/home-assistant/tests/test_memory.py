"""Her memory: reading a tidy's answer (tidy.py) and her memory as a to-do list (todo.py)."""

from datetime import datetime

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.lena import tidy
from custom_components.lena.runtime import loaded_core

from .test_lena import setup

NOW = datetime(2026, 11, 30, 9, tzinfo=dt_util.get_default_time_zone())


def _memory() -> list[dict]:
    return [
        {
            "uid": "a",
            "summary": "Alex likes coffee.",
            "about": "Alex",
            "by": "Alex",
            "added": "2026-11-29T09:00:00+00:00",
        },
        {"uid": "b", "summary": "Alex takes it black.", "about": "Alex", "follow_up": "2026-12-01", "asked": "x"},
        {"uid": "c", "summary": "Pineapple on pizza is fine.", "kind": "hers", "added": "not a date"},
        {"uid": "d", "summary": "Sam bikes.", "added": "2026-11-30T08:00:00-08:00"},
    ]


def test_tidy_answers() -> None:
    """Text answers with a thinking section, JSON in words, numbered lines; and what's wrong with others."""
    memory = _memory()
    text = "<think>hmm {not json}</think>\n- [1, 2] Alex likes coffee, black.\n[3]: Pineapple on pizza is fine.\n[4] Sam bikes."
    result = tidy.plan(memory, text, NOW)
    assert result.memory[0]["summary"] == "Alex likes coffee, black."
    assert result.memory[0]["about"] == "Alex" and "by" not in result.memory[0]
    assert result.memory[0]["follow_up"] == "2026-12-01"
    assert tidy.plan(memory, 'Here: {"memories": ["[1] A.", "[2] B.", "[3] C.", "[4] D."]}', NOW).memory
    for answer, error in (
        ("no lines here", "wasn't a list of memory lines"),
        ({"other": []}, "no list of memories"),
        (["no numbers"], "didn't start with the numbers"),
        ([5], "wasn't an object"),
        ([{"text": "", "from": [1]}], "empty or too long"),
        ([{"text": "x", "from": []}], "didn't say which lines"),
        ([{"text": "x", "from": [9]}], "doesn't exist or was already used"),
        ([{"text": "x", "from": [1]}, {"text": "y", "from": [1]}], "doesn't exist or was already used"),
    ):
        with pytest.raises(tidy.TidyError, match=error):
            tidy.plan(memory, answer, NOW)
    notes = tidy.instructions(memory, NOW)
    assert "saved 1 day ago; about Alex" in notes
    assert "to ask about on 2026-12-01, asked" in notes
    assert "saved a while ago; her own opinion" in notes
    assert "saved today" in notes


def test_tidy_examples_name_nobody() -> None:
    """The tidy request names nobody of its own: a model copied the old examples' "Alex" and "Sam" into her
    real memory. Only the names in her memory reach the model.
    """
    memory = [{"uid": str(n), "summary": f"The porch light is on timer {n}."} for n in range(4)]
    asked = tidy.instructions(memory, NOW) + str(tidy.STRUCTURE)
    for name in ("Alex", "Sam", "Pat"):
        assert name not in asked


async def test_memory_list_edits(hass: HomeAssistant) -> None:
    """Editing a line, its follow-up day, ticking it off, and reordering; descriptions say who and whose."""
    await setup(hass)
    core = loaded_core(hass)
    assert core is not None
    core.memory[:] = _memory()
    core.memory_changed()
    await hass.async_block_till_done()
    entity = hass.data["entity_components"]["todo"].get_entity("todo.lena_memory")
    items = {i.uid: i for i in entity.todo_items}
    assert items["a"].description == "About Alex, told by Alex"
    assert items["b"].description == "About Alex, she's asked about it"
    assert items["c"].description == "her own opinion or running joke"
    await hass.services.async_call(
        "todo",
        "update_item",
        {"entity_id": "todo.lena_memory", "item": "a", "rename": "Alex loves coffee.", "due_date": "2026-12-03"},
        blocking=True,
    )
    await hass.services.async_call(
        "todo", "update_item", {"entity_id": "todo.lena_memory", "item": "b", "due_date": None}, blocking=True
    )
    await hass.services.async_call(
        "todo", "update_item", {"entity_id": "todo.lena_memory", "item": "d", "status": "completed"}, blocking=True
    )
    by_uid = {m["uid"]: m for m in core.memory}
    assert by_uid["a"]["summary"] == "Alex loves coffee." and by_uid["a"]["follow_up"] == "2026-12-03"
    assert "follow_up" not in by_uid["b"]
    assert by_uid["d"]["status"] == "completed"
    await entity.async_move_todo_item("c", None)
    await entity.async_move_todo_item("a", "b")
    await entity.async_move_todo_item("gone", None)
    assert [m["uid"] for m in core.memory] == ["c", "b", "a", "d"]
