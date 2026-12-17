# Google Ads Landing Page Auditor

An agent skill (Claude and Codex) that checks whether a Google Ads landing page matches the keywords and ad copy that send people to it. It scores keyword-to-page and ad-to-page relevance with a cross-encoder model, adds Lighthouse technical results, checks ad claims and calls to action, and turns the findings into specific page and ad changes.

Current version: **1.3.1**. The scores are an internal, uncalibrated rubric. They are not Google's Quality Score and do not predict Google's landing page rating.

## What it does

- **Relevance scoring.** Scores each keyword and each ad against the page's H1 and its best-matching passage, using `cross-encoder/ms-marco-MiniLM-L6-v2` through Sentence Transformers. A weak body means the page is off-intent; a weak H1 over a strong body means a headline fix.
- **Technical checks.** Median mobile Lighthouse scores (performance, accessibility, best practices) from three lab runs, or an imported mobile report.
- **Claim and CTA checks.** Flags ad claims that the page does not repeat (free trials, guarantees, percentages, durations, counts) and pages with no recognisable call to action.
- **Marketing diagnosis (optional).** Search-term intent against the actual offer, where users really are against where the business serves, and verified conversions or revenue. All are local Python with no model download.
- **History (optional).** Compares dated Google Quality Score snapshots with earlier internal audits, joined by stable IDs.
- **Data collection.** Reads keywords and ads from a connected Google Ads tool. For anything the tool lacks, it uses the Google Ads website in a browser; failing both, it asks for CSV downloads. `scripts/ads_to_csv.py` converts either into the audit input.

Nothing in the skill changes a Google Ads account, publishes a page or submits a form.

## Repository layout

```
landing-page-auditor/        The skill package (upload or copy this folder)
├── SKILL.md                 Agent entry point and workflow
├── config.toml              Model, anchors, weights, thresholds
├── scripts/
│   ├── audit.py             Page capture, scoring, findings, report
│   ├── ads_to_csv.py        Connector JSON or Google Ads downloads → audit CSV
│   ├── marketing.py         Search-term, geography and commercial diagnosis
│   ├── history.py           Snapshot preparation and dated comparisons
│   ├── google_ads_snapshot.js  Read-only Google Ads Script collector
│   └── verify_semantic.py   Real-model smoke test
├── references/              Usage, scoring, data sources, marketing, history
├── samples/                 Synthetic inputs and example outputs (SaaS example)
├── tests/                   Python and Node test suites
└── VALIDATION.md            What was tested, and what was not
```

## Install

**Claude:** zip the `landing-page-auditor` folder (with `SKILL.md` inside it) and upload it as a skill, or place the folder under `~/.claude/skills/`.

**Codex:** place the folder at `~/.codex/skills/landing-page-auditor` and invoke `$landing-page-auditor`.

Start a new chat afterwards. The skill loads on requests such as "audit my landing page" or "why is my landing page experience below average".

## Setup for the scripts

Requires Python 3.11 to 3.13 (3.12 recommended), Node.js 22.19+ or 24+, npm and Chrome. On Python 3.10, `pip install tomli` lets the scripts read TOML.

```bash
cd landing-page-auditor
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
npm install --no-save --package-lock=false lighthouse@13.8.0
```

The model weights download on first use. Set `local_models_only = true` in `config.toml` afterwards to stop further downloads.

## Quick start

Score the two sample pages with the real model (no browser or Lighthouse needed):

```bash
.venv/bin/python scripts/audit.py --input samples/input.csv --output runs/sample \
  --config config.toml --offline --skip-lighthouse
```

Build an audit input from Google Ads data, then run a live audit:

```bash
python3 scripts/ads_to_csv.py --keywords raw/keywords.json --ads raw/ads.json \
  --output runs/my-audit/input.csv
.venv/bin/python scripts/audit.py --input runs/my-audit/input.csv \
  --output runs/my-audit --config config.toml
```

`--keywords` and `--ads` accept a connector's raw JSON output or the CSV files downloaded from Google Ads (Search keywords and Ads reports).

Each run writes `audit.json` and `report.md`, plus per-row page captures, a mobile screenshot and raw Lighthouse reports in live mode. Exit code 0 means every row was fully scored; 2 means some evidence was missing and those rows are partial.

## How scoring works

- Each model logit is mapped linearly from the range -12 to +10 onto 0 to 100 and clamped. The anchors come from observed outputs of this model, not from calibration against Google.
- Keyword-to-page and ad-to-page scores average the H1 score and the best body-passage score. A page with no H1 or title is scored on body text and flagged.
- The overall score (40% keyword, 35% ad, 25% technical) is produced only when all three parts exist. Missing parts are never re-weighted.

See `landing-page-auditor/references/SCORING.md` for details and for how to calibrate against your own account's Google ratings.

## Limitations

- English by default. Other languages need another model and re-checked anchors.
- Semantic similarity cannot prove that a price, guarantee or delivery promise is true.
- Lighthouse results are lab data, not field data.
- Ad-to-page scoring uses all RSA assets combined, not the combinations Google actually serves.
- Some data paths were not tested live: the browser route through the Google Ads website and the PageSpeed Insights route for Lighthouse JSON. See `VALIDATION.md`.

## Tests

```bash
cd landing-page-auditor
python3 -m unittest discover -s tests
node tests/test_snapshot.js
.venv/bin/python scripts/verify_semantic.py
```

## Versioning

The package version is in `SKILL.md` metadata and in each `audit.json`. Each file's first-line marker shows the version in which that file last changed. Scores from 1.3.x are not comparable with 1.2.x because the logit anchors changed. Release notes are in `landing-page-auditor/README.md`.

## License

MIT (see `landing-page-auditor/LICENSE.txt`). The review workflow draws on [claude-ads](https://github.com/AgriciDaniel/claude-ads) and the collector on [wookstar-claude-plugins](https://github.com/henkisdabro/wookstar-claude-plugins), both MIT; their notices are in `UPSTREAM-LICENSES.txt`. Lighthouse, Sentence Transformers, Playwright and the default model are installed separately under their own licenses.
