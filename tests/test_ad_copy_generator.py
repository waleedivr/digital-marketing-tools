#!/usr/bin/env python3
"""Tests for ad_copy_generator.py.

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

import ad_copy_generator as ac  # noqa: E402


def brief() -> dict:
    return json.loads((ROOT / "data" / "brand_brief.json").read_text(encoding="utf-8"))


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "ad_copy_generator.py"), *args],
                          capture_output=True, text=True, check=False)


class FitTest(unittest.TestCase):
    def test_short_text_is_untouched(self):
        self.assertEqual(ac.fit("Short line", 40), ("Short line", False))

    def test_exact_limit_is_kept(self):
        text = "x" * 30
        self.assertEqual(ac.fit(text, 30), (text, False))

    def test_long_text_is_cut_at_a_word_boundary(self):
        final, trimmed = ac.fit("one two three four five", 12)
        self.assertTrue(trimmed)
        self.assertEqual(final, "one two")
        self.assertLessEqual(len(final), 12)

    def test_result_never_exceeds_the_limit(self):
        for limit in (5, 10, 25, 30, 40, 90, 125):
            final, _ = ac.fit("alpha beta gamma delta epsilon zeta eta theta", limit)
            self.assertLessEqual(len(final), limit)

    def test_trailing_punctuation_is_dropped(self):
        final, trimmed = ac.fit("first part, second part", 12)
        self.assertTrue(trimmed)
        self.assertFalse(final.endswith(","))

    def test_runs_of_whitespace_are_collapsed(self):
        self.assertEqual(ac.fit("a   b\n c", 20), ("a b c", False))


class CheckTest(unittest.TestCase):
    def test_reports_length_and_limit(self):
        item = ac.check("headline", "One screen for dispatch", "google_headline")
        self.assertEqual(item["chars"], len(item["text"]))
        self.assertEqual(item["limit"], 30)
        self.assertIsNone(item["trimmed_from"])

    def test_trimmed_lines_remember_their_original_length(self):
        long_text = "word " * 40
        item = ac.check("primary text", long_text, "facebook_primary")
        self.assertTrue(item["trimmed_from"])
        self.assertGreater(item["trimmed_from"], item["chars"])
        self.assertLessEqual(item["chars"], item["limit"])


class PlatformTest(unittest.TestCase):
    def setUp(self):
        self.brief = brief()

    def test_facebook_variants_fit_the_limits(self):
        for variant in ac.facebook(self.brief, 3):
            self.assertLessEqual(variant["primary"]["chars"], 125)
            self.assertLessEqual(variant["headline"]["chars"], 40)

    def test_google_variants_fit_the_limits(self):
        for ad in ac.google(self.brief, 3):
            self.assertEqual(len(ad["headlines"]), 3)
            self.assertEqual(len(ad["descriptions"]), 2)
            for item in ad["headlines"]:
                self.assertLessEqual(item["chars"], 30)
            for item in ad["descriptions"]:
                self.assertLessEqual(item["chars"], 90)

    def test_google_rotates_keywords(self):
        ads = ac.google(self.brief, 3)
        texts = [ad["headlines"][1]["text"].lower() for ad in ads]
        self.assertEqual(len(set(texts)), len(texts))

    def test_linkedin_variants_fit_the_limits(self):
        for post in ac.linkedin(self.brief, 2):
            self.assertLessEqual(post["hook"]["chars"], 140)
            self.assertLessEqual(post["post"]["chars"], 3000)

    def test_variant_count_is_respected(self):
        self.assertEqual(len(ac.facebook(self.brief, 5)), 5)

    def test_render_summarises_the_trimming(self):
        result = {"facebook": ac.facebook(self.brief, 1)}
        text = ac.render(self.brief, result)
        self.assertIn("Ad copy - Nile Ops", text)
        self.assertIn("FACEBOOK", text)
        self.assertIn("Lines shortened to fit a platform limit:", text)


class CliTest(unittest.TestCase):
    def test_json_output_for_one_platform(self):
        done = run_cli("--brief", str(ROOT / "data" / "brand_brief.json"),
                       "--platform", "google", "--count", "2", "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        payload = json.loads(done.stdout)
        self.assertEqual(list(payload), ["google"])
        self.assertEqual(len(payload["google"]), 2)

    def test_all_platforms_by_default(self):
        done = run_cli("--brief", str(ROOT / "data" / "brand_brief.json"), "--json")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(set(json.loads(done.stdout)), {"facebook", "google", "linkedin"})

    def test_missing_brief_field_exits_2(self):
        data = brief()
        data.pop("cta")
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as handle:
            json.dump(data, handle)
            path = handle.name
        done = run_cli("--brief", path)
        self.assertEqual(done.returncode, 2)
        self.assertIn("cta", done.stderr)

    def test_invalid_json_exits_2(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                         encoding="utf-8") as handle:
            handle.write("{not json")
            path = handle.name
        done = run_cli("--brief", path)
        self.assertEqual(done.returncode, 2)
        self.assertIn("not valid JSON", done.stderr)

    def test_missing_brief_file_exits_2(self):
        done = run_cli("--brief", "nope.json")
        self.assertEqual(done.returncode, 2)
        self.assertIn("brief not found", done.stderr)


if __name__ == "__main__":
    unittest.main()
