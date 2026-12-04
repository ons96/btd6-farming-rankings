"""CSV and Markdown reports."""

from __future__ import annotations

import csv
from pathlib import Path

from .benchmarks import ESTIMATE_METHOD_LABELS
from .dataset import CSV_COLUMNS


def _fmt(value: object, digits: int = 2) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        text = f"{value:,.{digits}f}"
        return text
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _md(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def write_csv(rows: list[dict], path: str | Path, columns: list[str] | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = columns or CSV_COLUMNS
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: ("" if row.get(column) is None else row.get(column)) for column in columns})


def filter_first_time(
    rows: list[dict], confirmed_only: bool = False
) -> list[dict]:
    """Rows where a first-time reward can still be earned.

    Unknown progress counts as eligible unless `confirmed_only` is set.
    """
    allowed = {"true"} if confirmed_only else {"true", "unknown"}
    return [row for row in rows if row.get("first_time_eligible") in allowed]


def rank(rows: list[dict], key: str) -> list[dict]:
    return sorted(
        [row for row in rows if row.get(key) is not None],
        key=lambda row: (-float(row[key]), row["map_name"], row["mode_name"]),
    )


SORT_LABELS = {
    "mm": "current Monkey Money per hour (first-time if the medal is available, else repeat)",
    "xp": "player XP per hour",
    "rbe": "RBE per hour",
    "pops": "pops per hour",
}


def _descending(value: object) -> float:
    """Sort helper: bigger first, missing values last."""
    if value is None or value == "":
        return float("inf")
    try:
        return -float(value)
    except (TypeError, ValueError):
        return float("inf")


def sort_rows(rows: list[dict], sort: str = "mm") -> list[dict]:
    """Order rows for the CSV, measured rates first, missing runtimes last.

    Rows without a matching benchmark cannot have a per-hour rate. They are
    kept, after the measured rows, ordered by the same objective's static
    value (reward or XP or RBE per completion) so the file is still useful.
    """
    if sort == "none":
        return list(rows)
    if sort not in SORT_LABELS:
        raise ValueError(f"unknown sort {sort!r}")

    def tiebreak(row: dict) -> tuple[str, str]:
        return (
            str(row.get("map_name", "")).casefold(),
            str(row.get("mode_name", "")).casefold(),
        )

    if sort == "mm":
        key = lambda row: (
            _descending(row.get("current_mm_per_hour")),
            bool(row.get("runtime_is_estimated")),
            _descending(row.get("first_time_mm_effective")),
            _descending(row.get("repeat_mm")),
            *tiebreak(row),
        )
    elif sort == "xp":
        key = lambda row: (
            _descending(row.get("player_xp_per_hour")),
            bool(row.get("runtime_is_estimated")),
            _descending(row.get("player_xp_per_completion")),
            *tiebreak(row),
        )
    elif sort == "pops":
        key = lambda row: (
            _descending(row.get("pops_per_hour")),
            bool(row.get("runtime_is_estimated")),
            _descending(row.get("total_pops")),
            *tiebreak(row),
        )
    else:
        key = lambda row: (
            _descending(row.get("rbe_per_hour")),
            bool(row.get("runtime_is_estimated")),
            _descending(row.get("total_rbe")),
            *tiebreak(row),
        )
    return sorted(rows, key=key)


REWARD_LONG_COLUMNS = [
    "reward_type",
    "map_id",
    "map_name",
    "map_difficulty",
    "mode_id",
    "mode_name",
    "reward_difficulty_group",
    "mm",
    "mm_effective",
    "mm_per_hour",
    "mm_per_hour_effective",
    "reward_available",
    "first_time_eligible",
    "runtime_used_seconds",
    "runtime_is_estimated",
    "runtime_estimate_method",
    "benchmark_runtime_seconds",
    "speedrun_reference_seconds",
    "speedrun_mm_per_hour",
    "mo_monkey_money_multiplier",
]


def reward_rows(rows: list[dict]) -> list[dict]:
    """One row per map/mode and reward type (first_time, repeat).

    Sorted by the rate that applies now: first-time rows use their effective
    rate (0 if the medal is earned), repeat rows use the repeat rate.
    """
    out: list[dict] = []
    for row in rows:
        for reward_type in ("first_time", "repeat"):
            if reward_type == "first_time":
                mm = row.get("first_time_mm")
                effective = row.get("first_time_mm_effective")
                rate = row.get("first_time_mm_per_hour")
                effective_rate = row.get("first_time_mm_per_hour_effective")
                available = row.get("first_time_eligible")
            else:
                mm = row.get("repeat_mm")
                effective = mm
                rate = row.get("repeat_mm_per_hour")
                effective_rate = rate
                available = "true"
            speedrun_seconds = row.get("speedrun_reference_seconds")
            speedrun_factor = row.get("speedrun_factor")
            speedrun_rate = None
            if speedrun_seconds and speedrun_factor:
                speedrun_hours = speedrun_seconds * float(speedrun_factor) / 3600.0
                speedrun_rate = round(float(effective) / speedrun_hours, 2)
            out.append(
                {
                    "reward_type": reward_type,
                    "map_id": row.get("map_id"),
                    "map_name": row.get("map_name"),
                    "map_difficulty": row.get("map_difficulty"),
                    "mode_id": row.get("mode_id"),
                    "mode_name": row.get("mode_name"),
                    "reward_difficulty_group": row.get("reward_difficulty_group"),
                    "mm": mm,
                    "mm_effective": effective,
                    "mm_per_hour": rate,
                    "mm_per_hour_effective": effective_rate,
                    "reward_available": available,
                    "first_time_eligible": row.get("first_time_eligible"),
                    "runtime_used_seconds": row.get("runtime_used_seconds"),
                    "runtime_is_estimated": row.get("runtime_is_estimated"),
                    "runtime_estimate_method": row.get("runtime_estimate_method"),
                    "benchmark_runtime_seconds": row.get(
                        "benchmark_runtime_seconds"
                    ),
                    "speedrun_reference_seconds": speedrun_seconds,
                    "speedrun_mm_per_hour": speedrun_rate,
                    "mo_monkey_money_multiplier": row.get(
                        "mo_monkey_money_multiplier"
                    ),
                }
            )

    out.sort(
        key=lambda item: (
            _descending(item.get("mm_per_hour_effective")),
            bool(item.get("runtime_is_estimated")),
            0 if item.get("reward_type") == "first_time" else 1,
            str(item.get("map_name", "")).casefold(),
            str(item.get("mode_name", "")).casefold(),
        )
    )
    return out


def _table(rows: list[dict], columns: list[tuple[str, str, int]], limit: int) -> str:
    lines = [
        "| # | " + " | ".join(header for header, _, _ in columns) + " |",
        "|---|" + "|".join("---" for _ in columns) + "|",
    ]
    for index, row in enumerate(rows[:limit], start=1):
        cells = [str(index)]
        for _, field, digits in columns:
            value = row.get(field)
            cells.append(_fmt(value, digits))
        lines.append("| " + " | ".join(_md(cell) for cell in cells) + " |")
    return "\n".join(lines)


def _benchmark_label(row: dict) -> str:
    if row.get("runtime_is_estimated"):
        method = row.get("runtime_estimate_method") or "estimate"
        if method == "speedrun_reference":
            factor = row.get("speedrun_factor")
            runs = row.get("speedrun_wr_runs")
            factor_text = f" x{factor:g}" if factor is not None else ""
            runs_text = f", {runs} runs" if runs else ""
            return f"est. speedrun WR{factor_text}{runs_text}"
        label = ESTIMATE_METHOD_LABELS.get(method, method)
        samples = row.get("runtime_estimate_samples")
        versions = row.get("runtime_estimate_versions")
        parts = [f"est. {label}"]
        if samples:
            parts.append(f"n={samples}")
        if versions:
            parts.append(f"v{versions}")
        return ", ".join(parts)
    if not row.get("runtime_source"):
        return ""
    name = str(row["runtime_source"]).replace("\\", "/").split("/")[-1]
    version = row.get("runtime_game_version") or "?"
    return f"{name} (v{version})"


def write_summary(
    rows: list[dict],
    metadata: dict,
    path: str | Path,
    top: int = 10,
    progress_file: str = "",
    first_time_only: bool = False,
    confirmed_only: bool = False,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    rows = prepare_summary_rows(rows)
    eligible_rows = filter_first_time(rows, confirmed_only=confirmed_only)
    with_rates = [row for row in rows if row.get("runtime_used_seconds") is not None]
    eligible_with_rates = [
        row for row in eligible_rows if row.get("runtime_used_seconds") is not None
    ]

    first_now = rank(eligible_with_rates, "first_time_mm_per_hour_effective")
    repeat_now = rank(with_rates, "repeat_mm_per_hour")
    xp_now = rank(with_rates, "player_xp_per_hour")
    rbe_now = rank(with_rates, "rbe_per_hour")
    pops_now = rank(with_rates, "pops_per_hour")
    speedrun_now = rank(with_rates, "speedrun_current_mm_per_hour")

    lines: list[str] = []
    lines.append("# BTD6 farming rankings")
    lines.append("")
    lines.append(
        "Generated by `farming/build_rankings.py` from AutoBTD6 data. "
        "Every row is one map/mode combination. Per-hour values use a measured "
        "win time when one matches the selected version and resolution, otherwise "
        "an estimate from related runs; the table's source label says which."
    )
    lines.append("")
    lines.append("## Configuration")
    lines.append("")
    lines.append(f"- Repository game version: **{metadata['repo_version']}**")
    lines.append(
        f"- Benchmark version filter: **{metadata['benchmark_version']}** "
        f"(resolution **{metadata['resolution']}**)"
    )
    lines.append(
        f"- Mo' Monkey Money multiplier: **{metadata['mo_monkey_money_multiplier']:g}x**"
    )
    lines.append(f"- Progress file: `{progress_file or '(none; all progress unknown)'}`")
    if first_time_only:
        lines.append(
            "- View: **first-time-only** (rows with confirmed earned medals are excluded)"
        )
    if confirmed_only:
        lines.append("- Only progress entries explicitly marked as not earned are included")
    sort_key = metadata.get("sort", "mm")
    if sort_key in SORT_LABELS:
        lines.append(f"- CSV order: **{SORT_LABELS[sort_key]}**.")
    if metadata.get("speedrun_factor"):
        lines.append(
            f"- Speedrun reference: **WR x {metadata['speedrun_factor']:g}** for core "
            "modes without a measured run."
        )
    lines.append("")
    lines.append("## Coverage")
    lines.append("")
    lines.append(f"- Maps: **{metadata['map_count']}**")
    lines.append(f"- Modes: **{metadata['mode_count']}**")
    lines.append(f"- Map/mode combinations in CSV: **{metadata['combination_count']}**")
    lines.append(f"- Playthrough benchmark entries: **{metadata['playthrough_entries']}**")
    lines.append(f"- Combinations with a measured runtime: **{metadata['with_runtime']}**")
    lines.append(f"- Combinations with an estimated runtime: **{metadata.get('with_estimate', 0)}**")
    lines.append(f"- Combinations with rates: **{metadata.get('with_rates', 0)}**")
    lines.append(f"- Combinations with calculated RBE: **{metadata['with_rbe']}**")
    lines.append(f"- Combinations with calculated pops: **{metadata.get('with_pops', 0)}**")
    lines.append(
        f"- Combinations with a speedrun reference: "
        f"**{metadata.get('with_speedrun_reference', 0)}**"
    )
    lines.append(f"- First-time eligible (true or unknown): **{metadata['first_time_eligible']}**")
    lines.append(f"- First-time confirmed eligible: **{metadata['first_time_confirmed']}**")
    lines.append("")
    lines.append(
        "Rates are computed for every combination: measured where the exact version "
        "and resolution exist, otherwise estimated from the same mode on other maps, "
        "the same map in another mode/version, or the base difficulty's runs. "
        "`runtime_is_estimated` and `runtime_estimate_method` mark the difference; "
        "no measured value is overwritten."
    )
    lines.append("")

    def add_ranking(
        title: str,
        intro: str,
        ranked: list[dict],
        columns: list[tuple[str, str, int]],
    ) -> None:
        lines.append(f"## {title}")
        lines.append("")
        lines.append(intro)
        lines.append("")
        if not ranked:
            lines.append("_No combination has a matching measured runtime for this view._")
            lines.append("")
            return
        lines.append(_table(ranked, columns, top))
        lines.append("")
        if len(ranked) > top:
            lines.append(f"_Showing top {top} of {len(ranked)} ranked combinations._")
            lines.append("")

    add_ranking(
        "First-time Monkey Money per hour",
        "Excludes combinations whose medal is confirmed earned. Unknown progress is "
        "kept and marked `unknown` in the CSV."
        + (
            " Rewards include the configured Mo' bonus."
            if metadata["mo_monkey_money_multiplier"] != 1.0
            else ""
        ),
        first_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("First-time MM/h", "first_time_mm_per_hour_effective", 2),
            ("First-time MM", "first_time_mm_effective", 0),
            ("Time (s)", "runtime_used_seconds", 0),
            ("Source", "__benchmark__", 0),
        ],
    )

    add_ranking(
        "Repeat Monkey Money per hour",
        "Repeat completion pays 20% of the first-time reward, so this ranking is "
        "the stable rate after the medal is earned.",
        repeat_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("Repeat MM/h", "repeat_mm_per_hour", 2),
            ("Repeat MM", "repeat_mm", 0),
            ("Time (s)", "runtime_used_seconds", 0),
            ("Source", "__benchmark__", 0),
        ],
    )

    add_ranking(
        "Player XP per hour",
        "Player XP is calculated from the mode's round range and map difficulty bonus; "
        "tower XP is not included.",
        xp_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("XP/h", "player_xp_per_hour", 0),
            ("XP/completion", "player_xp_per_completion", 0),
            ("Time (s)", "runtime_used_seconds", 0),
            ("Source", "__benchmark__", 0),
        ],
    )

    add_ranking(
        "RBE per hour",
        "RBE is calculated from the versioned round data, including late-game MOAB "
        "health ramping and mode modifiers. Apopalypse is excluded because its waves "
        "are randomized.",
        rbe_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("RBE/h", "rbe_per_hour", 0),
            ("Total RBE", "total_rbe", 0),
            ("Time (s)", "runtime_used_seconds", 0),
            ("Source", "__benchmark__", 0),
        ],
    )

    add_ranking(
        "Pops per hour",
        "Pops are counted from the same round data as RBE: the bloon plus every "
        "child layer popped. They approximate progress toward tower unlocks, not "
        "tower XP. Apopalypse is excluded because its waves are randomized.",
        pops_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("Pops/h", "pops_per_hour", 0),
            ("Total pops", "total_pops", 0),
            ("Time (s)", "runtime_used_seconds", 0),
            ("Source", "__benchmark__", 0),
        ],
    )

    add_ranking(
        "Speedrun-reference Monkey Money per hour",
        "Uses speedrun.com WR x factor for every mode: core modes use their own WR, "
        "side modes borrow the same map's base-mode WR. A floor, not a typical run; "
        "set `--speedrun-factor` to your own ratio.",
        speedrun_now,
        [
            ("Map", "map_name", 0),
            ("Mode", "mode_name", 0),
            ("Speedrun MM/h", "speedrun_current_mm_per_hour", 2),
            ("Ref time (s)", "speedrun_reference_seconds", 0),
            ("Factor", "speedrun_factor", 2),
            ("Method", "__speedrun__", 0),
        ],
    )

    lines.append("## First-time-only ranking")
    lines.append("")
    if first_now:
        lines.append(
            f"The best remaining first-time farm in this view is **{first_now[0]['map_name']} "
            f"/ {first_now[0]['mode_name']}** at **{_fmt(first_now[0]['first_time_mm_per_hour_effective'])} MM/h**."
        )
    else:
        lines.append("No first-time-eligible combination has a runtime.")
    lines.append("")
    lines.append(
        "`rankings_first_time.csv` contains every combination where a first-time reward "
        "may still be available (confirmed earned medals removed). Use "
        "`--confirmed-first-time-only` if unknown progress must be excluded too."
    )
    lines.append("")
    lines.append(
        "`rankings_mm.csv` is the same data in long form: one row per map/mode for "
        "`first_time` and one for `repeat`, with `reward_type`, `mm`, `mm_per_hour`, "
        "`reward_available` and the runtime basis."
    )
    lines.append("")

    lines.append("## Best farming choices and trade-offs")
    lines.append("")
    if first_now:
        row = first_now[0]
        basis = "estimated" if row.get("runtime_is_estimated") else "measured"
        lines.append(
            f"- **First-time MM:** {row['map_name']} / {row['mode_name']} leads at "
            f"{_fmt(row['first_time_mm_per_hour_effective'])} MM/h "
            f"({_fmt(row['first_time_mm_effective'])} MM in "
            f"{_fmt(row['runtime_used_seconds'])} s, {basis})."
        )
    if repeat_now:
        row = repeat_now[0]
        lines.append(
            f"- **Repeat MM:** {row['map_name']} / {row['mode_name']} leads at "
            f"{_fmt(row['repeat_mm_per_hour'])} MM/h."
        )
    if xp_now:
        row = xp_now[0]
        lines.append(
            f"- **XP:** {row['map_name']} / {row['mode_name']} leads at "
            f"{_fmt(row['player_xp_per_hour'])} XP/h."
        )
    if rbe_now:
        row = rbe_now[0]
        lines.append(
            f"- **RBE:** {row['map_name']} / {row['mode_name']} leads at "
            f"{_fmt(row['rbe_per_hour'])} RBE/h."
        )
    if pops_now:
        row = pops_now[0]
        lines.append(
            f"- **Pops:** {row['map_name']} / {row['mode_name']} leads at "
            f"{_fmt(row['pops_per_hour'])} pops/h."
        )
    lines.append(
        "- First-time completion pays 5x the repeat reward in the BTD6 table, so clearing "
        "an uncompleted medal once usually beats repeating a slightly faster map. After "
        "the medal, only the repeat rate applies."
    )
    lines.append(
        "- Long Impoppable/CHIMPS runs have large total rewards but also the longest "
        "runtimes; Easy modes are short but pay much less per completion. The runtime "
        "decides the per-hour ranking, not the total reward."
    )
    lines.append(
        f"- {metadata['with_runtime']} of {metadata['combination_count']} combinations "
        "have a measured runtime for the selected version and resolution; the rest use "
        "estimates, so treat close calls between an estimate and a measurement with care."
    )
    lines.append("")

    lines.append("## Sources, assumptions and limitations")
    lines.append("")
    lines.append(f"- **Rewards:** {metadata.get('reward_source', 'Bloons Wiki reward table')}.")
    lines.append("- **Repeat rewards:** 20% of first-time; first-time is 5x repeat in the table.")
    lines.append("- **XP:** BTD6 per-round XP formula; +10% per map difficulty above Beginner. "
                 "Freeplay reductions are implemented but a normal completion ends at its victory round.")
    lines.append(
        f"- **RBE:** {metadata['rbe']['rbe_source']} (game version "
        f"{metadata['rbe']['rbe_game_version']}). Includes Easy round-40 MOAB health, "
        "Double HP MOABs, and rounds 81-100 MOAB health ramping / Super Ceramics."
    )
    lines.append(
        "- **Pops:** counted from the same round data as RBE (bloon + children). "
        "Tower XP is not included: it depends on which towers deal the damage, not "
        "on the map/mode alone."
    )
    lines.append(
        "- **Runtimes:** measured when the exact game version and resolution match. "
        "Otherwise estimated from the same map/mode on another version, the same mode "
        "on other maps, the same map in another mode, or the base difficulty. "
        "`runtime_is_estimated` and `runtime_estimate_method` mark them."
    )
    if metadata.get("speedrun"):
        lines.append(
            "- **Speedrun reference:** speedrun.com per-map world records for Easy, "
            "Medium, Hard, Impoppable and CHIMPS (single player). These are floors, not "
            "typical times; `--speedrun-factor` turns them into an estimate."
        )
    if metadata["rbe"]["rbe_game_version"] != metadata["repo_version"]:
        lines.append(
            f"- **Version warning:** RBE data is v{metadata['rbe']['rbe_game_version']} but the "
            f"repository is v{metadata['repo_version']}. Regenerate the RBE table before trusting "
            "RBE rankings for the new version."
        )
    lines.append("- **Sample counts:** AutoBTD6's normalize script collapsed win_times to one "
                 "average and set attempts/wins to 1, so the preserved sample count reflects "
                 "the file, not the original number of runs.")
    lines.append("- **Apopalypse RBE and pops:** unavailable (randomized seeded waves); "
                 "its XP is calculated.")
    lines.append("- **Progress:** never read from `userconfig.json`; missing entries mean unknown.")
    lines.append("- **Not included:** tower XP, collection events, achievements, co-op, "
                 "Big Bloon Sabotage, and Monkey Knowledge effects on RBE.")
    lines.append("")

    path.write_text("\n".join(lines) + "\n")


def prepare_summary_rows(rows: list[dict]) -> list[dict]:
    """Add the display-only benchmark label used by the Markdown tables."""
    prepared = []
    for row in rows:
        item = dict(row)
        item["__benchmark__"] = _benchmark_label(row)
        method = row.get("speedrun_reference_method") or ""
        if method == "speedrun_wr":
            item["__speedrun__"] = "direct WR"
        elif method.startswith("speedrun_from_"):
            item["__speedrun__"] = f"from {method.removeprefix('speedrun_from_')}"
        else:
            item["__speedrun__"] = ""
        prepared.append(item)
    return prepared
