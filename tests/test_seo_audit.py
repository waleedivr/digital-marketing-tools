#!/usr/bin/env python3
"""Tests for seo_audit.py.

Run with:  python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import seo_audit as sa  # noqa: E402

BASE = "https://example.com/page"
WORDS = " ".join(["content"] * 320)


def page(**parts) -> str:
    """Build an HTML page that passes every check, with parts overridden."""
    defaults = {
        "lang": '<html lang="en">',
        "head": (
            "<title>Field service software for Egyptian teams</title>"
            '<meta name="description" content="Dispatch, tracking and invoicing in one '
            'place for field-service companies that run ten to a hundred technicians.">'
            '<link rel="canonical" href="https://example.com/page">'
            '<meta property="og:title" content="Field service software">'
            '<meta property="og:image" content="https://example.com/og.png">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<script type="application/ld+json">{"@type": "Article"}</script>'
        ),
        "body": (
            "<h1>Dispatch and invoicing in one place</h1>"
            '<img src="a.png" alt="dashboard screenshot">'
            '<a href="/pricing">pricing</a>'
            f"<p>{WORDS}</p>"
        ),
    }
    defaults.update(parts)
    return (f"<!doctype html>{defaults['lang']}<head>{defaults['head']}</head>"
            f"<body>{defaults['body']}</body></html>")


def checks(result: dict) -> dict[str, dict]:
    return {check["check"]: check for check in result["checks"]}


class CleanPageTest(unittest.TestCase):
    def setUp(self):
        self.result = sa.audit(page(), BASE)
        self.checks = checks(self.result)

    def test_a_clean_page_scores_full_marks(self):
        self.assertEqual(self.result["score"], self.result["max_score"])
        self.assertEqual(self.result["issues"], [])

    def test_weights_add_up_to_one_hundred(self):
        self.assertEqual(self.result["max_score"], 100)

    def test_stats_are_reported(self):
        stats = self.result["stats"]
        self.assertEqual(stats["h1"], ["Dispatch and invoicing in one place"])
        self.assertEqual(stats["images"], 1)
        self.assertEqual(stats["images_without_alt"], 0)
        self.assertEqual(stats["internal_links"], 1)
        self.assertEqual(stats["external_links"], 0)
        self.assertGreaterEqual(stats["word_count"], 300)


class H1Test(unittest.TestCase):
    def test_one_h1_is_counted_once(self):
        result = sa.audit(page(body="<h1>Only heading</h1>"), BASE)
        self.assertTrue(checks(result)["Single H1"]["passed"])
        self.assertEqual(result["stats"]["h1"], ["Only heading"])

    def test_h1_with_inline_markup_is_still_one_h1(self):
        # Regression: every text node inside the h1 was appended to the list of
        # headings, so <h1>Text <span>more</span></h1> was reported as several
        # h1 tags and failed a 10-point check on valid markup.
        result = sa.audit(page(body="<h1>Field service <span>software</span> for Egypt</h1>"),
                          BASE)
        self.assertTrue(checks(result)["Single H1"]["passed"],
                        checks(result)["Single H1"]["detail"])
        self.assertEqual(result["stats"]["h1"],
                         ["Field service software for Egypt"])

    def test_h1_split_across_line_breaks_is_joined(self):
        result = sa.audit(page(body="<h1>Dispatch\n  and invoicing</h1>"), BASE)
        self.assertEqual(result["stats"]["h1"], ["Dispatch and invoicing"])

    def test_two_h1_tags_fail_the_check(self):
        result = sa.audit(page(body="<h1>One</h1><h1>Two</h1>"), BASE)
        self.assertFalse(checks(result)["Single H1"]["passed"])
        self.assertIn("2 h1", checks(result)["Single H1"]["detail"])

    def test_no_h1_fails_the_check(self):
        result = sa.audit(page(body="<h2>Only an h2</h2>"), BASE)
        self.assertFalse(checks(result)["Single H1"]["passed"])


class ImageAndLinkTest(unittest.TestCase):
    def test_missing_alt_is_counted(self):
        result = sa.audit(page(body='<img src="a.png">'), BASE)
        self.assertEqual(result["stats"]["images_without_alt"], 1)
        self.assertFalse(checks(result)["Image alt text"]["passed"])

    def test_blank_alt_is_counted(self):
        result = sa.audit(page(body='<img src="a.png" alt="  ">'), BASE)
        self.assertEqual(result["stats"]["images_without_alt"], 1)

    def test_external_and_internal_links_are_split(self):
        body = ('<a href="/a">a</a><a href="https://other.example/x">b</a>'
                '<a href="#top">c</a><a href="mailto:hi@example.com">d</a>'
                '<a href="tel:+201000000000">e</a><a href="javascript:void(0)">f</a>')
        result = sa.audit(page(body=body), BASE)
        self.assertEqual(result["stats"]["internal_links"], 1)
        self.assertEqual(result["stats"]["external_links"], 1)


class MetaTest(unittest.TestCase):
    def test_noindex_is_caught(self):
        head = page().split("<head>")[1].split("</head>")[0]
        result = sa.audit(page(head='<meta name="robots" content="noindex, follow">'
                                    + head), BASE)
        self.assertFalse(checks(result)["Indexable"]["passed"])

    def test_open_graph_needs_title_and_image(self):
        result = sa.audit(page(head='<title>Field service software for teams</title>'
                                    '<meta property="og:title" content="x">'), BASE)
        self.assertFalse(checks(result)["Open Graph tags"]["passed"])

    def test_https_is_required(self):
        result = sa.audit(page(), "http://example.com/page")
        self.assertFalse(checks(result)["HTTPS"]["passed"])

    def test_structured_data_is_detected(self):
        result = sa.audit(page(), BASE)
        self.assertTrue(checks(result)["Structured data"]["passed"])


class WordCountTest(unittest.TestCase):
    def test_script_and_style_text_is_not_counted(self):
        body = ("<p>one two three</p><script>var a = 'four five six seven';</script>"
                "<style>.a{color:red}</style>")
        result = sa.audit(page(body=body), BASE)
        self.assertEqual(result["stats"]["word_count"], 3)

    def test_short_content_fails(self):
        result = sa.audit(page(body="<h1>T</h1><p>too short</p>"), BASE)
        self.assertFalse(checks(result)["Content length"]["passed"])


class SampleFileTest(unittest.TestCase):
    def test_the_sample_page_scores_low_and_lists_issues(self):
        html = (ROOT / "data" / "sample_page.html").read_text(encoding="utf-8")
        result = sa.audit(html, "https://example.com/sample_page.html")
        self.assertLess(result["score"], 60)
        self.assertTrue(result["issues"])


class CliTest(unittest.TestCase):
    def test_file_mode_json(self):
        done = subprocess.run(
            [sys.executable, str(ROOT / "seo_audit.py"),
             "--file", str(ROOT / "data" / "sample_page.html"), "--json"],
            capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        payload = json.loads(done.stdout)
        self.assertIn("score", payload)
        self.assertIn("checks", payload)

    def test_missing_file_exits_2(self):
        done = subprocess.run(
            [sys.executable, str(ROOT / "seo_audit.py"), "--file", "nope.html"],
            capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("file not found", done.stderr)


if __name__ == "__main__":
    unittest.main()
