"""Pipeline-wide constants and small helpers."""

from __future__ import annotations

import os
from pathlib import Path


def _find_repo_root() -> Path:
    """Locate the AutoBTD6 data files.

    Order: explicit env var, the checkout this pipeline sits inside, then the
    vendored `AutoBTD6-data/` directory used by the standalone repo.
    """
    env = os.environ.get("AUTOBTD6_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    embedded = Path(__file__).resolve().parents[2]
    if (embedded / "maps.json").exists():
        return embedded
    local = Path.cwd() / "AutoBTD6-data"
    if (local / "maps.json").exists():
        return local
    return embedded


REPO_ROOT = _find_repo_root()
FARMING_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = FARMING_DIR / "data"
DEFAULT_OUTPUT_DIR = FARMING_DIR / "output"

# Starting and ending round for each BTD6 game mode. Sources:
#   https://bloons.fandom.com/wiki/Rounds_(BTD6)
#   https://bloon.games/tools/round-cash-calculator/
# Easy 1-40, Medium 1-60, Hard 3-80, Impoppable/CHIMPS 6-100,
# ABR 3-80, Deflation 31-60, Apopalypse 1-60.
ROUND_RANGES: dict[str, tuple[int, int]] = {
    "easy": (1, 40),
    "primary_only": (1, 40),
    "deflation": (31, 60),
    "medium": (1, 60),
    "military_only": (1, 60),
    "reverse": (1, 60),
    "apopalypse": (1, 60),
    "hard": (3, 80),
    "magic_monkeys_only": (3, 80),
    "double_hp_moabs": (3, 80),
    "half_cash": (3, 80),
    "alternate_bloons_rounds": (3, 80),
    "impoppable": (6, 100),
    "chimps": (6, 100),
}

# Mode -> base difficulty family, used only for runtime estimation when a mode
# has no recorded times of its own.
MODE_FAMILY: dict[str, str] = {
    "easy": "easy",
    "primary_only": "easy",
    "deflation": "easy",
    "medium": "medium",
    "military_only": "medium",
    "reverse": "medium",
    "apopalypse": "medium",
    "hard": "hard",
    "magic_monkeys_only": "hard",
    "double_hp_moabs": "hard",
    "half_cash": "hard",
    "alternate_bloons_rounds": "hard",
    "impoppable": "impoppable",
    "chimps": "impoppable",
}

# Modes whose rounds come from the AlternateRoundSet instead of the default set.
ABR_MODES = {"alternate_bloons_rounds"}

# Modes with randomized/seeded waves. RBE cannot be derived from one round set.
RANDOM_ROUND_MODES = {"apopalypse"}

# Mode -> multiplier applied to every MOAB-class health layer for RBE.
# Double HP MOABs is exactly that: MOAB-class health is doubled.
MOAB_HEALTH_MULTIPLIERS: dict[str, float] = {
    "double_hp_moabs": 2.0,
}

# Map difficulty -> player XP multiplier. Beginner is the baseline.
MAP_XP_MULTIPLIER: dict[str, float] = {
    "beginner": 1.0,
    "intermediate": 1.1,
    "advanced": 1.2,
    "expert": 1.3,
}

# Map difficulty -> multiplier used by the Monkey Money reward table.
MAP_REWARD_MULTIPLIER: dict[str, int] = {
    "beginner": 1,
    "intermediate": 2,
    "advanced": 3,
    "expert": 4,
}

# Monkey Money reward table, first-time and repeat (completed) base values.
# Source: https://bloons.fandom.com/wiki/Monkey_Money_(BTD6) (v49.0 table,
# still current for the repo's v50.0 data), template Template:Rewards_BTD6.
# The reward group is the mode's `cash_group`, not its displayed difficulty.
FIRST_TIME_MM_BASE: dict[str, int] = {
    "easy": 75,
    "medium": 125,
    "hard": 200,
    "impoppable": 300,
}
REPEAT_MM_BASE: dict[str, int] = {
    "easy": 15,
    "medium": 25,
    "hard": 40,
    "impoppable": 60,
}

# Easy-difficulty round 40 MOAB has 2/3 of its normal health, hence -67 RBE.
EASY_ROUND_40_MOAB_RBE_REDUCTION = 67

REWARD_SOURCE = (
    "Bloons Wiki Monkey Money (BTD6) reward table, "
    "https://bloons.fandom.com/wiki/Monkey_Money_(BTD6)"
)
XP_SOURCE = (
    "BTD6 round XP formula (rounds 1-20 +20/round, 21-50 +40/round, "
    "51+ +90/round; +10% per map difficulty above Beginner)"
)


def as_bool(value: object) -> bool:
    """Parse common truthy CLI/config values without surprising strings."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return False
