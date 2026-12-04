# BTD6 farming rankings

Reproducible rankings of BTD6 map/mode combinations by Monkey Money per hour,
player XP per hour and RBE per hour, built from
[AutoBTD6](https://github.com/ANRAR4/AutoBTD6) playthrough data and versioned
round data.

The pipeline is in [`farming/`](farming/); its [README](farming/README.md) has
the reward/XP/RBE rules, progress file format and column reference.

## Run

```bash
bash scripts/fetch-autobtd6-data.sh          # 4 JSON files, pinned commit
python farming/build_rankings.py \
  --progress-file farming/my_progress.json \
  --first-time-only
python -m unittest discover -s farming/tests -v
```

Outputs land in `farming/output/`: the complete 1,134-row CSV, the first-time
view, a long-form `rankings_mm.csv` with first-time and repeat rows side by
side, `summary.md` and `run_metadata.json`. Rates are measured where a matching
run exists and estimated otherwise, always labelled; Mo' Monkey Money is active
by default (`--no-mo-monkey-money` disables it). Optional speedrun.com reference
columns are included, and `--speedrun-factor 1.5` uses WR × 1.5 for core modes
without a measured run. Both wide CSVs default to the
current Monkey Money rate; `--sort xp`, `rbe` or `pops` switches the objective,
and `farming/README.md` explains when to use each.

## GitHub Actions

`.github/workflows/rankings.yml` fetches the same pinned AutoBTD6 data, runs the
tests and pipeline, writes the report to the job summary, and uploads
`farming/output/` as an artifact. Refresh the data by bumping `repo`/`commit` in
`scripts/fetch-autobtd6-data.sh`.

## Data

AutoBTD6's repository has no license, so none of its code or data is copied
here. The script downloads only the four files the pipeline reads, at a pinned
commit; generated outputs are this project's analysis. RBE values come from
[`Btd6ModHelper/btd6-game-data`](https://github.com/Btd6ModHelper/btd6-game-data)
commit `838d6970728214bdddb78e54004d742a2833051e` (v50.0) and are vendored in
`farming/data/rbe_rounds_v50.json`.
