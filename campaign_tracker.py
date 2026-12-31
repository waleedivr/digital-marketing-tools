#!/usr/bin/env python3
"""Score marketing campaigns from a CSV export and rank them.

Reads one row per campaign with impressions, clicks, spend, conversions and
revenue, then computes CTR, CPC, CPM, conversion rate, CPA and ROAS, ranks the
campaigns and says which ones to scale, watch or pause.

Example
-------
    python3 campaign_tracker.py --input data/campaigns.csv
    python3 campaign_tracker.py --input data/campaigns.csv --min-roas 3 --max-cpa 120
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REQUIRED = ["campaign", "channel", "impressions", "clicks", "spend",
            "conversions", "revenue"]


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def load(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        missing = [col for col in REQUIRED if col not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("CSV is missing column(s): " + ", ".join(missing))
        rows = []
        for line, raw in enumerate(reader, start=2):
            try:
                rows.append({
                    "campaign": raw["campaign"].strip(),
                    "channel": raw["channel"].strip(),
                    "impressions": float(raw["impressions"] or 0),
                    "clicks": float(raw["clicks"] or 0),
                    "spend": float(raw["spend"] or 0),
                    "conversions": float(raw["conversions"] or 0),
                    "revenue": float(raw["revenue"] or 0),
                })
            except ValueError as exc:
                raise ValueError(f"line {line}: {exc}") from exc
    if not rows:
        raise ValueError("the CSV has no campaign rows")
    return rows


def analyse(rows: list[dict], min_roas: float, max_cpa: float) -> dict:
    out = []
    for row in rows:
        clicks = row["clicks"]
        spend = row["spend"]
        conversions = row["conversions"]
        revenue = row["revenue"]
        ctr = safe_div(clicks, row["impressions"]) * 100
        cpc = safe_div(spend, clicks)
        cpm = safe_div(spend, row["impressions"]) * 1000
        cvr = safe_div(conversions, clicks) * 100
        cpa = safe_div(spend, conversions)
        profit = revenue - spend
        # A row with no spend has no ROAS to divide by. Reporting 0.00 would call
        # free traffic a loss and put it at the bottom of the ranking.
        roas = revenue / spend if spend > 0 else None

        if roas is None:
            verdict = "scale" if profit > 0 else "watch"
        elif roas < 1:
            verdict = "pause"
        elif roas >= min_roas and (not conversions or cpa <= max_cpa):
            verdict = "scale"
        elif roas >= min_roas:
            verdict = "optimise CPA"
        else:
            verdict = "watch"

        out.append({**row, "ctr_pct": round(ctr, 2), "cpc": round(cpc, 2),
                    "cpm": round(cpm, 2), "cvr_pct": round(cvr, 2),
                    "cpa": round(cpa, 2) if conversions else None,
                    "roas": round(roas, 2) if roas is not None else None,
                    "profit": round(profit, 2),
                    "verdict": verdict})

    out.sort(key=lambda r: -(r["roas"] if r["roas"] is not None else float("inf")))
    totals = {
        "impressions": sum(r["impressions"] for r in rows),
        "clicks": sum(r["clicks"] for r in rows),
        "spend": round(sum(r["spend"] for r in rows), 2),
        "conversions": sum(r["conversions"] for r in rows),
        "revenue": round(sum(r["revenue"] for r in rows), 2),
    }
    totals["ctr_pct"] = round(safe_div(totals["clicks"], totals["impressions"]) * 100, 2)
    totals["cpc"] = round(safe_div(totals["spend"], totals["clicks"]), 2)
    totals["cpa"] = round(safe_div(totals["spend"], totals["conversions"]), 2)
    totals["roas"] = (round(totals["revenue"] / totals["spend"], 2)
                      if totals["spend"] > 0 else None)
    totals["profit"] = round(totals["revenue"] - totals["spend"], 2)
    return {"campaigns": out, "totals": totals,
            "thresholds": {"min_roas": min_roas, "max_cpa": max_cpa}}


def ratio(value: float | None) -> str:
    """Render a ratio that may be undefined (no spend to divide by)."""
    return f"{value:.2f}" if value is not None else "-"


def headline(label: str, item: dict) -> str:
    """One line describing the best or worst campaign by ROAS."""
    if item["roas"] is None:
        return (f"{label}: {item['campaign']} (no spend, "
                f"profit {item['profit']:,.0f})")
    return f"{label}: {item['campaign']} at {item['roas']:.2f}x " \
           f"(profit {item['profit']:,.0f})"


def as_text(result: dict, currency: str) -> str:
    lines = ["Campaign performance", "=" * 19, "",
             f"{'Campaign':<24}{'Channel':<14}{'Spend':>10}{'CTR%':>7}{'CPC':>7}"
             f"{'CPA':>8}{'ROAS':>7}  Verdict"]
    for row in result["campaigns"]:
        cpa = f"{row['cpa']:,.0f}" if row["cpa"] is not None else "-"
        lines.append(
            f"{row['campaign'][:23]:<24}{row['channel'][:13]:<14}"
            f"{row['spend']:>10,.0f}{row['ctr_pct']:>7.2f}{row['cpc']:>7,.2f}"
            f"{cpa:>8}{ratio(row['roas']):>7}  {row['verdict']}"
        )
    t = result["totals"]
    lines += ["-" * 80,
              f"{'TOTAL':<38}{t['spend']:>10,.0f}{t['ctr_pct']:>7.2f}"
              f"{t['cpc']:>7,.2f}{t['cpa']:>8,.0f}{ratio(t['roas']):>7}", ""]
    best = result["campaigns"][0]
    worst = result["campaigns"][-1]
    lines += [
        f"Currency: {currency}",
        headline("Best ROAS", best),
        headline("Worst ROAS", worst),
        f"Thresholds: scale at ROAS >= {result['thresholds']['min_roas']} and "
        f"CPA <= {result['thresholds']['max_cpa']:,.0f}",
        "Verdicts: scale = profitable and cheap enough | optimise CPA = profitable "
        "but acquisition is expensive | watch = below the ROAS target | pause = "
        "losing money (a campaign with no spend is never paused)",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", required=True, type=Path, help="campaign CSV")
    parser.add_argument("--min-roas", type=float, default=2.0,
                        help="ROAS at which a campaign is worth scaling (default 2)")
    parser.add_argument("--max-cpa", type=float, default=150.0,
                        help="highest acceptable cost per acquisition (default 150)")
    parser.add_argument("--currency", default="EGP", help="currency label")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    try:
        rows = load(args.input)
        result = analyse(rows, args.min_roas, args.max_cpa)
    except FileNotFoundError:
        print(f"error: file not found: {args.input}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(json.dumps(result, indent=2) if args.json
          else as_text(result, args.currency))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
