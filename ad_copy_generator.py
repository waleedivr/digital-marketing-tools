#!/usr/bin/env python3
"""Draft ad copy from a short brief, trimmed to each platform's limits.

Every line is measured against the real character limits and shortened at a
word boundary when it does not fit: Facebook and Instagram primary text (125)
and headline (40), Google Search headlines (30) and descriptions (90), LinkedIn
hook (140). The output shows the final text, its length, and what it was
trimmed from, so nothing ships over the limit by accident.

Example
-------
    python3 ad_copy_generator.py --brief data/brand_brief.json --platform all
    python3 ad_copy_generator.py --brief data/brand_brief.json --platform google --count 2
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

LIMITS = {
    "facebook_primary": 125,
    "facebook_headline": 40,
    "linkedin_post": 3000,
    "linkedin_hook": 140,
    "google_headline": 30,
    "google_description": 90,
}


def fit(text: str, limit: int) -> tuple[str, bool]:
    """Shorten text to `limit` characters at a word boundary."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text, False
    cut = text[:limit]
    if " " in cut:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip(" ,.;:-"), True


def check(label: str, text: str, limit_key: str) -> dict:
    limit = LIMITS[limit_key]
    final, trimmed = fit(text, limit)
    return {
        "label": label,
        "text": final,
        "chars": len(final),
        "limit": limit,
        "trimmed_from": len(" ".join(text.split())) if trimmed else None,
    }


def facebook(brief: dict, count: int) -> list[dict]:
    hooks = [
        "{pain}? {benefit}.",
        "If {pain_short}, this is for you. {benefit_short}.",
        "{audience_short} lose hours to this. {benefit_short}.",
    ]
    variants = []
    for index in range(count):
        hook = hooks[index % len(hooks)].format(**brief)
        body = f"{hook} {brief['proof']}. {brief['cta']}."
        headline = f"{brief['product']}: {brief['benefit_short']}"
        variants.append({
            "primary": check("primary text", body, "facebook_primary"),
            "headline": check("headline", headline, "facebook_headline"),
        })
    return variants


def google(brief: dict, count: int) -> list[dict]:
    keywords = brief.get("keywords") or [brief["product"]]
    ads = []
    for index in range(count):
        keyword = keywords[index % len(keywords)]
        headlines = [
            f"{brief['product']} for {brief['audience_short']}",
            f"{keyword.title()} Made Simple",
            brief["benefit_short"],
        ]
        descriptions = [
            f"{brief['benefit_short']}. {brief['proof']}.",
            f"{brief['offer']}. {brief['cta']}.",
        ]
        ads.append({
            "headlines": [check("headline", text, "google_headline")
                          for text in headlines],
            "descriptions": [check("description", text, "google_description")
                             for text in descriptions],
        })
    return ads


def linkedin(brief: dict, count: int) -> list[dict]:
    posts = []
    for index in range(count):
        hook = (f"{brief['pain'].rstrip('.')}. "
                f"This is what we changed for {brief['audience_short']}.")
        body = "\n".join([
            hook,
            "",
            f"What we did: {brief['benefit']}.",
            f"What it proved: {brief['proof']}.",
            f"What is on the table: {brief['offer']}.",
            "",
            f"{brief['cta']}.",
        ])
        posts.append({
            "hook": check("hook line", hook, "linkedin_hook"),
            "post": check("post", body, "linkedin_post"),
        })
    return posts


def render(brief: dict, result: dict) -> str:
    lines = [f"Ad copy - {brief['product']}", "=" * (9 + len(brief["product"])), ""]
    trimmed = 0
    for platform, variants in result.items():
        lines.append(platform.upper())
        lines.append("-" * len(platform))
        for index, variant in enumerate(variants, start=1):
            lines.append(f"Variant {index}")
            for block in variant.values():
                items = block if isinstance(block, list) else [block]
                for item in items:
                    if item["trimmed_from"]:
                        trimmed += 1
                        note = f" (trimmed from {item['trimmed_from']})"
                    else:
                        note = ""
                    lines.append(f"  {item['label']} ({item['chars']}/"
                                 f"{item['limit']}){note}: {item['text']}")
            lines.append("")
    lines.append(f"Lines shortened to fit a platform limit: {trimmed}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--brief", required=True, type=Path,
                        help="JSON file with product, audience, benefit, pain, "
                             "proof, offer, cta and keywords")
    parser.add_argument("--platform", default="all",
                        choices=["all", "facebook", "google", "linkedin"])
    parser.add_argument("--count", type=int, default=3,
                        help="variants per platform (default: 3)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    try:
        brief = json.loads(args.brief.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"error: brief not found: {args.brief}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"error: {args.brief} is not valid JSON ({exc})", file=sys.stderr)
        return 2

    missing = [key for key in
               ("product", "audience", "audience_short", "benefit", "benefit_short",
                "pain", "pain_short", "proof", "offer", "cta")
               if not brief.get(key)]
    if missing:
        print("error: the brief is missing: " + ", ".join(missing), file=sys.stderr)
        return 2

    builders = {"facebook": facebook, "google": google, "linkedin": linkedin}
    chosen = builders if args.platform == "all" else {args.platform: builders[args.platform]}
    result = {name: build(brief, args.count) for name, build in chosen.items()}

    print(json.dumps(result, indent=2) if args.json else render(brief, result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
