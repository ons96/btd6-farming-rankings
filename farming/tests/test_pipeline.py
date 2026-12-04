"""Automated tests for the BTD6 farming rankings pipeline.

Run from the repository root:
    python -m unittest discover -s farming/tests -v
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

FARMING_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FARMING_DIR))

from pipeline import benchmarks, dataset, progress, report, rewards, rbe, speedrun, xp  # noqa: E402
from pipeline.config import REPO_ROOT, ROUND_RANGES  # noqa: E402


MODES = {
    "easy": {"group": "easy", "cash_group": "easy", "name": "Easy"},
    "primary_only": {"group": "easy", "cash_group": "easy", "name": "Primary only"},
    "deflation": {"group": "easy", "cash_group": "easy", "name": "Deflation"},
    "medium": {"group": "medium", "cash_group": "medium", "name": "Medium"},
    "hard": {"group": "hard", "cash_group": "hard", "name": "Hard"},
    "alternate_bloons_rounds": {
        "group": "hard",
        "cash_group": "hard",
        "name": "Alternate bloons rounds",
    },
    "impoppable": {"group": "hard", "cash_group": "impoppable", "name": "Impoppable"},
    "chimps": {"group": "hard", "cash_group": "impoppable", "name": "C.H.I.M.P.S"},
}


class RewardTests(unittest.TestCase):
    def test_first_time_and_repeat_table(self):
        self.assertEqual(rewards.first_time_mm("beginner", MODES["easy"]), 75)
        self.assertEqual(rewards.repeat_mm("beginner", MODES["easy"]), 15)
        self.assertEqual(rewards.first_time_mm("intermediate", MODES["hard"]), 400)
        self.assertEqual(rewards.repeat_mm("intermediate", MODES["hard"]), 80)
        self.assertEqual(rewards.first_time_mm("expert", MODES["chimps"]), 1200)
        self.assertEqual(rewards.repeat_mm("expert", MODES["chimps"]), 240)

    def test_repeat_is_twenty_percent_of_first_time(self):
        for difficulty in ("beginner", "intermediate", "advanced", "expert"):
            for mode in MODES.values():
                self.assertEqual(
                    rewards.repeat_mm(difficulty, mode) * 5,
                    rewards.first_time_mm(difficulty, mode),
                )

    def test_mode_reward_groups_are_not_display_difficulty(self):
        self.assertEqual(rewards.reward_group(MODES["alternate_bloons_rounds"]), "hard")
        self.assertEqual(rewards.reward_group(MODES["impoppable"]), "impoppable")
        self.assertEqual(rewards.reward_group(MODES["chimps"]), "impoppable")
        self.assertEqual(rewards.reward_group(MODES["deflation"]), "easy")

    def test_mo_monkey_money_bonus_is_floored(self):
        self.assertEqual(
            rewards.first_time_mm("beginner", MODES["easy"], 1.1), 82
        )
        self.assertEqual(rewards.repeat_mm("beginner", MODES["easy"], 1.1), 16)
        self.assertEqual(
            rewards.first_time_mm("expert", MODES["chimps"], 1.1), 1320
        )

    def test_unknown_mode_or_difficulty_fails_loudly(self):
        with self.assertRaises(rewards.RewardTableError):
            rewards.first_time_mm("nightmare", MODES["easy"])
        with self.assertRaises(rewards.RewardTableError):
            rewards.reward_group({"cash_group": "nightmare"})


class XPTests(unittest.TestCase):
    def test_round_xp_breakpoints(self):
        self.assertEqual(xp.base_round_xp(1), 40)
        self.assertEqual(xp.base_round_xp(20), 420)
        self.assertEqual(xp.base_round_xp(21), 460)
        self.assertEqual(xp.base_round_xp(50), 1620)
        self.assertEqual(xp.base_round_xp(51), 1710)

    def test_chimps_total_matches_known_value(self):
        # Bloons Wiki: 231,150 XP from round 6 to 100 on Beginner/Impoppable.
        self.assertAlmostEqual(xp.completion_xp("chimps", "beginner"), 231150)
        self.assertAlmostEqual(xp.completion_xp("chimps", "expert"), 300495)

    def test_map_bonus(self):
        beginner = xp.completion_xp("easy", "beginner")
        intermediate = xp.completion_xp("easy", "intermediate")
        advanced = xp.completion_xp("easy", "advanced")
        expert = xp.completion_xp("easy", "expert")
        self.assertAlmostEqual(intermediate, beginner * 1.1)
        self.assertAlmostEqual(advanced, beginner * 1.2)
        self.assertAlmostEqual(expert, beginner * 1.3)

    def test_freeplay_reduction(self):
        full = xp.round_xp(41, "beginner")
        reduced_30 = xp.round_xp(41, "beginner", freeplay_start=40)
        self.assertAlmostEqual(reduced_30, full * 0.30)
        self.assertAlmostEqual(
            xp.round_xp(102, "beginner", freeplay_start=40),
            xp.round_xp(102, "beginner") * 0.10,
        )
        # A normal completion does not apply freeplay: the last round still pays full.
        self.assertAlmostEqual(
            xp.round_xp(100, "beginner", freeplay_start=100),
            xp.round_xp(100, "beginner"),
        )

    def test_mode_ranges(self):
        self.assertEqual(ROUND_RANGES["easy"], (1, 40))
        self.assertEqual(ROUND_RANGES["deflation"], (31, 60))
        self.assertEqual(ROUND_RANGES["hard"], (3, 80))
        self.assertEqual(ROUND_RANGES["alternate_bloons_rounds"], (3, 80))
        self.assertEqual(ROUND_RANGES["chimps"], (6, 100))


class RBETests(unittest.TestCase):
    def test_known_round_values(self):
        self.assertEqual(rbe.total_rbe("easy", 1, 1)["rbe"], 20)
        self.assertEqual(rbe.total_rbe("medium", 40, 40)["rbe"], 616)
        self.assertEqual(rbe.total_rbe("hard", 80, 80)["rbe"], 16656)
        self.assertEqual(rbe.total_rbe("chimps", 100, 100)["rbe"], 67200)
        self.assertEqual(rbe.total_rbe("chimps", 6, 100)["rbe"], 2042693)
        self.assertEqual(
            rbe.total_rbe("alternate_bloons_rounds", 99, 99)["rbe"], 97360
        )
        self.assertEqual(rbe.total_rbe("easy", 1, 1)["pops"], 20)
        self.assertEqual(rbe.total_rbe("chimps", 6, 100)["pops"], 328999)

    def test_easy_round_40_moab_adjustment(self):
        normal_40 = rbe.total_rbe("medium", 1, 40)["rbe"]
        easy = rbe.total_rbe("easy", 1, 40, easy_difficulty=True)["rbe"]
        self.assertEqual(easy, normal_40 - 67)
        self.assertLess(easy, normal_40)

    def test_double_hp_moabs(self):
        normal = rbe.total_rbe("hard", 3, 80)
        doubled = rbe.total_rbe("double_hp_moabs", 3, 80)
        self.assertGreater(doubled["rbe"], normal["rbe"])
        self.assertEqual(doubled["pops"], normal["pops"])

    def test_apopalypse_has_no_rbe(self):
        result = rbe.total_rbe("apopalypse", 1, 60)
        self.assertIsNone(result["rbe"])
        self.assertIsNone(result["pops"])
        self.assertIn("randomized", result["notes"])

    def test_source_is_versioned(self):
        source = rbe.rbe_source()
        self.assertEqual(source["rbe_game_version"], "50.0")
        self.assertIn("btd6-game-data", source["rbe_source"])
        self.assertEqual(source["rbe_round_set_standard"], "Rounds/DefaultRoundSet")
        self.assertEqual(source["rbe_round_set_alternate"], "Rounds/AlternateRoundSet")


class ProgressTests(unittest.TestCase):
    def _progress(self, payload: dict) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            path.write_text(json.dumps(payload))
            return progress.load_progress(path)

    def test_statuses(self):
        data = self._progress(
            {"maps": {"logs": {"easy": True, "hard": False, "chimps": "unknown"}}}
        )
        self.assertEqual(progress.first_time_eligibility(data, "logs", "easy")[0], "false")
        self.assertEqual(progress.first_time_eligibility(data, "logs", "hard")[0], "true")
        self.assertEqual(
            progress.first_time_eligibility(data, "logs", "chimps")[0], "unknown"
        )
        self.assertEqual(
            progress.first_time_eligibility(data, "logs", "medium")[0], "unknown"
        )
        self.assertEqual(
            progress.first_time_eligibility(data, "not_a_map", "easy")[0], "unknown"
        )

    def test_filtering(self):
        rows = [
            {"map_id": "a", "mode_id": "easy", "first_time_eligible": "true"},
            {"map_id": "b", "mode_id": "easy", "first_time_eligible": "false"},
            {"map_id": "c", "mode_id": "easy", "first_time_eligible": "unknown"},
        ]
        self.assertEqual(len(report.filter_first_time(rows)), 2)
        self.assertEqual(len(report.filter_first_time(rows, confirmed_only=True)), 1)

    def test_invalid_value_fails(self):
        with self.assertRaises(progress.ProgressError):
            self._progress({"maps": {"logs": {"easy": "maybe"}}})


class BenchmarkTests(unittest.TestCase):
    def _stats(self) -> dict:
        return {
            "playthroughs/logs#chimps#2560x1440#noLL.btd6": {
                "version": 50.0,
                "2560x1440": {
                    "chimps": {"attempts": 1, "wins": 1, "win_times": [1000.0]},
                    "validation_result": True,
                },
            },
            "playthroughs/logs#chimps#2560x1440#noMK.btd6": {
                "version": 50.0,
                "2560x1440": {
                    "chimps": {"attempts": 1, "wins": 1, "win_times": [900.0]},
                    "validation_result": True,
                },
            },
            "playthroughs/logs#chimps#2560x1440#old.btd6": {
                "version": 32.0,
                "2560x1440": {
                    "chimps": {"attempts": 1, "wins": 1, "win_times": [500.0]},
                    "validation_result": True,
                },
            },
            "playthroughs/logs#chimps#1920x1080#other.btd6": {
                "version": 50.0,
                "1920x1080": {
                    "chimps": {"attempts": 1, "wins": 1, "win_times": [700.0]},
                    "validation_result": True,
                },
            },
        }

    def test_exact_version_selection_does_not_average(self):
        selected = benchmarks.select_benchmark(
            self._stats(), "logs", "chimps", "50.0", "2560x1440"
        )
        self.assertEqual(selected["runtime_seconds"], 900.0)
        self.assertEqual(selected["runtime_game_version"], "50.0")
        self.assertEqual(selected["runtime_candidates"], 2)

    def test_other_version_is_selectable(self):
        selected = benchmarks.select_benchmark(
            self._stats(), "logs", "chimps", "32.0", "2560x1440"
        )
        self.assertEqual(selected["runtime_seconds"], 500.0)
        self.assertEqual(selected["runtime_game_version"], "32.0")

    def test_missing_version_or_resolution_is_none(self):
        self.assertIsNone(
            benchmarks.select_benchmark(
                self._stats(), "logs", "chimps", "99.0", "2560x1440"
            )
        )
        self.assertIsNone(
            benchmarks.select_benchmark(
                self._stats(), "logs", "chimps", "50.0", "3840x2160"
            )
        )

    def test_unknown_version_does_not_match_a_specific_version(self):
        stats = {
            "playthroughs/logs#chimps#2560x1440.btd6": {
                "2560x1440": {
                    "chimps": {"win_times": [123.0]},
                    "validation_result": True,
                }
            }
        }
        self.assertIsNone(
            benchmarks.select_benchmark(stats, "logs", "chimps", "50.0", "2560x1440")
        )
        self.assertIsNotNone(
            benchmarks.select_benchmark(stats, "logs", "chimps", None, "2560x1440")
        )


class EstimateTests(unittest.TestCase):
    def _samples(self) -> list[dict]:
        return [
            {
                "map_id": "logs",
                "mode_id": "easy",
                "resolution": "2560x1440",
                "mean_win_time": 400.0,
                "version": 32.0,
            },
            {
                "map_id": "logs",
                "mode_id": "easy",
                "resolution": "2560x1440",
                "mean_win_time": 440.0,
                "version": 50.0,
            },
        ]

    def test_same_map_and_mode_uses_median_time(self):
        result = benchmarks.estimate_runtime(
            self._samples(), "logs", "easy", "2560x1440"
        )
        self.assertEqual(result["method"], "same_map_mode_other_version")
        self.assertEqual(result["runtime_seconds"], 420.0)
        self.assertEqual(result["samples"], 2)

    def test_same_mode_scales_to_target_rounds(self):
        result = benchmarks.estimate_runtime(
            self._samples(), "other_map", "easy", "2560x1440"
        )
        self.assertEqual(result["method"], "same_mode")
        # median 10.5s/round x 40 rounds
        self.assertAlmostEqual(result["runtime_seconds"], 420.0)

    def test_same_map_other_mode_scales(self):
        result = benchmarks.estimate_runtime(
            self._samples(), "logs", "chimps", "2560x1440"
        )
        self.assertEqual(result["method"], "same_map")
        # median 10.5s/round x 95 rounds
        self.assertAlmostEqual(result["runtime_seconds"], 997.5)

    def test_unknown_mode_has_no_estimate(self):
        self.assertIsNone(
            benchmarks.estimate_runtime(
                self._samples(), "logs", "not_a_mode", "2560x1440"
            )
        )


class RewardRowsTests(unittest.TestCase):
    def _row(self, earned: bool) -> dict:
        return {
            "map_id": "logs",
            "map_name": "Logs",
            "map_difficulty": "beginner",
            "mode_id": "easy",
            "mode_name": "Easy",
            "reward_difficulty_group": "easy",
            "first_time_mm": 82,
            "repeat_mm": 16,
            "first_time_mm_effective": 0 if earned else 82,
            "first_time_mm_per_hour": 100.0,
            "first_time_mm_per_hour_effective": 0.0 if earned else 100.0,
            "repeat_mm_per_hour": 20.0,
            "first_time_eligible": "false" if earned else "unknown",
            "runtime_used_seconds": 2952.0,
            "runtime_is_estimated": False,
            "runtime_estimate_method": None,
            "benchmark_runtime_seconds": 2952.0,
            "mo_monkey_money_multiplier": 1.1,
        }

    def test_first_time_and_repeat_are_separate_rows(self):
        rows = report.reward_rows([self._row(earned=False)])
        self.assertEqual(len(rows), 2)
        first, repeat = rows
        self.assertEqual(first["reward_type"], "first_time")
        self.assertEqual(first["mm_effective"], 82)
        self.assertEqual(first["reward_available"], "unknown")
        self.assertEqual(repeat["reward_type"], "repeat")
        self.assertEqual(repeat["mm_effective"], 16)
        self.assertEqual(repeat["reward_available"], "true")
        self.assertIn("speedrun_mm_per_hour", first)

    def test_earned_first_time_keeps_theoretical_value_but_zero_effective(self):
        rows = report.reward_rows([self._row(earned=True)])
        first = next(row for row in rows if row["reward_type"] == "first_time")
        self.assertEqual(first["mm"], 82)
        self.assertEqual(first["mm_effective"], 0)
        self.assertEqual(first["mm_per_hour"], 100.0)
        self.assertEqual(first["mm_per_hour_effective"], 0.0)
        self.assertEqual(first["reward_available"], "false")


class SpeedrunTests(unittest.TestCase):
    def test_reference_exists_for_core_modes(self):
        ref = speedrun.reference("cargo", "chimps")
        self.assertIsNotNone(ref)
        self.assertGreater(ref["seconds"], 0)
        self.assertIn("speedrun.com", ref["url"])

    def test_reference_missing_for_side_mode(self):
        self.assertIsNone(speedrun.reference("cargo", "half_cash"))

    def test_factor_uses_speedrun_for_unmeasured_rows(self):
        rows, metadata = dataset.build_rows(
            REPO_ROOT,
            {},
            benchmark_version="50.0",
            speedrun_factor=1.5,
        )
        row = next(
            r for r in rows if r["map_id"] == "monkey_meadow" and r["mode_id"] == "easy"
        )
        self.assertTrue(row["runtime_is_estimated"])
        self.assertEqual(row["runtime_estimate_method"], "speedrun_reference")
        self.assertEqual(row["speedrun_factor"], 1.5)
        self.assertAlmostEqual(
            row["runtime_used_seconds"],
            round(row["speedrun_wr_seconds"] * 1.5, 3),
            places=3,
        )
        self.assertEqual(metadata["with_speedrun_reference"], 403)

    def test_measured_rows_ignore_speedrun_factor(self):
        rows, _ = dataset.build_rows(
            REPO_ROOT,
            {},
            benchmark_version="50.0",
            speedrun_factor=9.0,
        )
        row = next(
            r for r in rows if r["map_id"] == "cargo" and r["mode_id"] == "chimps"
        )
        self.assertFalse(row["runtime_is_estimated"])
        self.assertEqual(
            row["runtime_used_seconds"], row["benchmark_runtime_seconds"]
        )
        self.assertEqual(row["speedrun_factor"], 9.0)
        self.assertIsNotNone(row["speedrun_wr_seconds"])

    def test_side_mode_falls_back_to_normal_estimate(self):
        rows, _ = dataset.build_rows(
            REPO_ROOT,
            {},
            benchmark_version="50.0",
            speedrun_factor=1.5,
        )
        row = next(
            r for r in rows if r["map_id"] == "logs" and r["mode_id"] == "half_cash"
        )
        self.assertTrue(row["runtime_is_estimated"])
        self.assertNotEqual(row["runtime_estimate_method"], "speedrun_reference")
        self.assertIsNone(row["speedrun_wr_seconds"])
        self.assertEqual(row["speedrun_reference_method"], "speedrun_from_hard")
        self.assertIsNotNone(row["speedrun_reference_seconds"])
        self.assertIsNotNone(row["speedrun_current_mm_per_hour"])

    def test_deflation_uses_scaled_easy_reference(self):
        rows, _ = dataset.build_rows(
            REPO_ROOT,
            {},
            benchmark_version="50.0",
        )
        row = next(
            r for r in rows if r["map_id"] == "logs" and r["mode_id"] == "deflation"
        )
        self.assertEqual(row["speedrun_reference_method"], "speedrun_from_easy")
        easy = speedrun.reference("logs", "easy")
        self.assertEqual(row["speedrun_reference_seconds"], easy["seconds"])
        self.assertEqual(row["speedrun_factor"], 1.0)
        self.assertIsNotNone(row["speedrun_current_mm_per_hour"])

    def test_speedrun_factor_lowers_speedrun_rates(self):
        rows_1, _ = dataset.build_rows(
            REPO_ROOT, {}, benchmark_version="50.0"
        )
        rows_2, _ = dataset.build_rows(
            REPO_ROOT, {}, benchmark_version="50.0", speedrun_factor=2.0
        )
        a = next(r for r in rows_1 if r["map_id"] == "logs" and r["mode_id"] == "easy")
        b = next(r for r in rows_2 if r["map_id"] == "logs" and r["mode_id"] == "easy")
        self.assertAlmostEqual(
            a["speedrun_current_mm_per_hour"], b["speedrun_current_mm_per_hour"] * 2,
            places=1,
        )


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        rows, metadata = dataset.build_rows(
            REPO_ROOT,
            progress={},
            mo_monkey_money_multiplier=1.0,
            benchmark_version="50.0",
            resolution="2560x1440",
        )
        cls.rows = rows
        cls.metadata = metadata
        cls.path = cls.out / "rankings.csv"
        report.write_csv(rows, cls.path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_one_row_per_combination(self):
        self.assertEqual(self.metadata["map_count"], 81)
        self.assertEqual(self.metadata["mode_count"], 14)
        self.assertEqual(len(self.rows), 81 * 14)
        self.assertEqual(len({(r["map_id"], r["mode_id"]) for r in self.rows}), 81 * 14)

    def test_required_columns(self):
        required = {
            "map_id",
            "map_name",
            "map_difficulty",
            "mode_id",
            "mode_name",
            "reward_difficulty_group",
            "round_start",
            "round_end",
            "first_time_mm",
            "repeat_mm",
            "first_time_eligible",
            "benchmark_runtime_seconds",
            "first_time_mm_per_hour",
            "repeat_mm_per_hour",
            "current_mm_per_hour",
            "runtime_used_seconds",
            "runtime_is_estimated",
            "speedrun_reference_seconds",
            "speedrun_current_mm_per_hour",
            "player_xp_per_completion",
            "player_xp_per_hour",
            "total_rbe",
            "rbe_per_hour",
            "total_pops",
            "pops_per_hour",
            "data_quality_flags",
        }
        with self.path.open() as handle:
            header = next(csv.reader(handle))
        self.assertTrue(required.issubset(set(header)))

    def test_missing_measured_runtime_uses_estimate(self):
        row = next(
            r
            for r in self.rows
            if r["map_id"] == "monkey_meadow" and r["mode_id"] == "easy"
        )
        self.assertIsNone(row["benchmark_runtime_seconds"])
        self.assertTrue(row["runtime_is_estimated"])
        self.assertIsNotNone(row["runtime_used_seconds"])
        self.assertIsNotNone(row["first_time_mm_per_hour"])
        self.assertIn("runtime_estimated", row["data_quality_flags"])

    def test_measured_runtime_is_not_overwritten(self):
        row = next(
            r
            for r in self.rows
            if r["map_id"] == "cargo" and r["mode_id"] == "chimps"
        )
        self.assertIsNotNone(row["benchmark_runtime_seconds"])
        self.assertFalse(row["runtime_is_estimated"])
        self.assertIsNone(row["estimated_runtime_seconds"])
        self.assertEqual(
            row["runtime_used_seconds"], row["benchmark_runtime_seconds"]
        )

    def test_chimps_runtime_and_rates(self):
        row = next(
            r
            for r in self.rows
            if r["map_id"] == "cargo" and r["mode_id"] == "chimps"
        )
        self.assertIsNotNone(row["benchmark_runtime_seconds"])
        self.assertAlmostEqual(
            row["repeat_mm_per_hour"],
            row["repeat_mm"] / (row["benchmark_runtime_seconds"] / 3600),
            places=1,
        )
        # First-time is available, so it is the current rate.
        self.assertEqual(
            row["current_mm_per_hour"], row["first_time_mm_per_hour_effective"]
        )

    def test_current_mm_rate_falls_back_to_repeat(self):
        rows, _ = dataset.build_rows(
            REPO_ROOT,
            {"cargo": {"chimps": True}},
            benchmark_version="50.0",
        )
        row = next(
            r for r in rows if r["map_id"] == "cargo" and r["mode_id"] == "chimps"
        )
        self.assertEqual(row["first_time_mm_effective"], 0)
        self.assertEqual(row["current_mm_per_hour"], row["repeat_mm_per_hour"])

    def test_apopalypse_rbe_is_null(self):
        row = next(
            r
            for r in self.rows
            if r["map_id"] == "logs" and r["mode_id"] == "apopalypse"
        )
        self.assertIsNone(row["total_rbe"])
        self.assertIsNone(row["rbe_per_hour"])
        self.assertIn("rbe_unavailable", row["data_quality_flags"])

    def test_long_mm_file_has_both_reward_types(self):
        long_rows = report.reward_rows(self.rows)
        self.assertEqual(len(long_rows), 81 * 14 * 2)
        self.assertEqual(
            {(row["map_id"], row["mode_id"], row["reward_type"]) for row in long_rows},
            {
                (row["map_id"], row["mode_id"], reward_type)
                for row in self.rows
                for reward_type in ("first_time", "repeat")
            },
        )

    def test_progress_filter_in_dataset(self):
        progress_data = {"logs": {"chimps": True, "easy": False}}
        rows, _ = dataset.build_rows(
            REPO_ROOT, progress_data, benchmark_version="50.0"
        )
        logs_chimps = next(
            r for r in rows if r["map_id"] == "logs" and r["mode_id"] == "chimps"
        )
        logs_easy = next(
            r for r in rows if r["map_id"] == "logs" and r["mode_id"] == "easy"
        )
        self.assertEqual(logs_chimps["first_time_eligible"], "false")
        self.assertEqual(logs_chimps["first_time_mm_effective"], 0)
        self.assertEqual(logs_easy["first_time_eligible"], "true")


class RankingTests(unittest.TestCase):
    def test_ranking_order_and_ties(self):
        rows = [
            {"map_name": "B", "mode_name": "Easy", "rate": 10.0},
            {"map_name": "A", "mode_name": "Easy", "rate": 10.0},
            {"map_name": "C", "mode_name": "Easy", "rate": 20.0},
            {"map_name": "D", "mode_name": "Easy", "rate": None},
        ]
        ranked = report.rank(rows, "rate")
        self.assertEqual([r["map_name"] for r in ranked], ["C", "A", "B"])

    def test_first_time_filter(self):
        rows = [
            {"first_time_eligible": "true"},
            {"first_time_eligible": "false"},
            {"first_time_eligible": "unknown"},
        ]
        self.assertEqual(len(report.filter_first_time(rows)), 2)
        self.assertEqual(len(report.filter_first_time(rows, confirmed_only=True)), 1)


class SortTests(unittest.TestCase):
    def _rows(self) -> list[dict]:
        return [
            {
                "map_name": "Unmeasured",
                "mode_name": "Easy",
                "current_mm_per_hour": None,
                "first_time_mm_effective": 900,
                "repeat_mm": 180,
                "player_xp_per_hour": None,
                "player_xp_per_completion": 99999,
                "rbe_per_hour": None,
                "total_rbe": 99999,
            },
            {
                "map_name": "Slow",
                "mode_name": "CHIMPS",
                "current_mm_per_hour": 100.0,
                "first_time_mm_effective": 1000,
                "repeat_mm": 200,
                "player_xp_per_hour": 200.0,
                "player_xp_per_completion": 2000,
                "rbe_per_hour": 200.0,
                "total_rbe": 2000,
            },
            {
                "map_name": "Fast",
                "mode_name": "CHIMPS",
                "current_mm_per_hour": 300.0,
                "first_time_mm_effective": 3000,
                "repeat_mm": 600,
                "player_xp_per_hour": 100.0,
                "player_xp_per_completion": 1000,
                "rbe_per_hour": 100.0,
                "total_rbe": 1000,
            },
        ]

    def test_mm_sort_puts_measured_rates_first(self):
        names = [row["map_name"] for row in report.sort_rows(self._rows(), "mm")]
        self.assertEqual(names, ["Fast", "Slow", "Unmeasured"])

    def test_xp_and_rbe_sorts_use_their_rates(self):
        self.assertEqual(
            [row["map_name"] for row in report.sort_rows(self._rows(), "xp")],
            ["Slow", "Fast", "Unmeasured"],
        )
        self.assertEqual(
            [row["map_name"] for row in report.sort_rows(self._rows(), "rbe")],
            ["Slow", "Fast", "Unmeasured"],
        )

    def test_no_sort_keeps_input_order(self):
        names = [row["map_name"] for row in report.sort_rows(self._rows(), "none")]
        self.assertEqual(names, ["Unmeasured", "Slow", "Fast"])

    def test_unknown_sort_fails(self):
        with self.assertRaises(ValueError):
            report.sort_rows(self._rows(), "cash")


if __name__ == "__main__":
    unittest.main()
