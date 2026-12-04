#!/usr/bin/env python3
"""Fetch per-map speedrun.com reference times for BTD6 (single player).

Only the five core modes have speedrun leaderboards:
Easy, Medium, Hard, Impoppable and CHIMPS. The snapshot is a reference only;
the pipeline uses it for rates only when `--speedrun-factor` is set.

Usage:
    python farming/tools/fetch_speedrun_reference.py \
        --maps AutoBTD6-data/maps.json \
        --out farming/data/speedrun_reference.json

Speedrun maps are matched to AutoBTD6 map ids by normalised display name.
Maps that only exist in one source are skipped and reported.
"""

from __future__ import annotations

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

GAME_ID = "nd2er3ed"
CATEGORIES = {
    "easy": "9kvyy7ok",
    "medium": "rkljjvrd",
    "hard": "ndx11752",
    "impoppable": "jdre305k",
    "chimps": "zdnox0x2",
}
DIFFICULTY_VALUES = {
    "beginner": "gq7jz6vq",
    "intermediate": "21g8o3nl",
    "advanced": "jqzpymgl",
    "expert": "klrp6rjq",
}
SINGLE_PLAYER = "192x250q"
BASE = "https://www.speedrun.com/api/v1"
USER_AGENT = "btd6-farming-rankings/1.0 (reference snapshot)"


def normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.casefold())


def api(url: str, attempts: int = 3) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return {}
            if error.code in (420, 429) and attempt + 1 < attempts:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    return {}


def leaderboard_url(level_id: str, category_id: str, difficulty: str) -> str:
    return (
        f"https://www.speedrun.com/btd6/level/{level_id}"
        f"?h={category_id}&x={category_id}-rn1gp51n.{SINGLE_PLAYER}"
        f"&var-jlzwzzql={difficulty}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maps", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--delay", type=float, default=0.35)
    parser.add_argument("--game", default=GAME_ID)
    args = parser.parse_args()

    maps = json.loads(args.maps.read_text())
    levels = api(f"{BASE}/games/{args.game}/levels")["data"]
    level_by_name = {normalise(level["name"]): level for level in levels}

    snapshot: dict[str, dict] = {}
    unmatched: list[str] = []
    counts = {mode: 0 for mode in CATEGORIES}
    for map_id, record in maps.items():
        level = level_by_name.get(normalise(record["name"]))
        if level is None:
            unmatched.append(record["name"])
            continue
        difficulty = DIFFICULTY_VALUES[record["category"]]
        entries: dict[str, dict] = {}
        for mode, category_id in CATEGORIES.items():
            url = (
                f"{BASE}/leaderboards/{args.game}/level/{level['id']}/{category_id}"
                f"?var-jlzwzzql={difficulty}&var-rn1gp51n={SINGLE_PLAYER}"
            )
            data = api(url).get("data") or {}
            runs = data.get("runs") or []
            if runs:
                top = runs[0]["run"]
                entries[mode] = {
                    "seconds": top["times"]["primary_t"],
                    "runs": len(runs),
                    "wr_date": top.get("date"),
                    "url": leaderboard_url(level["id"], category_id, difficulty),
                }
                counts[mode] += 1
            time.sleep(args.delay)
        if entries:
            snapshot[map_id] = entries

    payload = {
        "schema_version": 1,
        "source": {
            "site": "speedrun.com",
            "game": args.game,
            "game_url": "https://www.speedrun.com/btd6",
            "categories": CATEGORIES,
            "variable": "single player, 192x250q",
            "note": (
                "Per-map world-record times for the five core modes. Reference "
                "only; do not treat a WR as a typical completion time."
            ),
        },
        "maps": snapshot,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {args.out} ({len(snapshot)} maps)")
    print("covered maps per mode:", counts)
    if unmatched:
        print(f"unmatched maps ({len(unmatched)}): {', '.join(sorted(unmatched))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
