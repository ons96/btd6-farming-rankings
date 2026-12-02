"""Personal medal progress and first-time eligibility.

Progress is intentionally separate from the repository's userconfig.json,
whose medal values may be template/default data. Missing map or mode entries
mean "unknown", which is different from a confirmed "not earned".

Accepted progress JSON shape:

    {
      "schema_version": 1,
      "maps": {
        "logs": {
          "easy": true,          # confirmed earned
          "hard": false,         # confirmed not earned
          "chimps": "unknown"    # explicit unknown
        }
      }
    }

Values may be true/false, "earned"/"not_earned"/"unknown", 1/0 or null.
"""

from __future__ import annotations

import json
from pathlib import Path

TRUE_VALUES = {"true", "earned", "completed", "complete", "yes", "1"}
FALSE_VALUES = {"false", "not_earned", "not earned", "incomplete", "no", "0"}
UNKNOWN_VALUES = {"unknown", "null", "none", ""}


class ProgressError(ValueError):
    pass


def _normalise(value: object, where: str) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in TRUE_VALUES:
            return True
        if text in FALSE_VALUES:
            return False
        if text in UNKNOWN_VALUES:
            return None
    raise ProgressError(
        f"invalid progress value {value!r} at {where}; use true, false, unknown or null"
    )


def load_progress(path: str | Path) -> dict[str, dict[str, bool | None]]:
    path = Path(path)
    if not path.exists():
        raise ProgressError(f"progress file not found at {path}")
    raw = json.loads(path.read_text())
    if not isinstance(raw, dict):
        raise ProgressError("progress file must contain a JSON object")

    maps = raw.get("maps", raw)
    if not isinstance(maps, dict):
        raise ProgressError("progress file 'maps' must be an object")

    progress: dict[str, dict[str, bool | None]] = {}
    for map_id, modes in maps.items():
        if map_id.startswith("_"):
            continue
        if not isinstance(modes, dict):
            raise ProgressError(f"progress for map {map_id!r} must be an object")
        progress[map_id] = {
            mode_id: _normalise(value, f"maps.{map_id}.{mode_id}")
            for mode_id, value in modes.items()
            if not str(mode_id).startswith("_")
        }
    return progress


def first_time_eligibility(
    progress: dict[str, dict[str, bool | None]], map_id: str, mode_id: str
) -> tuple[str, str]:
    """Return (true|false|unknown, source explanation)."""
    modes = progress.get(map_id)
    if modes is None or mode_id not in modes:
        return "unknown", "no entry in progress file"
    value = modes[mode_id]
    if value is True:
        return "false", "medal already earned in progress file"
    if value is False:
        return "true", "medal not earned in progress file"
    return "unknown", "progress explicitly unknown"


def can_earn_first_time(
    progress: dict[str, dict[str, bool | None]],
    map_id: str,
    mode_id: str,
    confirmed_only: bool = False,
) -> bool:
    status, _ = first_time_eligibility(progress, map_id, mode_id)
    if status == "false":
        return False
    if confirmed_only:
        return status == "true"
    return True
