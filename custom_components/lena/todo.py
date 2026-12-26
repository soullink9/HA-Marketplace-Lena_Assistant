"""Her memory and her own ideas, as to-do lists.

Lena Memory (todo.lena_memory) you can read and edit like any other. Ticking an item off retires it: she only uses
the open ones. A memory's due date is the day she comes back to it ("ask how the vet went"), and its description says
who it's about, who told her, and whether it's one of her own opinions. Changing the due date in Home Assistant
changes when she asks.

Lena Ideas (todo.lena_ideas) is only for reading: what she'd do around the house by herself (thinking.py), newest
first, for deciding whether she may. A list is where Home Assistant shows several lines of text without a card or a
dashboard to set up; a sensor's page only shows a graph of how many there are.
"""

from datetime import date
from typing import Any

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .core import LenaCore
from .entity import LenaEntity
from .runtime import LenaConfigEntry

# Editing her memory only changes the core's memory: nothing to queue.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: LenaConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Her memory and her ideas as to-do lists."""
    async_add_entities([LenaMemory(entry.runtime_data), LenaIdeas(entry.runtime_data)])


class LenaMemory(LenaEntity, TodoListEntity):
    """Lena Memory: what she remembers, as a to-do list you can read and edit in Home Assistant. Each
    item is one fact; ticking it off retires it from her prompt without deleting it.
    """

    _attr_translation_key = "memory"
    _attr_unique_id = "lena_memory"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.MOVE_TODO_ITEM
        | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
    )

    def __init__(self, core: LenaCore) -> None:
        """Reads the list from the core, which owns and saves it."""
        super().__init__(core)
        self._refresh()

    def _refresh(self) -> None:
        """Copies the core's list into the entity's items."""
        self._attr_todo_items = [
            TodoItem(
                summary=m["summary"],
                uid=m["uid"],
                status=TodoItemStatus(m.get("status", "needs_action")),
                due=_day(m.get("follow_up")),
                description=_details(m),
            )
            for m in self._core.memory
        ]

    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Adding an item is telling her to remember it (with its due date as the day to come back to it)."""
        self._core.remember(item.summary or "", follow_up=item.due.isoformat() if isinstance(item.due, date) else None)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Editing an item: its text, or ticking it off (which retires it from her prompt)."""
        for m in self._core.memory:
            if m["uid"] == item.uid:
                if item.summary is not None:
                    m["summary"] = self._core.memory_text(item.summary)  # too long is refused
                if item.status is not None:
                    m["status"] = str(item.status)
                if isinstance(item.due, date):
                    if m.get("follow_up") != item.due.isoformat():
                        m["follow_up"] = item.due.isoformat()
                        m.pop("asked", None)  # a new day to come back to it: she asks again
                elif item.due is None:
                    m.pop("follow_up", None)
        self._core.memory_changed()

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Deleting items forgets them for good."""
        self._core.memory[:] = [m for m in self._core.memory if m["uid"] not in uids]
        self._core.memory_changed()

    async def async_move_todo_item(self, uid: str, previous_uid: str | None = None) -> None:
        """Reordering, by drag and drop in Home Assistant; the order is also the order in her prompt."""
        items = self._core.memory
        moving = next((m for m in items if m["uid"] == uid), None)
        if moving is None:
            return
        items.remove(moving)
        at = (
            0
            if previous_uid is None
            else next((i + 1 for i, m in enumerate(items) if m["uid"] == previous_uid), len(items))
        )
        items.insert(at, moving)
        self._core.memory_changed()

    @callback
    def _updated(self) -> None:
        """The memory changed (she remembered or forgot something): refresh and write the state."""
        self._refresh()
        self.async_write_ha_state()


class LenaIdeas(LenaEntity, TodoListEntity):
    """Lena Ideas: what she'd have done, said or asked by herself, one item each, with when, why and what came of it.
    Diagnostic, like the sensor that counts them, so it isn't exposed to Assist or put on generated dashboards.
    """

    _attr_translation_key = "ideas"
    _attr_unique_id = "lena_ideas"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, core: LenaCore) -> None:
        """Reads the ideas from the core, which keeps them."""
        super().__init__(core)
        self._refresh()

    def _refresh(self) -> None:
        """Her ideas as items, newest first."""
        items = []
        for idea in self._core.thinking.ideas:
            summary, description = self._core.thinking.in_words(idea)
            items.append(
                TodoItem(summary=summary, uid=idea["at"], status=TodoItemStatus.NEEDS_ACTION, description=description)
            )
        self._attr_todo_items = items

    @callback
    def _updated(self) -> None:
        """She had an idea, or something came of one: refresh and write the state."""
        self._refresh()
        self.async_write_ha_state()


def _day(value: str | None) -> date | None:
    """A memory's follow-up day as a date, or None."""
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _details(m: dict[str, Any]) -> str | None:
    """Who a memory is about and who told her, and whether it's her own opinion, as its description."""
    parts = []
    if m.get("about"):
        parts.append(f"About {m['about']}")
    if m.get("by"):
        parts.append(f"told by {m['by']}" if parts else f"Told by {m['by']}")
    if m.get("kind") == "hers":
        parts.append("her own opinion or running joke")
    if m.get("asked"):
        parts.append("she's asked about it")
    return ", ".join(parts) or None
