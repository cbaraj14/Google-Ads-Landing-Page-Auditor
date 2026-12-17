# v1.3.1

# CONFIG

`config.toml` contains common settings. `scripts/audit.py` begins with all runtime defaults.

# Landing Page Auditor

One Codex/Agent Skills package combining a Paid Ads-inspired review workflow, Lighthouse technical audits and Sentence Transformers relevance scoring.

- Start with [setup and usage](references/USAGE.md).
- Understand [scoring and limitations](references/SCORING.md).
- See [upstream sources and licenses](references/PROVENANCE.md).
- Read [validation results](VALIDATION.md).
- Agent entry point: [SKILL.md](SKILL.md).
- Runnable inputs: [sample CSV](samples/input.csv) and two synthetic HTML pages.
- Example of specific fixes: [illustrative recommendations](samples/example-recommendations.md).

The script generates an internal report and JSON; the agent enriches findings with evidence-based copy proposals and a test plan. It does not reproduce Google Quality Score or publish changes.

`SKILL.md` starts with the required YAML delimiter so skill hosts can discover it; its version comment follows that delimiter. Other text/code files use a first-line version marker, with HTML using HTML-comment syntax. A file's marker is the package version in which that file last changed, so unchanged files keep older markers. The package version is in `SKILL.md` metadata and in `audit.json` (`version`).

Version 1.1.0 adds a Google Ads GAQL snapshot collector and timestamped comparisons against actual Google Quality Score components/performance. Start with [collection and history](references/HISTORY.md). The new scripts are `scripts/google_ads_snapshot.js` and `scripts/history.py`; the original audit engine now preserves stable IDs and capture timestamps.

Version 1.2.0 adds [marketing context](references/MARKETING.md): search-term intent/offer fit, actual-country versus service coverage, optional verified conversions/revenue and spend/confidence-based findings. `scripts/marketing.py` runs locally or from Jupyter; `collectMarketingContext` enables additional Google Ads exports. Templates and a synthetic example are in `samples/marketing/`.

Version 1.3.0 fixes scoring problems found in review and adds data collection:

- A page with no H1 or title is scored on body text instead of having an empty heading scored as irrelevant.
- Logit anchors widened from -6/+6 to -12/+10, so scores no longer cluster at 0 and 100.
- Findings separate an off-intent page (high) from a headline that misses the query while the body fits (medium), and flag relevant content that only appears late on the page.
- Claim checks catch more wording (guarantee, decimals such as 99.9%, 500+, 30-day), match spelling variants on the page and report each claim once. CTA phrases match whole words and include "talk to", "get started" and "request".
- `[weights]` and `[technical_weights]` in config can be partly overridden. Python 3.10 works with `tomli`. `audit.json` reports the package version.
- [Data sources](references/DATA-SOURCES.md): connected Google Ads tool first, then the Google Ads website in the browser, then exports; page HTML and Lighthouse fallbacks when live capture is blocked. New `scripts/ads_to_csv.py` converts connector JSON or UI downloads into the audit CSV.

Scores from 1.3.0 are not comparable with earlier versions because the anchors changed.

Version 1.3.1 replaces the sample business with a generic SaaS example (small-business invoicing software) across samples and tests. Scoring is unchanged.
