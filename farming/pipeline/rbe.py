"""RBE (Red Bloon Equivalent) totals from versioned round data.

The vendored table is derived from BTD6 game data for the same game version as
the repository (see farming/data/rbe_rounds_v50.json). It stores, for every
round, the total RBE and the part that comes from MOAB-class health, so mode
modifiers such as Double HP MOABs can be applied without guessing.

RBE is calculated, not measured: it is the total health of all bloons in the
run, including children, under the round's freeplay rules.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .config import (
    ABR_MODES,
    DATA_DIR,
    EASY_ROUND_40_MOAB_RBE_REDUCTION,
    MOAB_HEALTH_MULTIPLIERS,
    RANDOM_ROUND_MODES,
    ROUND_RANGES,
)


class RbeDataError(RuntimeError):
    pass


DEFAULT_RBE_PATH = DATA_DIR / "rbe_rounds_v50.json"


@lru_cache(maxsize=4)
def load_rbe_data(path: str | Path = DEFAULT_RBE_PATH) -> dict:
    path = Path(path)
    if not path.exists():
        raise RbeDataError(
            f"RBE data not found at {path}. Run farming/tools/build_rbe_data.py."
        )
    return json.loads(path.read_text())


def rbe_source(path: str | Path = DEFAULT_RBE_PATH) -> dict:
    data = load_rbe_data(path)
    source = data["source"]
    return {
        "rbe_source": f"{source['repository']}@{source['commit'][:12]}",
        "rbe_game_version": str(data["game_version"]),
        "rbe_round_set_standard": data["round_sets"]["standard"]["path"],
        "rbe_round_set_alternate": data["round_sets"]["alternate"]["path"],
    }


def total_rbe(
    mode_id: str,
    start_round: int | None = None,
    end_round: int | None = None,
    easy_difficulty: bool = False,
    data_path: str | Path = DEFAULT_RBE_PATH,
) -> dict:
    """Return RBE details for one mode.

    Returns a dict with `rbe` and `pops` (float/int or None), `round_set`,
    `notes`, and whether a MOAB-health mode modifier or the Easy round-40
    adjustment was applied. Both are None for Apopalypse, whose waves are
    randomized.
    """
    if mode_id in RANDOM_ROUND_MODES:
        return {
            "rbe": None,
            "pops": None,
            "round_set": None,
            "notes": (
                "Apopalypse uses randomized seeded waves; no deterministic "
                "standard/ABR round set applies."
            ),
            "moab_multiplier_applied": None,
            "easy_round_40_applied": False,
        }

    if mode_id not in ROUND_RANGES:
        raise ValueError(f"unknown mode {mode_id!r}")
    default_start, default_end = ROUND_RANGES[mode_id]
    start_round = default_start if start_round is None else start_round
    end_round = default_end if end_round is None else end_round

    data = load_rbe_data(data_path)
    set_name = "alternate" if mode_id in ABR_MODES else "standard"
    rounds = data["round_sets"][set_name]["rounds"]

    moab_multiplier = MOAB_HEALTH_MULTIPLIERS.get(mode_id)
    total = 0.0
    pops = 0
    pops_available = True
    for round_number in range(start_round, end_round + 1):
        key = str(round_number)
        if key not in rounds:
            raise RbeDataError(f"RBE data has no round {round_number} in {set_name}")
        entry = rounds[key]
        if moab_multiplier is None:
            total += entry["rbe"]
        else:
            total += entry["non_moab_rbe"] + entry["moab_layer_rbe"] * moab_multiplier
        if "pops" in entry:
            pops += int(entry["pops"])
        else:
            pops_available = False

    easy_round_40_applied = False
    if easy_difficulty and start_round <= 40 <= end_round and set_name == "standard":
        total -= EASY_ROUND_40_MOAB_RBE_REDUCTION
        easy_round_40_applied = True

    notes = []
    if moab_multiplier is not None:
        notes.append(f"MOAB-class health x{moab_multiplier:g} for this mode")
    if easy_round_40_applied:
        notes.append("Easy round 40 MOAB health is 2/3 (-67 RBE)")
    if not pops_available:
        notes.append("pop counts missing from the RBE data file")

    return {
        "rbe": round(total, 4),
        "pops": pops if pops_available else None,
        "round_set": set_name,
        "notes": "; ".join(notes),
        "moab_multiplier_applied": moab_multiplier,
        "easy_round_40_applied": easy_round_40_applied,
    }
