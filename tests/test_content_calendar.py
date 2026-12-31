#!/usr/bin/env python3
"""Tests for content_calendar.py.

Run with:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import content_calendar as cc  # noqa: E402


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "content_calendar.py"), *args],
                          capture_output=True, text=True, check=False)


class MonthDaysTest(unittest.TestCase):
    def test_thirty_one_day_month(self):
        self.assertEqual(len(cc.month_days(2027, 1)), 31)

    def test_thirty_day_month(self):
        self.assertEqual(len(cc.month_days(2027, 4)), 30)

    def test_leap_february(self):
        self.assertEqual(len(cc.month_days(2028, 2)), 29)

    def test_ordinary_february(self):
        self.assertEqual(len(cc.month_days(2027, 2)), 28)

    def test_days_are_in_the_month(self):
        days = cc.month_days(2027, 3)
        self.assertEqual(days[0], dt.date(2027, 3, 1))
        self.assertEqual(days[-1], dt.date(2027, 3, 31))


class SlotDaysTest(unittest.TestCase):
    def test_weekdays_only_by_default(self):
        days = cc.slot_days(cc.month_days(2027, 1), 5, weekends=False)
        self.assertTrue(days)
        self.assertTrue(all(day.weekday() < 5 for day in days))

    def test_one_post_per_week_lands_on_the_same_weekday(self):
        days = cc.slot_days(cc.month_days(2027, 1), 1, weekends=False)
        self.assertEqual(len({day.weekday() for day in days}), 1)

    def test_seven_posts_a_week_uses_every_day(self):
        days = cc.slot_days(cc.month_days(2027, 1), 7, weekends=True)
        self.assertEqual(len(days), 31)

    def test_weekend_days_are_used_when_asked(self):
        days = cc.slot_days(cc.month_days(2027, 1), 7, weekends=True)
        self.assertTrue(any(day.weekday() >= 5 for day in days))

    def test_no_weekend_days_without_the_flag(self):
        days = cc.slot_days(cc.month_days(2027, 1), 7, weekends=False)
        self.assertFalse(any(day.weekday() >= 5 for day in days))

    def test_posts_per_week_is_clamped(self):
        days = cc.slot_days(cc.month_days(2027, 1), 99, weekends=False)
        self.assertEqual(len({day.weekday() for day in days}), 5)


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.plan = cc.build_plan("2027-01", ["instagram", "linkedin"], "leads",
                                  4, "Nile Ops", False, 7)

    def test_one_row_per_posting_day(self):
        expected = len(cc.slot_days(cc.month_days(2027, 1), 4, False))
        self.assertEqual(len(self.plan), expected)

    def test_rows_are_inside_the_month(self):
        self.assertTrue(all(row["date"].startswith("2027-01-") for row in self.plan))

    def test_rows_are_sorted_by_date(self):
        dates = [row["date"] for row in self.plan]
        self.assertEqual(dates, sorted(dates))

    def test_channels_rotate(self):
        channels = {row["channel"] for row in self.plan}
        self.assertEqual(channels, {"instagram", "linkedin"})

    def test_pillars_come_from_the_goal(self):
        self.assertTrue(all(row["pillar"] in cc.PILLARS["leads"] for row in self.plan))

    def test_ideas_and_ctas_are_filled(self):
        for row in self.plan:
            self.assertEqual(row["idea"], cc.HOOKS[row["pillar"]])
            self.assertIn(row["cta"], cc.CTA["leads"])
            self.assertEqual(row["status"], "planned")

    def test_weekday_matches_the_date(self):
        for row in self.plan:
            self.assertEqual(row["weekday"],
                             dt.date.fromisoformat(row["date"]).strftime("%A"))

    def test_the_seed_is_reproducible(self):
        again = cc.build_plan("2027-01", ["instagram", "linkedin"], "leads",
                              4, "Nile Ops", False, 7)
        self.assertEqual(again, self.plan)

    def test_the_formats_are_known_for_the_channel(self):
        for row in self.plan:
            self.assertIn(row["format"], cc.FORMATS[row["channel"]])


class MarkdownTest(unittest.TestCase):
    def setUp(self):
        self.plan = cc.build_plan("2027-01", ["instagram", "blog"], "awareness",
                                  3, "Nile Ops", False, 7)
        self.markdown = cc.to_markdown(self.plan, "2027-01", "awareness", "Nile Ops")

    def test_header_carries_the_month_and_the_brand(self):
        self.assertIn("# Content calendar - 2027-01", self.markdown)
        self.assertIn("Nile Ops", self.markdown)

    def test_every_post_appears(self):
        for row in self.plan:
            self.assertIn(row["date"], self.markdown)

    def test_channel_mix_counts_every_post(self):
        total = sum(int(line.rsplit(" ", 2)[-2])
                    for line in self.markdown.splitlines()
                    if line.startswith("- ") and " posts" in line)
        self.assertEqual(total, len(self.plan))


class CliTest(unittest.TestCase):
    def test_json_output(self):
        done = run_cli("--month", "2027-01", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        plan = json.loads(done.stdout)
        self.assertTrue(plan)
        self.assertEqual(set(plan[0]), {"date", "weekday", "channel", "format",
                                        "pillar", "idea", "cta", "status"})

    def test_writes_csv_and_markdown(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "calendar.csv"
            md = Path(folder) / "calendar.md"
            done = run_cli("--month", "2027-02", "--out", str(out), "--markdown", str(md))
            self.assertEqual(done.returncode, 0, done.stderr)
            with out.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertTrue(rows)
            self.assertEqual(rows[0]["status"], "planned")
            self.assertIn("# Content calendar - 2027-02", md.read_text(encoding="utf-8"))

    def test_unknown_channel_exits_2(self):
        done = run_cli("--channels", "instagram,tiktok")
        self.assertEqual(done.returncode, 2)
        self.assertIn("unknown channel", done.stderr)

    def test_bad_month_exits_2(self):
        done = run_cli("--month", "2027-13")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--month", done.stderr)


if __name__ == "__main__":
    unittest.main()
