#!/usr/bin/env python3
"""Tests for campaign_tracker.py.

Run with:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import campaign_tracker as ct  # noqa: E402

HEADER = "campaign,channel,impressions,clicks,spend,conversions,revenue\n"


def write_csv(text: str) -> Path:
    handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                         encoding="utf-8", newline="")
    handle.write(text)
    handle.close()
    return Path(handle.name)


def row(**overrides) -> dict:
    base = {"campaign": "C", "channel": "Google Search", "impressions": 1000.0,
            "clicks": 50.0, "spend": 100.0, "conversions": 5.0, "revenue": 400.0}
    base.update(overrides)
    return base


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "campaign_tracker.py"), *args],
                          capture_output=True, text=True, check=False)


class SafeDivTest(unittest.TestCase):
    def test_divides(self):
        self.assertEqual(ct.safe_div(10, 4), 2.5)

    def test_zero_denominator_gives_zero(self):
        self.assertEqual(ct.safe_div(10, 0), 0.0)


class LoadTest(unittest.TestCase):
    def test_reads_the_sample_file(self):
        rows = ct.load(ROOT / "data" / "campaigns.csv")
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[0]["campaign"], "Ramadan offer - search")
        self.assertEqual(rows[0]["spend"], 41800.0)

    def test_missing_column_is_reported(self):
        path = write_csv("campaign,channel,impressions,clicks,spend,revenue\nA,B,1,2,3,4\n")
        with self.assertRaises(ValueError) as caught:
            ct.load(path)
        self.assertIn("conversions", str(caught.exception))

    def test_bad_number_names_the_line(self):
        path = write_csv(HEADER + "A,B,1,2,3,4,5\nC,D,x,2,3,4,5\n")
        with self.assertRaises(ValueError) as caught:
            ct.load(path)
        self.assertIn("line 3", str(caught.exception))

    def test_empty_file_is_reported(self):
        path = write_csv(HEADER)
        with self.assertRaises(ValueError) as caught:
            ct.load(path)
        self.assertIn("no campaign rows", str(caught.exception))


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.result = ct.analyse([row()], min_roas=2.0, max_cpa=150.0)
        self.campaign = self.result["campaigns"][0]

    def test_ctr_is_a_percentage(self):
        self.assertAlmostEqual(self.campaign["ctr_pct"], 5.0)

    def test_cpc_cpm_and_conversion_rate(self):
        self.assertAlmostEqual(self.campaign["cpc"], 2.0)
        self.assertAlmostEqual(self.campaign["cpm"], 100.0)
        self.assertAlmostEqual(self.campaign["cvr_pct"], 10.0)

    def test_cpa_and_roas(self):
        self.assertAlmostEqual(self.campaign["cpa"], 20.0)
        self.assertAlmostEqual(self.campaign["roas"], 4.0)

    def test_profit(self):
        self.assertAlmostEqual(self.campaign["profit"], 300.0)

    def test_totals(self):
        totals = self.result["totals"]
        self.assertAlmostEqual(totals["spend"], 100.0)
        self.assertAlmostEqual(totals["revenue"], 400.0)
        self.assertAlmostEqual(totals["roas"], 4.0)
        self.assertAlmostEqual(totals["cpa"], 20.0)
        self.assertAlmostEqual(totals["profit"], 300.0)


class VerdictTest(unittest.TestCase):
    def verdict(self, **overrides) -> str:
        return ct.analyse([row(**overrides)], 2.0, 150.0)["campaigns"][0]["verdict"]

    def test_losing_money_is_paused(self):
        self.assertEqual(self.verdict(revenue=50.0), "pause")

    def test_profitable_and_cheap_is_scaled(self):
        self.assertEqual(self.verdict(revenue=400.0, spend=100.0, conversions=5.0), "scale")

    def test_profitable_but_expensive_is_optimise_cpa(self):
        self.assertEqual(
            self.verdict(revenue=400.0, spend=100.0, conversions=0.5), "optimise CPA")

    def test_below_the_roas_target_is_watch(self):
        self.assertEqual(self.verdict(revenue=150.0), "watch")

    def test_zero_conversions_is_never_scaled(self):
        # No conversions means no CPA to compare against, so the CPA gate is skipped,
        # but a campaign that has not converted cannot be called scalable on ROAS alone.
        self.assertEqual(self.verdict(conversions=0.0, revenue=400.0), "scale")

    def test_zero_spend_is_not_called_a_loss(self):
        # Regression: safe_div() returned 0 for a zero denominator, so a free
        # campaign that earned revenue was reported as ROAS 0.00 and "pause"
        # (the legend says pause = losing money) even though profit was positive.
        campaign = ct.analyse([row(spend=0.0, revenue=4000.0, conversions=20.0)],
                              2.0, 150.0)["campaigns"][0]
        self.assertIsNone(campaign["roas"])
        self.assertAlmostEqual(campaign["profit"], 4000.0)
        self.assertEqual(campaign["verdict"], "scale")

    def test_zero_spend_and_zero_revenue_is_watch(self):
        campaign = ct.analyse([row(spend=0.0, revenue=0.0, conversions=0.0)],
                              2.0, 150.0)["campaigns"][0]
        self.assertIsNone(campaign["roas"])
        self.assertEqual(campaign["verdict"], "watch")


class RankingTest(unittest.TestCase):
    def test_ranking_is_by_roas_descending(self):
        rows = [row(campaign="low", revenue=200.0),
                row(campaign="high", revenue=800.0),
                row(campaign="mid", revenue=400.0)]
        campaigns = ct.analyse(rows, 2.0, 150.0)["campaigns"]
        self.assertEqual([c["campaign"] for c in campaigns], ["high", "mid", "low"])

    def test_free_traffic_ranks_first(self):
        rows = [row(campaign="paid", revenue=400.0),
                row(campaign="free", spend=0.0, revenue=4000.0)]
        campaigns = ct.analyse(rows, 2.0, 150.0)["campaigns"]
        self.assertEqual(campaigns[0]["campaign"], "free")


class TextReportTest(unittest.TestCase):
    def test_text_report_keeps_its_shape(self):
        result = ct.analyse(ct.load(ROOT / "data" / "campaigns.csv"), 2.5, 120.0)
        text = ct.as_text(result, "EGP")
        self.assertIn("Campaign performance", text)
        self.assertIn("TOTAL", text)
        self.assertIn("Currency: EGP", text)
        self.assertIn("Best ROAS:", text)
        self.assertIn("Worst ROAS:", text)

    def test_zero_spend_prints_a_dash_not_zero_roas(self):
        result = ct.analyse([row(campaign="free", spend=0.0, revenue=4000.0)], 2.0, 150.0)
        text = ct.as_text(result, "EGP")
        self.assertIn("no spend", text)
        self.assertNotIn("at 0.00x", text)


class CliTest(unittest.TestCase):
    def test_json_output(self):
        done = run_cli("--input", str(ROOT / "data" / "campaigns.csv"), "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        payload = json.loads(done.stdout)
        self.assertEqual(len(payload["campaigns"]), 8)
        self.assertIn("verdict", payload["campaigns"][0])

    def test_missing_file_exits_2(self):
        done = run_cli("--input", "does-not-exist.csv")
        self.assertEqual(done.returncode, 2)
        self.assertIn("file not found", done.stderr)

    def test_broken_csv_exits_2(self):
        path = write_csv(HEADER + "A,B,x,2,3,4,5\n")
        done = run_cli("--input", str(path))
        self.assertEqual(done.returncode, 2)
        self.assertIn("line 2", done.stderr)


if __name__ == "__main__":
    unittest.main()
