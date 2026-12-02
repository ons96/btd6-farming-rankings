"""Player XP calculations for BTD6.

A normal completion awards the sum of the per-round XP for the rounds in the
mode, multiplied by the map difficulty bonus. XP is independent of towers,
pops and cash.

Per-round base XP (before map bonus):
  * rounds 1-20:   40, 60, 80, ... 420   (+20 per round)
  * rounds 21-50:  460, 500, ... 1620    (+40 per round)
  * rounds 51+:    1710, 1800, ...       (+90 per round)

Freeplay reduction (not used for a normal completion, because every ranked
mode ends at its victory round):
  * 30% of normal XP while in freeplay up to round 100
  * 10% of normal XP after round 100

Source: https://bloons.fandom.com/wiki/Experience_Points and the BTD6
developer explanation of round XP.
"""

from __future__ import annotations

from .config import MAP_XP_MULTIPLIER, ROUND_RANGES


def base_round_xp(round_number: int) -> float:
    if round_number < 1:
        return 0.0
    if round_number <= 20:
        return 20.0 * (round_number + 1)
    if round_number <= 50:
        return 420.0 + 40.0 * (round_number - 20)
    return 1620.0 + 90.0 * (round_number - 50)


def round_xp(
    round_number: int,
    map_difficulty: str = "beginner",
    freeplay_start: int | None = None,
) -> float:
    """XP for one round, with map bonus and optional freeplay reduction.

    `freeplay_start` is the last round that pays full XP. Rounds after it are
    reduced (30% through round 100, 10% afterwards).
    """
    xp = base_round_xp(round_number)
    if freeplay_start is not None and round_number > freeplay_start:
        xp *= 0.10 if round_number > 100 else 0.30
    return xp * map_multiplier(map_difficulty)


def map_multiplier(map_difficulty: str) -> float:
    if map_difficulty not in MAP_XP_MULTIPLIER:
        raise ValueError(f"unknown map difficulty {map_difficulty!r}")
    return MAP_XP_MULTIPLIER[map_difficulty]


def completion_xp(
    mode_id: str,
    map_difficulty: str,
    freeplay_start: int | None = None,
) -> float:
    if mode_id not in ROUND_RANGES:
        raise ValueError(f"unknown mode {mode_id!r}")
    start, end = ROUND_RANGES[mode_id]
    return sum(
        round_xp(round_number, map_difficulty, freeplay_start)
        for round_number in range(start, end + 1)
    )
