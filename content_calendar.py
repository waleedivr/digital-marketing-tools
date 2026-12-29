#!/usr/bin/env python3
"""Generate a month of social content ideas as a CSV or a Markdown plan.

The calendar mixes channels, formats, content pillars and calls to action, and
spreads the posts over the working week. It is a starting plan: swap any idea
you do not like, keep the structure.

Example
-------
    python3 content_calendar.py --month 2027-01 --channels instagram,linkedin,blog
    python3 content_calendar.py --month 2027-01 --goal leads --posts-per-week 5 \
        --out out/calendar.csv --markdown out/calendar.md
"""
from __future__ import annotations

import argparse
import calendar as cal
import csv
import datetime as dt
import json
import random
import sys
from pathlib import Path

PILLARS = {
    "awareness": [
        "problem framing", "how it works", "customer story",
        "myth vs fact", "behind the scenes",
    ],
    "leads": [
        "case study", "checklist", "comparison", "demo invite",
        "objection handling",
    ],
    "sales": [
        "offer", "testimonial", "product tip", "urgency",
        "what you get",
    ],
    "retention": [
        "how-to", "feature spotlight", "community", "check-in",
        "advanced tip",
    ],
}

FORMATS = {
    "instagram": ["carousel", "reel", "static post", "story"],
    "facebook": ["link post", "image post", "question post"],
    "linkedin": ["text post", "document carousel", "poll"],
    "blog": ["how-to article", "listicle", "case study"],
    "email": ["newsletter", "product update", "digest"],
    "x": ["thread", "single post"],
}

HOOKS = {
    "problem framing": "Name the cost of the problem in one line, then ask who recognises it.",
    "how it works": "Show the process in 3 steps with one screenshot or diagram per step.",
    "customer story": "One customer, the before number, the after number.",
    "myth vs fact": "Take the most common objection and answer it with evidence.",
    "behind the scenes": "Show how the work actually gets done, including the boring parts.",
    "case study": "Problem, what was tried, what worked, the result in numbers.",
    "checklist": "Give away a checklist the reader can use without buying anything.",
    "comparison": "Compare the two realistic options honestly, including when not to buy.",
    "demo invite": "Invite to a 15-minute walkthrough, with the exact outcome they leave with.",
    "objection handling": "Answer the question buyers ask on the third call.",
    "offer": "State the offer, the price, and the deadline in the first two lines.",
    "testimonial": "Quote the customer, add the number that proves it.",
    "product tip": "One shortcut inside the product that saves a specific number of minutes.",
    "urgency": "Explain what changes after the deadline - never invent scarcity.",
    "what you get": "List exactly what is delivered, in the customer's words.",
    "how-to": "Teach one task end to end, in steps someone can follow today.",
    "feature spotlight": "One feature, the problem it removes, one screenshot.",
    "community": "Ask a question and reply to every answer.",
    "check-in": "Ask customers what is blocking them this month.",
    "advanced tip": "A trick that only makes sense to people already using the product.",
}

CTA = {
    "awareness": ["Read the full breakdown", "Save this for later",
                  "Share with someone who needs it"],
    "leads": ["Get the checklist", "Book a 15-minute demo", "See the comparison"],
    "sales": ["Start the trial", "Claim the offer", "Talk to sales"],
    "retention": ["Try it this week", "Open your dashboard", "Reply with your question"],
}


def month_days(year: int, month: int) -> list[dt.date]:
    _, last = cal.monthrange(year, month)
    return [dt.date(year, month, day) for day in range(1, last + 1)]


def slot_days(days: list[dt.date], per_week: int, weekends: bool) -> list[dt.date]:
    """Pick the posting days: spread `per_week` slots over each week."""
    allowed = [0, 1, 2, 3, 4] + ([5, 6] if weekends else [])
    per_week = max(1, min(per_week, len(allowed)))
    step = len(allowed) / per_week
    chosen_weekdays = {allowed[min(int(i * step), len(allowed) - 1)]
                       for i in range(per_week)}
    return [day for day in days if day.weekday() in chosen_weekdays]


def build_plan(month: str, channels: list[str], goal: str, per_week: int,
               brand: str, weekends: bool, seed: int) -> list[dict]:
    year, mon = (int(part) for part in month.split("-"))
    days = slot_days(month_days(year, mon), per_week, weekends)
    pillars = PILLARS[goal]
    ctas = CTA[goal]
    rng = random.Random(seed)

    plan = []
    format_counter: dict[str, int] = {}
    for index, day in enumerate(days):
        channel = channels[index % len(channels)]
        pillar = pillars[index % len(pillars)]
        options = FORMATS.get(channel, ["post"])
        used = format_counter.get(channel, 0)
        fmt = options[used % len(options)]
        format_counter[channel] = used + 1
        cta = ctas[index % len(ctas)]
        plan.append({
            "date": day.isoformat(),
            "weekday": day.strftime("%A"),
            "channel": channel,
            "format": fmt,
            "pillar": pillar,
            "idea": HOOKS[pillar],
            "cta": cta,
            "status": "planned",
        })
    rng.shuffle(plan)  # keeps the day slots, varies the mix
    plan.sort(key=lambda row: (row["date"], row["channel"]))
    return plan


def to_markdown(plan: list[dict], month: str, goal: str, brand: str) -> str:
    title = f"# Content calendar - {month}"
    lines = [title, "", f"Brand: **{brand}**  |  Goal: **{goal}**  |  "
                       f"Posts: **{len(plan)}**", ""]
    by_week: dict[str, list[dict]] = {}
    for row in plan:
        week = dt.date.fromisoformat(row["date"]).isocalendar()[1]
        by_week.setdefault(f"Week {week}", []).append(row)
    for week, rows in by_week.items():
        lines += [f"## {week}", "",
                  "| Date | Day | Channel | Format | Pillar | Idea | CTA |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for row in rows:
            lines.append(
                f"| {row['date']} | {row['weekday']} | {row['channel']} | "
                f"{row['format']} | {row['pillar']} | {row['idea']} | {row['cta']} |"
            )
        lines.append("")
    counts: dict[str, int] = {}
    for row in plan:
        counts[row["channel"]] = counts.get(row["channel"], 0) + 1
    lines += ["## Channel mix", ""]
    lines += [f"- {channel}: {count} posts" for channel, count in sorted(counts.items())]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--month", default=dt.date.today().strftime("%Y-%m"),
                        help="month to plan, as YYYY-MM (default: this month)")
    parser.add_argument("--channels", default="instagram,linkedin,facebook",
                        help="comma-separated channels: instagram, facebook, "
                             "linkedin, blog, email, x")
    parser.add_argument("--goal", default="awareness",
                        choices=sorted(PILLARS), help="what the month is for")
    parser.add_argument("--posts-per-week", type=int, default=4,
                        help="how many posts to schedule each week (default: 4)")
    parser.add_argument("--brand", default="your brand", help="brand name")
    parser.add_argument("--weekend", action="store_true",
                        help="also schedule posts on Saturday and Sunday")
    parser.add_argument("--seed", type=int, default=7, help="mix seed")
    parser.add_argument("--out", type=Path, help="write the CSV here")
    parser.add_argument("--markdown", type=Path, help="write the Markdown plan here")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    channels = [c.strip().lower() for c in args.channels.split(",") if c.strip()]
    unknown = [c for c in channels if c not in FORMATS]
    if unknown:
        parser.error("unknown channel(s): " + ", ".join(unknown) +
                     " (choose from " + ", ".join(sorted(FORMATS)) + ")")

    try:
        plan = build_plan(args.month, channels, args.goal, args.posts_per_week,
                          args.brand, args.weekend, args.seed)
    except ValueError:
        parser.error("--month must look like 2027-01")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(plan[0].keys()))
            writer.writeheader()
            writer.writerows(plan)
        print(f"CSV written to {args.out} ({len(plan)} posts)", file=sys.stderr)
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(
            to_markdown(plan, args.month, args.goal, args.brand), encoding="utf-8")
        print(f"Markdown written to {args.markdown}", file=sys.stderr)

    if args.json:
        print(json.dumps(plan, indent=2))
    elif not args.out and not args.markdown:
        print(to_markdown(plan, args.month, args.goal, args.brand), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
