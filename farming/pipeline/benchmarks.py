"""Runtime benchmarks from AutoBTD6's playthrough_stats.json.

A benchmark is selected strictly by map, mode, game version and window
resolution. Samples from different game versions are never averaged together.
If no matching sample exists, the caller gets no runtime and must leave per-hour
values blank.

The repository's normalize_playthrough_stats.py collapsed win_times to a single
average and set attempts/wins to 1, so the sample count preserved here is what
the file actually contains, not the original number of recorded runs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import mean

RESOLUTION_RE = re.compile(r"^\d+x\d+$")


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
