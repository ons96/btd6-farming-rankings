# BTD6 farming rankings

A reproducible pipeline that ranks BTD6 map/mode combinations by:

1. **Monkey Money per hour** (first-time and repeat separately)
2. **Player XP per hour**
3. **RBE per hour** (bloons popped / total bloon health)

It is additive only: nothing in AutoBTD6's automation code is changed. Source data
is read from the repository and generated outputs go to `farming/output/`.

> Standalone checkout: run `bash scripts/fetch-autobtd6-data.sh` once; the
> pipeline auto-detects `AutoBTD6-data/`. Anywhere else, pass
> `--repo-root /path/to/AutoBTD6`.

## Quick start

From the AutoBTD6 repository root:

```bash
# Complete dataset + report, Mo' Monkey Money active, current game version
python farming/build_rankings.py

# My medal progress, first-time view
python farming/build_rankings.py \
  --progress-file farming/my_progress.json \
  --first-time-only

# Raw rewards without the Mo' bonus
python farming/build_rankings.py --no-mo-monkey-money

# Only combinations whose medals are confirmed not earned
python farming/build_rankings.py \
  --progress-file farming/my_progress.json \
  --confirmed-first-time-only

# Use a different benchmark version and resolution
python farming/build_rankings.py --benchmark-version 32.0 --resolution 2560x1440

# Goal switch: sort by player XP, RBE or pops instead of Monkey Money
python farming/build_rankings.py --sort xp
python farming/build_rankings.py --sort rbe
python farming/build_rankings.py --sort pops

# Use speedrun WR x personal factor for core modes without a measured time
python farming/build_rankings.py --speedrun-factor 1.5

# Tests
python -m unittest discover -s farming/tests -v
```

Outputs:

| File | Contents |
|---|---|
| `farming/output/rankings.csv` | Complete unified table, one row per map/mode (81 x 14 = 1,134 rows) |
| `farming/output/rankings_first_time.csv` | Rows where a first-time reward may still be available |
| `farming/output/rankings_mm.csv` | Long form: one row per map/mode and reward type (2,268 rows) |
| `farming/output/summary.md` | Markdown report with five rankings and trade-offs |
| `farming/output/run_metadata.json` | Inputs, options, source versions and counts for the run |

`--first-time-only` changes the report's focus and is reflected in the header.
The complete CSV is always written so the dataset stays complete. Earned medals
are excluded from `rankings_first_time.csv`.

Both CSVs default to `--sort mm`, i.e. `current_mm_per_hour` descending. Use
`--sort xp`, `--sort rbe`, `--sort pops` or `--sort none` to change the order
(see [Choosing a goal](#choosing-a-goal)).

### First-time vs repeat in one file

`rankings_mm.csv` is long form: every map/mode appears twice, once with
`reward_type=first_time` and once with `reward_type=repeat`. It has:

- `mm` and `mm_effective` (0 for an earned first-time medal),
- `mm_per_hour` and `mm_per_hour_effective`,
- `reward_available` (`true`/`false`/`unknown` for first-time, `true` for repeat),
- `first_time_eligible`, the runtime used, and whether it was estimated.

Rows are sorted by `mm_per_hour_effective`, so it reads as one "what pays now"
list across both reward types. Theoretical first-time values are kept even when
the medal is earned.

## Choosing a goal

There is no single best metric; it depends on your account.

1. **First-time Monkey Money** - an unearned medal pays 5x the repeat reward.
   `current_mm_per_hour` already uses first-time while the medal is available
   and repeat once it is earned, so the default order answers "what should I
   play now?".
2. **Player XP** - after MM stops mattering (heroes and Monkey Knowledge
   bought), or when you want rank/MK points, use `--sort xp`.
3. **Pops / RBE** - new towers unlock through pops. `--sort pops` ranks the
   calculated pop count per hour; `--sort rbe` ranks total bloon health, which
   is close but not identical. Both come from the round composition, not from a
   measured pop counter.
4. **Tower XP** - not a map/mode property. It depends on which towers deal the
   damage, so play the tower you are upgrading on a fast, high-RBE map. The CSV
   cannot rank this.

A weighted combined score is deliberately not the default: the weights change
as your account progresses, and Monkey Money per hour and XP per hour mostly
rank the same maps. Use a goal instead of a magic number. First-time completion
usually beats repeating a faster map, because 5x is a large gap; the effective
columns encode that.

Every row has a runtime: measured when an exact run exists, otherwise the
labelled estimate described below. Sorting is by the goal's per-hour rate; when
two rows tie, a measured runtime comes before an estimate.

## Data sources

### Repository data (AutoBTD6)

- `version.txt` - current repository game version (currently **50.0**).
- `maps.json` - 81 maps and their difficulty (`beginner`, `intermediate`,
  `advanced`, `expert`).
- `gamemodes.json` - 14 modes, including `group` (displayed difficulty) and
  `cash_group` (Monkey Money reward group).
- `playthrough_stats.json` - 147 recorded playthrough entries with version,
  resolution, attempts, wins and win times.
- `userconfig.json` is **not** read. Its medal values may be template/default
  data.

### Monkey Money rewards

Source: [Bloons Wiki Monkey Money (BTD6)](https://bloons.fandom.com/wiki/Monkey_Money_(BTD6)),
`Template:Rewards_BTD6` (v49.0 table; unchanged for the repo's v50.0 data).

The reward is selected by **map difficulty x mode `cash_group`**, not by the
mode's displayed difficulty alone:

| Reward group | First-time base | Repeat base |
|---|---:|---:|
| easy | 75 | 15 |
| medium | 125 | 25 |
| hard | 200 | 40 |
| impoppable | 300 | 60 |

First-time = 5 x repeat for every group. Map difficulty multiplies the base:

| Map difficulty | Multiplier |
|---|---:|
| beginner | 1 |
| intermediate | 2 |
| advanced | 3 |
| expert | 4 |

The mode groups matter. `Impoppable` and `CHIMPS` use the **impoppable** reward
group even though both are displayed as Hard; `Alternate Bloons Rounds` uses the
**hard** group; `Deflation` is an Easy-difficulty mode and uses the **easy**
group.

`--mo-monkey-money` applies the Mo' Monkey Money bonus as 1.1x and floors the
result, matching the game (beginner Easy first-time: 75 -> 82). **It is on by
default**; use `--no-mo-monkey-money` for raw rewards, or `--mm-multiplier N`
for another multiplier. The multiplier is recorded in every row.

### Player XP

Source: [Experience Points](https://bloons.fandom.com/wiki/Experience_Points)
and the BTD6 developer's round-XP explanation.

Per-round base XP before the map bonus:

| Rounds | XP per round |
|---|---|
| 1-20 | 40, 60, 80, ... 420 (+20) |
| 21-50 | 460, 500, ... 1620 (+40) |
| 51+ | 1710, 1800, ... (+90) |

Map multipliers: beginner 1.0, intermediate 1.1, advanced 1.2, expert 1.3.

XP is calculated per completion as the sum over the mode's round range. Example:
CHIMPS on Beginner is rounds 6-100 = **231,150 XP**. Freeplay reductions (30%
through round 100, 10% after round 100) are implemented and tested, but no ranked
mode extends past its victory round, so they do not apply to these completions.
Tower XP is out of scope.

### RBE and round data

RBE is the total health of all bloons in a run, including children. It is
**calculated**, not measured.

- Source: [Btd6ModHelper/btd6-game-data](https://github.com/Btd6ModHelper/btd6-game-data),
  commit `838d6970728214bdddb78e54004d742a2833051e` (**game version 50.0**),
  matching AutoBTD6's `version.txt`.
- Round sets: `DefaultRoundSet` (standard) and `AlternateRoundSet` (ABR).
- Vendored output: `farming/data/rbe_rounds_v50.json` (about 29 KB).
- Generator: `farming/tools/build_rbe_data.py`.

The derived table is validated against known community values:

| Round | RBE |
|---|---:|
| Standard 1 | 20 |
| Standard 40 | 616 |
| Standard 80 | 16,656 |
| Standard 99 | 47,424 |
| Standard 100 | 67,200 |
| ABR 99 | 97,360 |
| ABR 100 | 133,280 |

Rules implemented:

- Normal rounds: bloon health + all children recursively.
- Rounds 81-100: MOAB-class health ramps by +2% per round after 80
  (round 100 = 1.4x); all non-MOAB bloons have one child; Ceramics become Super
  Ceramics (60 HP, RBE 68; fortified 120 HP, RBE 128). This is why round 100 is
  67,200 rather than the un-ramped 55,760.
- Easy-difficulty round 40: the MOAB has 2/3 health, so **-67 RBE**.
- Double HP MOABs: all MOAB-class health layers are doubled.
- ABR: `AlternateRoundSet`, rounds 3-80.
- Pops: same recursion as RBE, counting the bloon plus every child; rounds 81+
  use one child for non-MOAB bloons. Validated at round 1 = 20 pops and round
  100 = 1,306 pops. Easy round 40 and Double HP MOABs do not change pop counts.
- Apopalypse: **no RBE and no pops**. Its waves are randomized/seeded, so a single round set
  would be misleading. The CSV uses null and an explicit quality flag.

`rbe_source`, `rbe_game_version` and `rbe_round_set` are stored in every row.
If the repository version changes but the RBE data does not, rows get
`rbe_repo_version_mismatch`; regenerate it with the new game data.

## Round ranges

| Mode | Rounds |
|---|---|
| Easy, Primary Only | 1-40 |
| Deflation | 31-60 |
| Medium, Military Only, Reverse, Apopalypse | 1-60 |
| Hard, Magic Monkeys Only, Double HP MOABs, Half Cash, ABR | 3-80 |
| Impoppable, CHIMPS | 6-100 |

## Runtime benchmarks and estimates

A measured benchmark is selected per map + mode + **exact game version** +
**window resolution**:

- Default version is the repository's `version.txt` (50.0).
- `--benchmark-version 32.0` selects another version; `--benchmark-version any`
  disables filtering.
- Default resolution is `2560x1440`; `--resolution 1920x1080` is supported.
- If several playthroughs match, the one with the **fastest mean win time** is
  used. Win times are never pooled across files or versions.

When no measured time matches, the runtime is **estimated** from related runs,
in this order:

1. the same map and mode on another game version (same resolution first);
2. the same mode on other maps, scaled by rounds per minute;
3. the same map and base difficulty in another mode;
4. the same map in any mode;
5. the same base difficulty on other maps;
6. all recorded runs.

Estimates use the median seconds-per-round of the source runs times the target
mode's round count. They cannot model what a restriction does (ABR, Double HP
MOABs, Half Cash, Magic Monkeys Only), map-specific routes, or player skill, so
they are rough. A measured value is never overwritten.

Columns:

- `benchmark_runtime_seconds` and `runtime_*` - measured run only (blank if none).
- `runtime_used_seconds` - the value the rates use (measured or estimated).
- `runtime_is_estimated`, `runtime_estimate_method`, `runtime_estimate_samples`,
  `runtime_estimate_versions`, `runtime_estimate_detail` - how it was estimated.

`playthrough_stats.json` has 15 v50.0 entries, all CHIMPS, 14 with a usable
2560x1440 time. The other 1,120 combinations therefore use estimates. Older
versions are accepted only for estimates, never as "measured" for v50.0.

`normalize_playthrough_stats.py` collapsed win times to one average and set
attempts/wins to 1. The pipeline preserves what is in the file, so
`runtime_samples` is usually 1 even if the original recording had several runs.

### Speedrun reference (optional)

`farming/data/speedrun_reference.json` holds per-map **world-record** times for
Easy, Medium, Hard, Impoppable and CHIMPS (single player), fetched from
[speedrun.com/btd6](https://www.speedrun.com/btd6) by
`farming/tools/fetch_speedrun_reference.py`.

They are reference columns by default:
`speedrun_wr_seconds`, `speedrun_wr_runs`, `speedrun_wr_date`, `speedrun_wr_url`
for the five core modes. `speedrun_reference_seconds` covers **all 14 modes**:
core modes use their own WR; side modes borrow the same map's base-mode WR
(ABR/Half Cash/Double HP use Hard, Deflation/Primary use Easy, and so on).
`speedrun_reference_method` says which. `speedrun_current_mm_per_hour` is the
current Monkey Money rate at that reference time (factor 1.0 by default).
WR times are floors, not typical runs, so they never replace a measured time.

To use them as the main runtime for the five core modes (only when no measured
time matches), pass a personal factor:

```bash
python farming/build_rankings.py --speedrun-factor 1.5
```

`runtime = WR x factor`. Start with your own ratio: time one map you know and
divide by its WR. Side modes still keep the normal runtime estimate in the main
rate, but their `speedrun_*` columns use the borrowed base WR.

Refresh the snapshot (about 4 minutes, 405 API calls):

```bash
python farming/tools/fetch_speedrun_reference.py \
  --maps AutoBTD6-data/maps.json \
  --out farming/data/speedrun_reference.json
```

## Personal medal progress

Edit `farming/my_progress.json`:

```json
{
  "schema_version": 1,
  "maps": {
    "logs": {
      "easy": true,
      "hard": false,
      "chimps": "unknown"
    }
  }
}
```

- `true` / `"earned"` = medal already earned, so no first-time reward.
- `false` / `"not_earned"` = confirmed not earned, first-time reward available.
- `"unknown"` / `null` / missing entry = unknown.
- Map and mode ids come from `maps.json` and `gamemodes.json`.

Eligibility values in the CSV are `true`, `false` and `unknown`.
`rankings_first_time.csv` excludes `false` and keeps `unknown` by default, because
unknown progress may still be eligible. Use `--confirmed-first-time-only` to
require a confirmed `true` entry.

## Output columns

The complete CSV includes the required fields plus traceability columns. Important
ones:

| Column | Meaning |
|---|---|
| `map_id`, `map_name`, `map_difficulty` | Map identity |
| `mode_id`, `mode_name`, `reward_difficulty_group` | Mode identity and MM group |
| `round_start`, `round_end`, `round_count` | Mode's round range |
| `first_time_mm`, `repeat_mm` | Rewards after the configured multiplier |
| `first_time_mm_effective` | First-time reward, 0 if the medal is already earned |
| `first_time_eligible`, `first_time_eligibility_source` | true/false/unknown and why |
| `benchmark_runtime_seconds`, `runtime_*` | Measured runtime and its source metadata (blank if none) |
| `runtime_used_seconds`, `runtime_is_estimated` | Runtime the rates use, and whether it is an estimate |
| `runtime_estimate_*` | Estimation method, sample count, versions and detail |
| `speedrun_wr_seconds`, `speedrun_wr_runs`, `speedrun_wr_date`, `speedrun_wr_url` | Speedrun.com reference per core mode |
| `speedrun_reference_seconds`, `speedrun_reference_method` | Reference for every mode (core WR or borrowed base WR) |
| `speedrun_factor`, `speedrun_current_mm_per_hour` | Factor used and MM/h at that reference |
| `first_time_mm_per_hour`, `repeat_mm_per_hour` | Calculated whenever a measured or estimated runtime exists |
| `first_time_mm_per_hour_effective` | Personalized first-time rate |
| `current_mm_per_hour` | Best rate now: first-time if the medal is available, else repeat |
| `player_xp_per_completion`, `player_xp_per_hour` | Player XP values (tower XP is not included) |
| `total_rbe`, `rbe_per_hour` | RBE values |
| `total_pops`, `pops_per_hour` | Pops counted from round data |
| `xp_source`, `rbe_source`, `rbe_game_version`, `rbe_round_set` | Calculation provenance |
| `data_quality_flags`, `data_quality_notes` | Missing/uncertain/calculated explanations |

Quality flags include `runtime_unavailable`, `runtime_estimated`,
`runtime_version_mismatch`, `first_time_unknown`, `first_time_earned`,
`rbe_unavailable`, `pops_unavailable`, `rbe_calculated_from_round_data`,
`pops_calculated`, `rbe_mode_adjustment`, `rbe_easy_round_40_adjusted`,
`rbe_repo_version_mismatch` and `rbe_runtime_version_mismatch`.

## Tests

`farming/tests/test_pipeline.py` covers:

- first-time/repeat reward tables, reward groups and Mo' bonus flooring
- round XP breakpoints, map bonuses, freeplay reductions
- RBE round values, Easy round 40, Double HP MOABs, Apopalypse null
- pop counts, and pops unchanged by Double HP MOABs
- progress true/false/unknown and filtering
- exact runtime selection, no cross-version averaging, and estimation fallbacks
- speedrun reference loading and the optional WR x factor path
- 1,134-row dataset shape, required columns, estimated rates, null RBE/pops
- the 2,268-row long file and its first-time/repeat rows
- ranking order and tie-breaking
- CSV sorting by current MM/h, XP, RBE and pops, with measured ties first

Run:

```bash
python -m unittest discover -s farming/tests -v
```

## Refreshing when AutoBTD6 changes

1. Update the clone as usual (`git pull`) and check `version.txt`.
2. Run the pipeline. If the version changed, rows will show
   `rbe_repo_version_mismatch` until step 3.
3. For a new game version, get that version's `btd6-game-data` commit and
   regenerate:

```bash
git clone --filter=blob:none --no-checkout \
  https://github.com/Btd6ModHelper/btd6-game-data /tmp/btd6-game-data
cd /tmp/btd6-game-data
git sparse-checkout init --cone
git sparse-checkout set Rounds Bloons
git checkout <commit-for-version>

python farming/tools/build_rbe_data.py \
  --game-data /tmp/btd6-game-data \
  --game-version <version> \
  --source-commit <commit> \
  --source-commit-date <date> \
  --out farming/data/rbe_rounds_v<version>.json
```

Then pass `--rbe-data farming/data/rbe_rounds_v<version>.json` or update the
default in `build_rankings.py`.

4. New modes/maps come from `maps.json` and `gamemodes.json`. Add a round range
   to `pipeline/config.py` if a genuinely new mode appears; unknown modes are
   skipped rather than guessed.

## Limitations

- **Sparse measurements:** only 14 of 1,134 combinations have a v50.0 runtime at
  2560x1440. The rest use estimates from related runs, so a high estimate may be
  optimistic (restrictions and map routes are not modeled). Check
  `runtime_is_estimated` and `runtime_estimate_method`.
- **Speedrun reference:** WR times cover only five core modes and are floors, not
  typical runs; some leaderboards have 1-3 entries and old dates. Use a personal
  factor and prefer your own recorded times.
- **Calculated vs measured:** runtimes are measured or estimated; MM, XP, RBE
  and pops are calculated. The CSV marks the basis of each.
- **RBE and pops are composition-based:** they assume all bloons are popped and
  use round data. They do not model leaks, towers, abilities or actual damage.
- **Apopalypse RBE and pops** are unavailable by design.
- **No tower XP:** tower XP depends on which towers deal damage, so it cannot be
  derived from map/mode data. Pops are only a proxy for unlock progress.
- **No achievements**, collection events, co-op or Monkey Knowledge effects on
  RBE (`Big Bloon Sabotage`).
- **Reward table** is the community-maintained wiki table; it is not scraped
  from the game each run. Mo' Monkey Money is assumed active (1.1x) by default.
- **Runtime variance:** a single recorded playthrough may not represent your
  hardware, game speed or route. The source filename and sample count are kept so
  you can judge the benchmark.
