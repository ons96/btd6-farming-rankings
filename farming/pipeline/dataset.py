"""Build the unified one-row-per-map/mode dataset."""

from __future__ import annotations

import json
from pathlib import Path

from . import benchmarks, progress as progress_mod, rewards, rbe, speedrun, xp
from .config import (
    DATA_DIR,
    REWARD_SOURCE,
    ROUND_RANGES,
    XP_SOURCE,
)

CSV_COLUMNS = [
    "map_id",
    "map_name",
    "map_difficulty",
    "mode_id",
    "mode_name",
    "reward_difficulty_group",
    "round_start",
    "round_end",
    "round_count",
    "first_time_mm",
    "repeat_mm",
    "first_time_mm_effective",
    "mo_monkey_money_multiplier",
    "first_time_eligible",
    "first_time_eligibility_source",
    "benchmark_runtime_seconds",
    "runtime_source",
    "runtime_game_version",
    "runtime_resolution",
    "runtime_native_resolution",
    "runtime_flags",
    "runtime_samples",
    "runtime_win_time_min",
    "runtime_win_time_max",
    "runtime_attempts",
    "runtime_wins",
    "runtime_validation",
    "runtime_candidates",
    "runtime_used_seconds",
    "runtime_is_estimated",
    "estimated_runtime_seconds",
    "runtime_estimate_method",
    "runtime_estimate_samples",
    "runtime_estimate_versions",
    "runtime_estimate_detail",
    "speedrun_wr_seconds",
    "speedrun_wr_runs",
    "speedrun_wr_date",
    "speedrun_wr_url",
    "speedrun_factor",
    "speedrun_reference_seconds",
    "speedrun_reference_method",
    "speedrun_current_mm_per_hour",
    "first_time_mm_per_hour",
    "first_time_mm_per_hour_effective",
    "repeat_mm_per_hour",
    "current_mm_per_hour",
    "player_xp_per_completion",
    "player_xp_per_hour",
    "total_rbe",
    "rbe_per_hour",
    "total_pops",
    "pops_per_hour",
    "xp_source",
    "rbe_source",
    "rbe_game_version",
    "rbe_round_set",
    "reward_source",
    "data_quality_flags",
    "data_quality_notes",
]


def read_repo_version(repo_root: Path) -> str:
    return (repo_root / "version.txt").read_text().strip()


def load_repo_data(repo_root: Path) -> tuple[dict, dict]:
    maps = json.loads((repo_root / "maps.json").read_text())
    modes = json.loads((repo_root / "gamemodes.json").read_text())
    return maps, modes


def build_rows(
    repo_root: str | Path,
    progress: dict[str, dict[str, bool | None]],
    mo_monkey_money_multiplier: float = 1.0,
    benchmark_version: str | None = None,
    resolution: str = "2560x1440",
    rbe_data_path: str | Path = DATA_DIR / "rbe_rounds_v50.json",
    speedrun_factor: float | None = None,
    speedrun_data_path: str | Path = speedrun.DEFAULT_SPEEDRUN_PATH,
) -> tuple[list[dict], dict]:
    """Return (rows, metadata).

    `benchmark_version=None` means "any version"; rows then include a
    runtime_version_mismatch warning. A concrete version never falls back to a
    different version.
    """
    repo_root = Path(repo_root)
    repo_version = read_repo_version(repo_root)
    maps, modes = load_repo_data(repo_root)
    stats = benchmarks.load_stats(repo_root / "playthrough_stats.json")
    samples = benchmarks.iter_samples(stats)
    rbe_meta = rbe.rbe_source(rbe_data_path)
    try:
        speedrun_meta = speedrun.source(speedrun_data_path)
    except speedrun.SpeedrunDataError:
        speedrun_meta = None

    version_filter = None if benchmark_version in (None, "", "any") else benchmark_version
    rows: list[dict] = []

    for map_id, map_record in maps.items():
        map_difficulty = map_record["category"]
        for mode_id, mode_record in modes.items():
            if mode_id not in ROUND_RANGES:
                continue
            start_round, end_round = ROUND_RANGES[mode_id]
            group = rewards.reward_group(mode_record)

            first_mm = rewards.first_time_mm(
                map_difficulty, mode_record, mo_monkey_money_multiplier
            )
            repeat_mm = rewards.repeat_mm(
                map_difficulty, mode_record, mo_monkey_money_multiplier
            )

            eligibility, eligibility_source = progress_mod.first_time_eligibility(
                progress, map_id, mode_id
            )
            first_mm_effective = 0 if eligibility == "false" else first_mm

            completion_xp = xp.completion_xp(mode_id, map_difficulty)
            rbe_result = rbe.total_rbe(
                mode_id,
                start_round,
                end_round,
                easy_difficulty=rewards.is_easy_difficulty(mode_record),
                data_path=rbe_data_path,
            )
            benchmark = benchmarks.select_benchmark(
                stats,
                map_id,
                mode_id,
                version_filter,
                resolution,
                samples=samples,
            )
            speedrun_ref = (
                speedrun.reference(map_id, mode_id, speedrun_data_path)
                if speedrun_meta
                else None
            )
            speedrun_est = (
                speedrun.estimate(map_id, mode_id, speedrun_data_path)
                if speedrun_meta
                else None
            )
            speedrun_rate_factor = 1.0 if speedrun_factor is None else speedrun_factor
            speedrun_hours = (
                None
                if speedrun_est is None
                else speedrun_est["seconds"] * speedrun_rate_factor / 3600.0
            )
            speedrun_mm_per_hour = (
                None
                if speedrun_hours is None
                else round(max(first_mm_effective, repeat_mm) / speedrun_hours, 2)
            )

            flags: list[str] = []
            notes: list[str] = []

            if eligibility == "false":
                flags.append("first_time_earned")
                notes.append(eligibility_source)
            elif eligibility == "true":
                flags.append("first_time_not_earned")
                notes.append(eligibility_source)
            else:
                flags.append("first_time_unknown")
                notes.append(eligibility_source)

            estimate = None
            speedrun_used = False
            if benchmark is None:
                if speedrun_factor and speedrun_ref:
                    estimate = {
                        "runtime_seconds": round(
                            speedrun_ref["seconds"] * speedrun_factor, 3
                        ),
                        "method": "speedrun_reference",
                        "samples": 1,
                        "versions": None,
                        "detail": (
                            f"WR {speedrun_ref['seconds']:.1f}s x "
                            f"{speedrun_factor:g} ({speedrun_ref['runs']} runs)"
                        ),
                    }
                    speedrun_used = True
                else:
                    estimate = benchmarks.estimate_runtime(
                        samples, map_id, mode_id, resolution
                    )

            runtime_hours = None
            runtime_seconds = None
            if benchmark is not None:
                runtime_seconds = benchmark["runtime_seconds"]
                runtime_hours = runtime_seconds / 3600.0
                flags.append("runtime_measured")
                notes.append(f"runtime from {benchmark['runtime_source']}")
                try:
                    same_repo_version = (
                        benchmark["runtime_game_version"] is not None
                        and abs(float(benchmark["runtime_game_version"]) - float(repo_version))
                        < 1e-9
                    )
                except (TypeError, ValueError):
                    same_repo_version = False
                if not same_repo_version:
                    flags.append("runtime_version_mismatch")
                    notes.append(
                        "benchmark version "
                        f"{benchmark['runtime_game_version']} differs from repository "
                        f"version {repo_version}"
                    )
                if rbe_result["rbe"] is not None and benchmark["runtime_game_version"] is not None:
                    try:
                        same_rbe_version = (
                            abs(
                                float(benchmark["runtime_game_version"])
                                - float(rbe_meta["rbe_game_version"])
                            )
                            < 1e-9
                        )
                    except (TypeError, ValueError):
                        same_rbe_version = False
                    if not same_rbe_version:
                        flags.append("rbe_runtime_version_mismatch")
                        notes.append(
                            "runtime version "
                            f"{benchmark['runtime_game_version']} differs from RBE data "
                            f"version {rbe_meta['rbe_game_version']}"
                        )
            elif estimate is not None:
                runtime_seconds = estimate["runtime_seconds"]
                runtime_hours = runtime_seconds / 3600.0
                flags.append("runtime_estimated")
                if speedrun_used:
                    flags.append("runtime_speedrun_reference")
                    notes.append(
                        f"runtime estimated from speedrun WR "
                        f"{speedrun_ref['seconds']:.1f}s x {speedrun_factor:g}"
                    )
                else:
                    notes.append(
                        f"runtime estimated: {estimate['method']} "
                        f"({estimate['detail']}; versions {estimate['versions']})"
                    )
            else:
                flags.append("runtime_unavailable")
                version_text = version_filter or "any version"
                notes.append(
                    f"no recorded win time or estimate for {version_text} at {resolution}"
                )

            if rbe_result["rbe"] is None:
                flags.append("rbe_unavailable")
                notes.append(rbe_result["notes"])
            else:
                flags.append("rbe_calculated_from_round_data")
                try:
                    same_repo_rbe_version = (
                        abs(float(repo_version) - float(rbe_meta["rbe_game_version"]))
                        < 1e-9
                    )
                except (TypeError, ValueError):
                    same_repo_rbe_version = False
                if not same_repo_rbe_version:
                    flags.append("rbe_repo_version_mismatch")
                    notes.append(
                        "RBE data version "
                        f"{rbe_meta['rbe_game_version']} differs from repository "
                        f"version {repo_version}"
                    )
                if rbe_result["moab_multiplier_applied"]:
                    flags.append("rbe_mode_adjustment")
                if rbe_result["easy_round_40_applied"]:
                    flags.append("rbe_easy_round_40_adjusted")
                if rbe_result["notes"]:
                    notes.append(rbe_result["notes"])

            if rbe_result["pops"] is not None:
                flags.append("pops_calculated")
            else:
                flags.append("pops_unavailable")

            flags.append("xp_calculated")

            row = {
                "map_id": map_id,
                "map_name": map_record["name"],
                "map_difficulty": map_difficulty,
                "mode_id": mode_id,
                "mode_name": mode_record["name"],
                "reward_difficulty_group": group,
                "round_start": start_round,
                "round_end": end_round,
                "round_count": end_round - start_round + 1,
                "first_time_mm": first_mm,
                "repeat_mm": repeat_mm,
                "first_time_mm_effective": first_mm_effective,
                "mo_monkey_money_multiplier": mo_monkey_money_multiplier,
                "first_time_eligible": eligibility,
                "first_time_eligibility_source": eligibility_source,
                "benchmark_runtime_seconds": (
                    None if benchmark is None else round(benchmark["runtime_seconds"], 3)
                ),
                "runtime_source": None if benchmark is None else benchmark["runtime_source"],
                "runtime_game_version": (
                    None if benchmark is None else benchmark["runtime_game_version"]
                ),
                "runtime_resolution": (
                    None if benchmark is None else benchmark["runtime_resolution"]
                ),
                "runtime_native_resolution": (
                    None if benchmark is None else benchmark["runtime_native_resolution"]
                ),
                "runtime_flags": None if benchmark is None else benchmark["runtime_flags"],
                "runtime_samples": (
                    None if benchmark is None else benchmark["runtime_samples"]
                ),
                "runtime_win_time_min": (
                    None if benchmark is None else round(benchmark["runtime_win_time_min"], 3)
                ),
                "runtime_win_time_max": (
                    None if benchmark is None else round(benchmark["runtime_win_time_max"], 3)
                ),
                "runtime_attempts": (
                    None if benchmark is None else benchmark["runtime_attempts"]
                ),
                "runtime_wins": None if benchmark is None else benchmark["runtime_wins"],
                "runtime_validation": (
                    None if benchmark is None else benchmark["runtime_validation"]
                ),
                "runtime_candidates": (
                    None if benchmark is None else benchmark["runtime_candidates"]
                ),
                "runtime_used_seconds": (
                    None if runtime_seconds is None else round(runtime_seconds, 3)
                ),
                "runtime_is_estimated": benchmark is None and estimate is not None,
                "estimated_runtime_seconds": (
                    None if estimate is None else round(estimate["runtime_seconds"], 3)
                ),
                "runtime_estimate_method": (
                    None if estimate is None else estimate["method"]
                ),
                "runtime_estimate_samples": (
                    None if estimate is None else estimate["samples"]
                ),
                "runtime_estimate_versions": (
                    None if estimate is None else estimate["versions"]
                ),
                "runtime_estimate_detail": (
                    None if estimate is None else estimate["detail"]
                ),
                "speedrun_wr_seconds": (
                    None if speedrun_ref is None else speedrun_ref["seconds"]
                ),
                "speedrun_wr_runs": (
                    None if speedrun_ref is None else speedrun_ref["runs"]
                ),
                "speedrun_wr_date": (
                    None if speedrun_ref is None else speedrun_ref["wr_date"]
                ),
                "speedrun_wr_url": (
                    None if speedrun_ref is None else speedrun_ref["url"]
                ),
                "speedrun_factor": speedrun_rate_factor,
                "speedrun_reference_seconds": (
                    None if speedrun_est is None else speedrun_est["seconds"]
                ),
                "speedrun_reference_method": (
                    None if speedrun_est is None else speedrun_est["method"]
                ),
                "speedrun_current_mm_per_hour": speedrun_mm_per_hour,
                "first_time_mm_per_hour": (
                    None if runtime_hours is None else round(first_mm / runtime_hours, 2)
                ),
                "first_time_mm_per_hour_effective": (
                    None
                    if runtime_hours is None
                    else round(first_mm_effective / runtime_hours, 2)
                ),
                "repeat_mm_per_hour": (
                    None if runtime_hours is None else round(repeat_mm / runtime_hours, 2)
                ),
                # What this combination pays right now: first-time rate while the
                # medal is available, repeat rate once it is earned.
                "current_mm_per_hour": (
                    None
                    if runtime_hours is None
                    else round(max(first_mm_effective, repeat_mm) / runtime_hours, 2)
                ),
                "player_xp_per_completion": round(completion_xp, 2),
                "player_xp_per_hour": (
                    None
                    if runtime_hours is None
                    else round(completion_xp / runtime_hours, 2)
                ),
                "total_rbe": rbe_result["rbe"],
                "rbe_per_hour": (
                    None
                    if runtime_hours is None or rbe_result["rbe"] is None
                    else round(rbe_result["rbe"] / runtime_hours, 2)
                ),
                "total_pops": rbe_result["pops"],
                "pops_per_hour": (
                    None
                    if runtime_hours is None or rbe_result["pops"] is None
                    else round(rbe_result["pops"] / runtime_hours, 2)
                ),
                "xp_source": XP_SOURCE,
                "rbe_source": rbe_meta["rbe_source"],
                "rbe_game_version": rbe_meta["rbe_game_version"],
                "rbe_round_set": rbe_result["round_set"],
                "reward_source": REWARD_SOURCE,
                "data_quality_flags": ";".join(flags),
                "data_quality_notes": "; ".join(notes),
            }
            rows.append(row)

    metadata = {
        "repo_version": repo_version,
        "map_count": len(maps),
        "mode_count": len(modes),
        "combination_count": len(rows),
        "playthrough_entries": len(stats),
        "benchmark_version": version_filter or "any",
        "resolution": resolution,
        "mo_monkey_money_multiplier": mo_monkey_money_multiplier,
        "reward_source": REWARD_SOURCE,
        "rbe": rbe_meta,
        "speedrun": speedrun_meta,
        "speedrun_factor": speedrun_factor,
        "with_speedrun_reference": sum(
            1 for row in rows if row["speedrun_wr_seconds"] is not None
        ),
        "with_runtime": sum(1 for row in rows if row["benchmark_runtime_seconds"] is not None),
        "with_estimate": sum(1 for row in rows if row["runtime_is_estimated"]),
        "with_rates": sum(1 for row in rows if row["runtime_used_seconds"] is not None),
        "with_rbe": sum(1 for row in rows if row["total_rbe"] is not None),
        "with_pops": sum(1 for row in rows if row["total_pops"] is not None),
        "first_time_eligible": sum(
            1 for row in rows if row["first_time_eligible"] != "false"
        ),
        "first_time_confirmed": sum(
            1 for row in rows if row["first_time_eligible"] == "true"
        ),
    }
    return rows, metadata
