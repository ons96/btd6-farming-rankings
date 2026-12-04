"""Runtime benchmarks from AutoBTD6's playthrough_stats.json.

A benchmark is selected strictly by map, mode, game version and window
resolution. Samples from different game versions are never averaged. When no
exact benchmark exists, `estimate_runtime` supplies a labelled estimate from
related runs; the caller records which one it used.

The repository's normalize_playthrough_stats.py collapsed win_times to a single
average and set attempts/wins to 1, so the sample count preserved here is what
the file actually contains, not the original number of recorded runs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import mean, median

from .config import MODE_FAMILY, ROUND_RANGES

RESOLUTION_RE = re.compile(r"^\d+x\d+$")

ESTIMATE_METHOD_LABELS = {
    "same_map_mode_other_version": "same map+mode, other version",
    "same_map_mode_other_resolution": "same map+mode, other resolution",
    "same_mode": "same mode, other maps/versions",
    "same_map_family": "same map, same base difficulty",
    "same_map": "same map, other mode",
    "base_difficulty": "same base difficulty, other maps",
    "global": "all recorded runs",
    "speedrun_reference": "speedrun.com WR x factor",
}


class BenchmarkError(ValueError):
    pass


def load_stats(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise BenchmarkError(f"playthrough stats not found at {path}")
    return json.loads(path.read_text())


def parse_playthrough_filename(filename: str) -> dict:
    """Parse `playthroughs/<map>#<mode>#<res>#<flags>.btd6`."""
    base = filename.replace("\\", "/").split("/")[-1]
    if base.endswith(".btd6"):
        base = base[:-5]
    parts = base.split("#")
    if len(parts) < 3:
        raise BenchmarkError(f"cannot parse playthrough filename {filename!r}")
    return {
        "map_id": parts[0],
        "mode_id": parts[1],
        "native_resolution": parts[2],
        "flags": parts[3:],
    }


def version_matches(record_version: object, requested: str | float | None) -> bool:
    """Exact version match; unknown versions never match a specific version."""
    if requested is None:
        return True
    if record_version is None:
        return False
    try:
        return abs(float(record_version) - float(requested)) < 1e-9
    except (TypeError, ValueError):
        return False


def iter_samples(stats: dict) -> list[dict]:
    samples: list[dict] = []
    for filename, record in stats.items():
        if not isinstance(record, dict):
            continue
        info = parse_playthrough_filename(filename)
        version = record.get("version")
        for resolution, resolution_data in record.items():
            if not RESOLUTION_RE.match(str(resolution)):
                continue
            if not isinstance(resolution_data, dict):
                continue
            validation = resolution_data.get("validation_result")
            for mode_id, mode_data in resolution_data.items():
                if mode_id == "validation_result" or not isinstance(mode_data, dict):
                    continue
                win_times = mode_data.get("win_times") or []
                if not win_times:
                    continue
                try:
                    win_times = [float(value) for value in win_times]
                except (TypeError, ValueError):
                    continue
                samples.append(
                    {
                        "filename": filename,
                        "map_id": info["map_id"],
                        "mode_id": mode_id,
                        "native_resolution": info["native_resolution"],
                        "resolution": str(resolution),
                        "flags": info["flags"],
                        "version": None if version is None else float(version),
                        "validation_result": validation,
                        "attempts": mode_data.get("attempts"),
                        "wins": mode_data.get("wins"),
                        "win_times": win_times,
                        "mean_win_time": mean(win_times),
                    }
                )
    return samples


def select_benchmark(
    stats: dict,
    map_id: str,
    mode_id: str,
    game_version: str | float | None,
    resolution: str,
    samples: list[dict] | None = None,
) -> dict | None:
    """Best matching benchmark, or None.

    "Best" means the fastest mean win time among matching playthroughs. Only one
    playthrough is selected; win times from different files or versions are
    never pooled. Pass a precomputed `samples` list when selecting many rows.
    """
    candidates = [
        sample
        for sample in (samples if samples is not None else iter_samples(stats))
        if sample["map_id"] == map_id
        and sample["mode_id"] == mode_id
        and sample["resolution"] == resolution
        and version_matches(sample["version"], game_version)
    ]
    if not candidates:
        return None
    selected = min(
        candidates,
        key=lambda sample: (sample["mean_win_time"], sample["filename"]),
    )
    win_times = selected["win_times"]
    return {
        "runtime_seconds": selected["mean_win_time"],
        "runtime_samples": len(win_times),
        "runtime_win_time_min": min(win_times),
        "runtime_win_time_max": max(win_times),
        "runtime_source": selected["filename"],
        "runtime_game_version": (
            None if selected["version"] is None else f"{selected['version']:.1f}"
        ),
        "runtime_resolution": selected["resolution"],
        "runtime_native_resolution": selected["native_resolution"],
        "runtime_flags": "#".join(selected["flags"]),
        "runtime_validation": selected["validation_result"],
        "runtime_attempts": selected["attempts"],
        "runtime_wins": selected["wins"],
        "runtime_candidates": len(candidates),
    }


def _round_count(mode_id: str) -> int | None:
    span = ROUND_RANGES.get(mode_id)
    if span is None:
        return None
    return span[1] - span[0] + 1


def _version_text(samples: list[dict]) -> str:
    versions = {sample["version"] for sample in samples if sample["version"] is not None}
    if not versions:
        return "unknown"
    return ", ".join(f"{version:g}" for version in sorted(versions))


def _result(
    method: str,
    seconds: float,
    samples: list[dict],
    detail: str,
) -> dict:
    return {
        "runtime_seconds": round(seconds, 3),
        "method": method,
        "samples": len(samples),
        "versions": _version_text(samples),
        "detail": detail,
    }


def estimate_runtime(
    samples: list[dict],
    map_id: str,
    mode_id: str,
    resolution: str,
) -> dict | None:
    """Estimate a runtime from related recorded runs.

    Used only when no exact version+resolution benchmark exists. Order, from
    most to least similar:
      1. same map+mode, another version (same resolution, then any)
      2. same mode, other maps (per-round rate)
      3. same map, same base difficulty, other mode
      4. same map, any mode
      5. same base difficulty, other maps
      6. all runs
    Per-round scaling assumes time grows with the number of rounds; it cannot
    model mode restrictions, so those effects are not estimated.
    """
    target_rounds = _round_count(mode_id)
    if target_rounds is None:
        return None

    def has_res(sample: dict) -> bool:
        return sample["resolution"] == resolution

    def direct(cands: list[dict], method: str) -> dict:
        times = [sample["mean_win_time"] for sample in cands]
        return _result(
            method,
            median(times),
            cands,
            f"median of {len(cands)} recorded run(s)",
        )

    def scaled(cands: list[dict], method: str) -> dict | None:
        rates = []
        used = []
        for sample in cands:
            rounds = _round_count(sample["mode_id"])
            if rounds is None:
                continue
            rates.append(sample["mean_win_time"] / rounds)
            used.append(sample)
        if not rates:
            return None
        per_round = median(rates)
        return _result(
            method,
            per_round * target_rounds,
            used,
            f"median {per_round:.2f}s/round x {target_rounds} rounds "
            f"from {len(used)} run(s)",
        )

    same_map_mode = [
        sample
        for sample in samples
        if sample["map_id"] == map_id and sample["mode_id"] == mode_id
    ]
    if same_map_mode:
        matching_res = [sample for sample in same_map_mode if has_res(sample)]
        if matching_res:
            return direct(matching_res, "same_map_mode_other_version")
        return direct(same_map_mode, "same_map_mode_other_resolution")

    family = MODE_FAMILY.get(mode_id)
    same_mode = [sample for sample in samples if sample["mode_id"] == mode_id]
    same_map = [sample for sample in samples if sample["map_id"] == map_id]
    same_family = [
        sample
        for sample in samples
        if family is not None and MODE_FAMILY.get(sample["mode_id"]) == family
    ]

    ordered = [
        (
            [sample for sample in same_mode if has_res(sample)],
            "same_mode",
        ),
        (same_mode, "same_mode"),
        (
            [
                sample
                for sample in same_map
                if family is not None
                and MODE_FAMILY.get(sample["mode_id"]) == family
                and has_res(sample)
            ],
            "same_map_family",
        ),
        (
            [
                sample
                for sample in same_map
                if family is not None
                and MODE_FAMILY.get(sample["mode_id"]) == family
            ],
            "same_map_family",
        ),
        ([sample for sample in same_map if has_res(sample)], "same_map"),
        (same_map, "same_map"),
        ([sample for sample in same_family if has_res(sample)], "base_difficulty"),
        (same_family, "base_difficulty"),
        ([sample for sample in samples if has_res(sample)], "global"),
        (samples, "global"),
    ]
    for candidates, method in ordered:
        if not candidates:
            continue
        result = scaled(candidates, method)
        if result is not None:
            return result
    return None
