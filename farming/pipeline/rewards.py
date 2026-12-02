"""Monkey Money reward calculations.

The reward depends on two independent things:
  * map difficulty (beginner/intermediate/advanced/expert), and
  * the mode's reward group (`cash_group` in gamemodes.json).

It does NOT depend on the mode's displayed difficulty name alone. For example
Impoppable and CHIMPS both use the `impoppable` reward group, while Alternate
Bloons Rounds uses the `hard` reward group.
"""

from __future__ import annotations

import math

from .config import FIRST_TIME_MM_BASE, MAP_REWARD_MULTIPLIER, REPEAT_MM_BASE


class RewardTableError(ValueError):
    pass


def reward_group(mode_record: dict) -> str:
    group = mode_record.get("cash_group")
    if group not in FIRST_TIME_MM_BASE:
        raise RewardTableError(
            f"mode {mode_record.get('name', mode_record)!r} has unknown cash_group {group!r}"
        )
    return group


def _base_reward(table: dict[str, int], map_difficulty: str, group: str) -> int:
    if map_difficulty not in MAP_REWARD_MULTIPLIER:
        raise RewardTableError(f"unknown map difficulty {map_difficulty!r}")
    if group not in table:
        raise RewardTableError(f"unknown reward group {group!r}")
    return table[group] * MAP_REWARD_MULTIPLIER[map_difficulty]


def first_time_mm(
    map_difficulty: str,
    mode_record: dict,
    mo_monkey_money_multiplier: float = 1.0,
) -> int:
    """First-time completion reward, including the optional Mo' Monkey Money bonus.

    The game floors the result after the multiplier: beginner Easy is 75, or 82
    with Mo' Monkey Money (75 * 1.1 = 82.5 -> 82).
    """
    base = _base_reward(FIRST_TIME_MM_BASE, map_difficulty, reward_group(mode_record))
    return int(math.floor(base * mo_monkey_money_multiplier))


def repeat_mm(
    map_difficulty: str,
    mode_record: dict,
    mo_monkey_money_multiplier: float = 1.0,
) -> int:
    """Repeat-completion reward (20% of first-time), with optional Mo' bonus."""
    base = _base_reward(REPEAT_MM_BASE, map_difficulty, reward_group(mode_record))
    return int(math.floor(base * mo_monkey_money_multiplier))


def is_easy_difficulty(mode_record: dict) -> bool:
    """True for modes played on Easy difficulty (Easy, Primary Only, Deflation)."""
    return mode_record.get("group") == "easy"
