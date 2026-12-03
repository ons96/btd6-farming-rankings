#!/usr/bin/env python3
"""Build the vendored RBE table from a Btd6ModHelper/btd6-game-data checkout.

The pipeline does not need this script at runtime; it only needs the generated
JSON in farming/data/. Run this when you want to refresh the round data for a
new game version.

Usage:
    python farming/tools/build_rbe_data.py \
        --game-data /path/to/btd6-game-data \
        --game-version 50.0 \
        --source-commit 838d6970728214bdddb78e54004d742a2833051e \
        --out farming/data/rbe_rounds_v50.json

The input checkout must contain Rounds/DefaultRoundSet, Rounds/AlternateRoundSet
and Bloons/. A sparse checkout of both directories is enough:

    git clone --filter=blob:none --no-checkout https://github.com/Btd6ModHelper/btd6-game-data
    cd btd6-game-data
    git sparse-checkout init --cone
    git sparse-checkout set Rounds Bloons
    git checkout <commit>

RBE rules implemented (see README):
  * Normal rounds: RBE = bloon health + RBE of every child.
  * Rounds 81+: every non-MOAB bloon has one child; Ceramics become Super
    Ceramics (60 HP, one child, RBE 68; fortified 120 HP, RBE 128);
    MOAB-class health is multiplied by 1 + (round - 80) * 0.02.
  * Round 40 on Easy difficulty: the MOAB has 2/3 health (-67 RBE).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def index_bloon_files(bloons_dir: Path) -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in bloons_dir.glob("*/*.json"):
        name = path.stem
        if name in index:
            raise SystemExit(f"duplicate bloon file for {name}: {index[name]} and {path}")
        index[name] = path
    if not index:
        raise SystemExit(f"no bloon JSON files found under {bloons_dir}")
    return index


class BloonData:
    def __init__(self, index: dict[str, Path]):
        self.index = index
        self.cache: dict[str, dict] = {}

    def get(self, name: str) -> dict:
        if name not in self.cache:
            path = self.index.get(name)
            if path is None:
                raise SystemExit(f"round data references unknown bloon {name!r}")
            raw = json.loads(path.read_text())
            children: list[str] = []
            for behavior in raw.get("behaviors", []):
                if "SpawnChildren" in behavior.get("$type", ""):
                    children = list(behavior.get("children") or [])
            self.cache[name] = {
                "health": float(raw["maxHealth"]),
                "is_moab": bool(raw.get("isMoab")),
                "is_fortified": bool(raw.get("isFortified")),
                "base_id": raw.get("baseId", name),
                "children": children,
            }
        return self.cache[name]


def ramp_factor(round_number: int) -> float:
    """MOAB-class health multiplier for rounds 81-100 (the ranked range)."""
    if round_number <= 80:
        return 1.0
    if round_number <= 100:
        return 1.0 + (round_number - 80) * 0.02
    raise ValueError("this table only covers rounds 1-100")


def rbe_of(
    bloons: BloonData,
    name: str,
    round_number: int,
    moab_health_multiplier: float = 1.0,
) -> float:
    bloon = bloons.get(name)
    health = bloon["health"]
    if bloon["is_moab"]:
        health *= ramp_factor(round_number) * moab_health_multiplier
        return health + sum(
            rbe_of(bloons, child, round_number, moab_health_multiplier)
            for child in bloon["children"]
        )

    if round_number >= 81:
        # Freeplay: non-MOAB bloons have one child. Ceramics are replaced by
        # Super Ceramics, whose whole one-child chain has RBE 68 / 128.
        if bloon["base_id"] == "Ceramic":
            return 128.0 if bloon["is_fortified"] else 68.0
        if bloon["children"]:
            return health + rbe_of(
                bloons, bloon["children"][0], round_number, moab_health_multiplier
            )
        return health

    return health + sum(
        rbe_of(bloons, child, round_number, moab_health_multiplier)
        for child in bloon["children"]
    )


def moab_layer_rbe(
    bloons: BloonData,
    name: str,
    round_number: int,
    moab_health_multiplier: float = 1.0,
) -> float:
    """RBE contribution of MOAB-class health only (no non-blimp children)."""
    bloon = bloons.get(name)
    if not bloon["is_moab"]:
        return 0.0
    health = (
        bloon["health"] * ramp_factor(round_number) * moab_health_multiplier
    )
    return health + sum(
        moab_layer_rbe(bloons, child, round_number, moab_health_multiplier)
        for child in bloon["children"]
    )


def pops_of(bloons: BloonData, name: str, round_number: int) -> int:
    """How many bloon layers are popped by fully popping one of these bloons.

    Counts the bloon itself plus every child layer. From round 81, non-MOAB
    bloons spawn only one child (Super Ceramic rules); MOAB-class children are
    unchanged and recurse normally.
    """
    bloon = bloons.get(name)
    if bloon["is_moab"] or round_number < 81:
        return 1 + sum(
            pops_of(bloons, child, round_number) for child in bloon["children"]
        )
    if bloon["children"]:
        return 1 + pops_of(bloons, bloon["children"][0], round_number)
    return 1


def build_round_set(
    bloons: BloonData, rounds_dir: Path, max_round: int = 100
) -> dict[str, dict[str, float]]:
    data: dict[str, dict[str, float]] = {}
    for round_number in range(1, max_round + 1):
        path = rounds_dir / f"{round_number}.json"
        if not path.exists():
            raise SystemExit(f"missing round file {path}")
        round_data = json.loads(path.read_text())
        total = 0.0
        moab = 0.0
        pops = 0
        groups = []
        for group in round_data.get("groups", []):
            name = group["bloon"]
            count = int(group["count"])
            groups.append({"bloon": name, "count": count})
            total += count * rbe_of(bloons, name, round_number)
            moab += count * moab_layer_rbe(bloons, name, round_number)
            pops += count * pops_of(bloons, name, round_number)
        data[str(round_number)] = {
            "rbe": round(total, 4),
            "moab_layer_rbe": round(moab, 4),
            "non_moab_rbe": round(total - moab, 4),
            "pops": pops,
        }
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-data", required=True, type=Path)
    parser.add_argument("--game-version", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--source-commit-date", default="")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--max-round", type=int, default=100)
    args = parser.parse_args()

    bloons = BloonData(index_bloon_files(args.game_data / "Bloons"))
    standard = build_round_set(
        bloons, args.game_data / "Rounds" / "DefaultRoundSet", args.max_round
    )
    abr = build_round_set(
        bloons, args.game_data / "Rounds" / "AlternateRoundSet", args.max_round
    )

    payload = {
        "schema_version": 2,
        "game_version": args.game_version,
        "source": {
            "repository": "https://github.com/Btd6ModHelper/btd6-game-data",
            "commit": args.source_commit,
            "commit_date": args.source_commit_date,
            "description": (
                "Round compositions and bloon health/children exported from the "
                "BTD6 game by BTD Mod Helper. RBE and pop counts are derived, "
                "not part of the export."
            ),
        },
        "round_sets": {
            "standard": {
                "path": "Rounds/DefaultRoundSet",
                "description": "Standard rounds used by Easy/Medium/Hard/Impoppable/CHIMPS/Deflation.",
                "rounds": standard,
            },
            "alternate": {
                "path": "Rounds/AlternateRoundSet",
                "description": "Alternate Bloons Rounds (ABR).",
                "rounds": abr,
            },
        },
        "easy_round_40_moab_rbe_reduction": 67,
        "validation": {
            "standard_1": standard["1"]["rbe"],
            "standard_40": standard["40"]["rbe"],
            "standard_80": standard["80"]["rbe"],
            "standard_99": standard["99"]["rbe"],
            "standard_100": standard["100"]["rbe"],
            "alternate_99": abr["99"]["rbe"],
            "alternate_100": abr["100"]["rbe"],
            "standard_1_pops": standard["1"]["pops"],
            "standard_100_pops": standard["100"]["pops"],
        },
    }

    expected = {
        "standard_1": 20,
        "standard_40": 616,
        "standard_80": 16656,
        "standard_99": 47424,
        "standard_100": 67200,
        "alternate_99": 97360,
        "alternate_100": 133280,
        "standard_1_pops": 20,
    }
    mismatches = {
        key: (payload["validation"][key], value)
        for key, value in expected.items()
        if abs(payload["validation"][key] - value) > 0.01
    }
    if mismatches:
        print("RBE validation failed; refusing to write data:", file=sys.stderr)
        for key, (got, want) in mismatches.items():
            print(f"  {key}: got {got}, expected {want}", file=sys.stderr)
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n")
    print(
        f"wrote {args.out} ({args.out.stat().st_size} bytes), "
        f"validated round 100 = {standard['100']['rbe']} RBE"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
