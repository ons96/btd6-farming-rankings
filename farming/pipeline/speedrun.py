"""Speedrun.com reference times (optional, single player).

The snapshot is fetched by `farming/tools/fetch_speedrun_reference.py`. It is a
reference only: world-record times are far faster than a typical run, so the
pipeline uses them for rates only when `--speedrun-factor` is given.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .config import DATA_DIR

DEFAULT_SPEEDRUN_PATH = DATA_DIR / "speedrun_reference.json"


class SpeedrunDataError(RuntimeError):
    pass


@lru_cache(maxsize=4)
def load_speedrun_data(path: str | Path = DEFAULT_SPEEDRUN_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise SpeedrunDataError(
            f"speedrun reference not found at {path}. "
            "Run farming/tools/fetch_speedrun_reference.py."
        )
    return json.loads(path.read_text())


def reference(
    map_id: str, mode_id: str, path: str | Path = DEFAULT_SPEEDRUN_PATH
) -> dict | None:
    data = load_speedrun_data(path)
    return data.get("maps", {}).get(map_id, {}).get(mode_id)


def source(path: str | Path = DEFAULT_SPEEDRUN_PATH) -> dict:
    data = load_speedrun_data(path)
    return {
        "site": data["source"]["site"],
        "game_url": data["source"]["game_url"],
        "note": data["source"]["note"],
        "maps": len(data.get("maps", {})),
    }
