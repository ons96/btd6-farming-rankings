"""Speedrun.com reference times (optional, single player).

The snapshot is fetched by `farming/tools/fetch_speedrun_reference.py`. It is a
reference only: world-record times are far faster than a typical run, so the
pipeline uses them for rates only when `--speedrun-factor` is given.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .config import DATA_DIR, MODE_FAMILY

DEFAULT_SPEEDRUN_PATH = DATA_DIR / "speedrun_reference.json"

CORE_MODES = {"easy", "medium", "hard", "impoppable", "chimps"}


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



def estimate(
    map_id: str, mode_id: str, path: str | Path = DEFAULT_SPEEDRUN_PATH
) -> dict | None:
    """Speedrun reference for any mode.

    Core modes use their own WR. Other modes borrow the same map's base-family
    WR (ABR/Half Cash/Double HP use Hard, Deflation/Primary use Easy, and so
    on). There is no scaling by round count: WR times are nearly flat per mode,
    and scaling produced misleading values for short modes such as Deflation.
    This is a reference, not a measurement.
    """
    direct = reference(map_id, mode_id, path)
    if direct and mode_id in CORE_MODES:
        return {
            "seconds": direct["seconds"],
            "method": "speedrun_wr",
            "source_mode": mode_id,
            "runs": direct["runs"],
            "wr_date": direct["wr_date"],
            "url": direct["url"],
        }

    family = MODE_FAMILY.get(mode_id)
    candidates: list[str] = []
    if family in CORE_MODES:
        candidates.append(family)
    if mode_id == "impoppable":
        candidates += ["chimps", "hard"]
    elif mode_id == "chimps":
        candidates += ["impoppable", "hard"]
    # Preserve order and drop duplicates.
    candidates = list(dict.fromkeys(candidates))

    for source_mode in candidates:
        if source_mode == mode_id and direct:
            source = direct
        else:
            source = reference(map_id, source_mode, path)
        if not source:
            continue
        method = (
            "speedrun_wr"
            if source_mode == mode_id
            else f"speedrun_from_{source_mode}"
        )
        return {
            "seconds": source["seconds"],
            "method": method,
            "source_mode": source_mode,
            "runs": source["runs"],
            "wr_date": source["wr_date"],
            "url": source["url"],
        }
    return None
