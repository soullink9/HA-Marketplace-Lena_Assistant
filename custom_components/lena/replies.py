"""Reading what Home Assistant's actions answer (calendar events, forecasts, to-do items, AI Task data).

An action's answer is JSON shaped by whichever integration answered it, so nothing in it is taken on trust:
each part is checked to be what's expected, and anything else reads as empty rather than raising halfway
through a briefing or an alert.
"""

from typing import Any


def as_dict(value: object) -> dict[str, Any]:
    """[value] if it's a JSON object, else an empty one."""
    return value if isinstance(value, dict) else {}


def as_list(value: object) -> list[Any]:
    """[value] if it's a JSON list, else an empty one."""
    return value if isinstance(value, list) else []


def as_str(value: object) -> str:
    """[value] if it's text, else empty text."""
    return value if isinstance(value, str) else ""
