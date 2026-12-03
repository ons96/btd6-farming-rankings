#!/usr/bin/env python3
"""Build BTD6 farming rankings from AutoBTD6 data.

Examples:
    python farming/build_rankings.py
    python farming/build_rankings.py --mo-monkey-money
    python farming/build_rankings.py --progress-file farming/my_progress.json --first-time-only
    python farming/build_rankings.py --benchmark-version 32.0 --resolution 2560x1440
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pipeline import dataset, progress, report  # noqa: E402
from pipeline.config import DATA_DIR, DEFAULT_OUTPUT_DIR, REPO_ROOT  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=REPO_ROOT,
        help="AutoBTD6 checkout (default: parent of farming/)",
    )
    parser.add_argument(
        "--progress-file",
        type=Path,
        default=HERE / "my_progress.json",
        help="personal medal progress JSON (default: farming/my_progress.json)",
    )
    parser.add_argument(
        "--first-time-only",
        action="store_true",
        help="focus the report on rows where a first-time reward may still be available",
    )
    parser.add_argument(
        "--confirmed-first-time-only",
        action="store_true",
        help="exclude unknown progress as well as confirmed earned medals",
    )
    parser.add_argument(
        "--mo-monkey-money",
        action="store_true",
        help="apply the Mo' Monkey Money bonus (+10%%, floored)",
    )
    parser.add_argument(
        "--mm-multiplier",
        type=float,
        default=None,
        help="explicit Monkey Money multiplier (overrides --mo-monkey-money)",
    )
    parser.add_argument(
        "--benchmark-version",
        default=None,
        help="game version for runtimes (default: version.txt); use 'any' to disable filtering",
    )
    parser.add_argument(
        "--resolution",
        default="2560x1440",
        help="benchmark window resolution key (default: 2560x1440)",
    )
    parser.add_argument(
        "--rbe-data",
        type=Path,
        default=DATA_DIR / "rbe_rounds_v50.json",
        help="vendored RBE JSON",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="directory for rankings.csv, rankings_first_time.csv and summary.md",
    )
    parser.add_argument("--top", type=int, default=10, help="rows per Markdown ranking")
    parser.add_argument(
        "--sort",
        choices=["mm", "xp", "rbe", "none"],
        default="mm",
        help=(
            "CSV row order (default: mm = current Monkey Money per hour; "
            "measured rows first, unmeasured after; 'none' keeps repo order)"
        ),
    )
    return parser.parse_args(argv)


def display_path(path: Path) -> str:
    """Prefer a path relative to the working directory for committed metadata."""
    resolved = Path(path).resolve()
    try:
        return str(resolved.relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(resolved)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    repo_root = args.repo_root.resolve()
    if not (repo_root / "version.txt").exists():
        print(f"error: {repo_root} does not look like an AutoBTD6 checkout", file=sys.stderr)
        return 2

    repo_version = dataset.read_repo_version(repo_root)
    benchmark_version = args.benchmark_version
    if benchmark_version is None:
        benchmark_version = repo_version

    if args.mm_multiplier is not None:
        mm_multiplier = args.mm_multiplier
    elif args.mo_monkey_money:
        mm_multiplier = 1.1
    else:
        mm_multiplier = 1.0

    if not args.progress_file.exists():
        print(f"error: progress file not found: {args.progress_file}", file=sys.stderr)
        return 2

    try:
        progress_data = progress.load_progress(args.progress_file)
        rows, metadata = dataset.build_rows(
            repo_root=repo_root,
            progress=progress_data,
            mo_monkey_money_multiplier=mm_multiplier,
            benchmark_version=benchmark_version,
            resolution=args.resolution,
            rbe_data_path=args.rbe_data,
        )
    except (progress.ProgressError, dataset.benchmarks.BenchmarkError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata["sort"] = args.sort

    complete_path = output_dir / "rankings.csv"
    first_time_path = output_dir / "rankings_first_time.csv"
    summary_path = output_dir / "summary.md"

    report.write_csv(report.sort_rows(rows, args.sort), complete_path)
    report.write_csv(
        report.sort_rows(
            report.filter_first_time(rows, confirmed_only=args.confirmed_first_time_only),
            args.sort,
        ),
        first_time_path,
    )
    report.write_summary(
        rows,
        metadata,
        summary_path,
        top=args.top,
        progress_file=str(args.progress_file),
        first_time_only=args.first_time_only,
        confirmed_only=args.confirmed_first_time_only,
    )

    manifest = {
        "generated_by": "farming/build_rankings.py",
        "repo_root": display_path(repo_root),
        "repo_version": repo_version,
        "options": {
            "progress_file": display_path(args.progress_file),
            "first_time_only": args.first_time_only,
            "confirmed_first_time_only": args.confirmed_first_time_only,
            "mm_multiplier": mm_multiplier,
            "benchmark_version": metadata["benchmark_version"],
            "resolution": args.resolution,
            "top": args.top,
            "sort": args.sort,
        },
        "counts": {
            "maps": metadata["map_count"],
            "modes": metadata["mode_count"],
            "combinations": metadata["combination_count"],
            "playthrough_entries": metadata["playthrough_entries"],
            "with_runtime": metadata["with_runtime"],
            "with_rbe": metadata["with_rbe"],
            "first_time_eligible": metadata["first_time_eligible"],
            "first_time_confirmed": metadata["first_time_confirmed"],
        },
        "sources": {
            "rewards": metadata["reward_source"],
            "xp": "BTD6 round XP formula (Bloons Wiki / Ninja Kiwi explanation)",
            "rbe": metadata["rbe"],
            "benchmarks": "AutoBTD6 playthrough_stats.json",
        },
        "outputs": {
            "complete_csv": display_path(complete_path),
            "first_time_csv": display_path(first_time_path),
            "summary": display_path(summary_path),
        },
    }
    (output_dir / "run_metadata.json").write_text(json.dumps(manifest, indent=2) + "\n")

    print(f"wrote {complete_path} ({len(rows)} rows)")
    print(
        f"wrote {first_time_path} "
        f"({len(report.filter_first_time(rows, confirmed_only=args.confirmed_first_time_only))} rows)"
    )
    print(f"wrote {summary_path}")
    print(f"wrote {output_dir / 'run_metadata.json'}")
    version_label = metadata["benchmark_version"]
    if str(version_label).lower() in {"any", "", "none"}:
        version_label = "any-version"
    else:
        version_label = f"v{version_label}"
    print(
        "coverage: "
        f"{metadata['with_runtime']}/{metadata['combination_count']} combinations have a "
        f"{version_label} runtime at {args.resolution}; "
        f"{metadata['with_rbe']} have RBE"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
