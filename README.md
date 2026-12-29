# Digital Marketing Tools

Four small Python tools for the unglamorous part of digital marketing: planning
what to publish, writing ad copy that fits the platform limits, reading campaign
numbers properly, and checking that a page is technically sound before you spend
money sending traffic to it.

Everything runs on the Python standard library. No API keys, no accounts, no
dependencies.

## What is inside

| File | What it does |
| --- | --- |
| `content_calendar.py` | Builds a month of content ideas as CSV and Markdown, mixing channels, formats, pillars and calls to action |
| `ad_copy_generator.py` | Drafts Facebook, Google and LinkedIn ad copy from a brief and trims each line to the platform's character limit |
| `campaign_tracker.py` | Reads a campaign CSV and computes CTR, CPC, CPM, conversion rate, CPA and ROAS, then ranks campaigns and says scale, optimise, watch or pause |
| `seo_audit.py` | Audits one page: title, meta description, headings, image alt text, canonical, Open Graph, viewport, lang, robots, structured data, word count and links, scored out of 100 |
| `data/` | Sample campaign CSV, brand brief and a deliberately broken HTML page for testing |

## Install

```bash
git clone https://github.com/waleedivr/digital-marketing-tools.git
cd digital-marketing-tools
```

Python 3.8 or newer. Nothing to install.

## 1. Content calendar

```bash
python3 content_calendar.py --month 2027-01 --channels instagram,linkedin,blog \
    --goal leads --posts-per-week 4 --brand "Nile Ops" \
    --out out/calendar.csv --markdown out/calendar.md
```

The script spreads the posts over the working week (add `--weekend` to use
Saturday and Sunday too), rotates the channels, and pairs each post with a
content pillar and a call to action that match the goal you pass:

| Goal | Pillars it rotates |
| --- | --- |
| `awareness` | problem framing, how it works, customer story, myth vs fact, behind the scenes |
| `leads` | case study, checklist, comparison, demo invite, objection handling |
| `sales` | offer, testimonial, product tip, urgency, what you get |
| `retention` | how-to, feature spotlight, community, check-in, advanced tip |

Output (CSV, first rows):

```csv
date,weekday,channel,format,pillar,idea,cta,status
2027-01-04,Monday,instagram,carousel,case study,"Problem, what was tried, what worked, the result in numbers.",Get the checklist,planned
2027-01-05,Tuesday,linkedin,text post,checklist,Give away a checklist the reader can use without buying anything.,Book a 15-minute demo,planned
2027-01-06,Wednesday,blog,how-to article,comparison,"Compare the two realistic options honestly, including when not to buy.",See the comparison,planned
```

The Markdown version groups the same plan by week and adds a channel mix, so it
can go straight into a client update.

## 2. Ad copy generator

```bash
python3 ad_copy_generator.py --brief data/brand_brief.json --platform all --count 2
```

The brief is a JSON file with the words you already know about the offer:

```json
{
  "product": "Nile Ops",
  "audience": "operations managers at Egyptian field-service companies",
  "audience_short": "field-service teams",
  "benefit": "dispatch, tracking and invoicing in one place",
  "benefit_short": "One screen for dispatch and invoicing",
  "pain": "Dispatch lives in five WhatsApp groups",
  "pain_short": "dispatch is scattered across WhatsApp groups",
  "proof": "A Cairo maintenance company cut invoice delays from 21 days to 3",
  "offer": "First month free, setup included",
  "cta": "Book a 15-minute walkthrough",
  "keywords": ["field service software", "dispatch software egypt"]
}
```

Output, with the limit enforced per line:

```text
FACEBOOK
--------
Variant 1
  primary text (121/125) (trimmed from 275): Dispatch lives in five WhatsApp groups and the invoice goes out three weeks late? dispatch, tracking and invoicing in one
  headline (37/40) (trimmed from 47): Nile Ops: One screen for dispatch and

GOOGLE
------
Variant 1
  headline (26/30) (trimmed from 32): Nile Ops for field-service
  description (85/90) (trimmed from 123): One screen for dispatch and invoicing. A Cairo maintenance company cut invoice delays
  description (79/90): First month free, setup and data import included. Book a 15-minute walkthrough.
```

Limits used: Facebook primary text 125 and headline 40, Google Search headline
30 and description 90, LinkedIn hook 140 and post 3000. A line that does not fit
is cut at a word boundary and labelled with the length it was cut from, so you
can see where the message got squeezed and rewrite the brief instead of shipping
a truncated sentence.

`--json` returns the same variants as data.

## 3. Campaign tracker

```bash
python3 campaign_tracker.py --input data/campaigns.csv --min-roas 2.5 --max-cpa 120
```

CSV columns: `campaign, channel, impressions, clicks, spend, conversions, revenue`.

```text
Campaign                Channel            Spend   CTR%    CPC     CPA   ROAS  Verdict
Demo request - search b Google Search      9,600   9.00   4.39      59  15.38  scale
Partner webinar         LinkedIn           7,400   5.00   7.96     168   4.76  optimise CPA
Ramadan offer - search  Google Search     41,800   3.80   6.03     195   3.94  optimise CPA
Brand awareness - reels Instagram         21,000   3.00   2.20     219   1.26  watch
App install - broad     Facebook          16,300   2.00   3.98     429   0.70  pause
--------------------------------------------------------------------------------
TOTAL                                    151,300   2.10   4.43     185   3.48
```

Verdicts:

- **scale** - profitable and the cost per acquisition is inside your threshold
- **optimise CPA** - profitable, but you are paying too much per customer
- **watch** - below the ROAS target, still above break-even
- **pause** - losing money (ROAS under 1)

Every metric is computed from the columns you supply: CTR from clicks and
impressions, CPC and CPM from spend, conversion rate from clicks, CPA from spend
and conversions, ROAS from revenue and spend. Missing denominators return `-`
instead of infinity.

## 4. SEO audit

```bash
python3 seo_audit.py --url https://example.com
python3 seo_audit.py --file data/sample_page.html --json
```

```text
SEO audit - score 25/100
==================================

[PASS] HTTPS                https
[PASS] Title tag            8 chars: Services
[FAIL] Title length         8 chars (aim 15-60)
[FAIL] Meta description     0 chars
[FAIL] Single H1            2 h1 tag(s)
[FAIL] Image alt text       1/2 images without alt
[FAIL] Canonical link       missing
[FAIL] Open Graph tags      none
[PASS] Viewport meta        width=device-width, initial-scale=1
[FAIL] HTML lang            missing
[FAIL] Indexable            noindex
[FAIL] Structured data      none found
[FAIL] Content length       22 words (aim 300+)
[PASS] Internal links       1 internal, 1 external

Issues found: 11
```

Fifteen weighted checks add up to 100. The JSON output carries every check with
its weight, the full stats (title, description, h1s, image counts, link split,
word count) and the list of issues, which is what you want when the audit feeds
a report or a CI job.

Run it on `data/sample_page.html` to see what a failing page looks like, and on
your own site before and after a fix.

## Tests and checks

Each script exits with status 2 and a clear message on bad input: a missing
column, an unknown channel, a brief missing a field, a page that returns an HTTP
error. There is no silent failure mode that produces an empty report.

```bash
python3 content_calendar.py --month 2027-01 --channels instagram --goal leads
python3 ad_copy_generator.py --brief data/brand_brief.json --platform google
python3 campaign_tracker.py --input data/campaigns.csv
python3 seo_audit.py --file data/sample_page.html
```

## Project structure

```text
digital-marketing-tools/
├── content_calendar.py
├── ad_copy_generator.py
├── campaign_tracker.py
├── seo_audit.py
├── data/
│   ├── brand_brief.json
│   ├── campaigns.csv
│   └── sample_page.html
├── LICENSE
└── README.md
```

## License

MIT. Use it, change it, ship it.
