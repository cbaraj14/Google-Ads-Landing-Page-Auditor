# v1.2.0

# CONFIG

Edit `CONFIG` at the top of `scripts/google_ads_snapshot.js` for spreadsheet URL, lookback, limits and export sheets. Edit `CONFIG` in `scripts/history.py` for the audit freshness policy. CLI `--max-audit-age-days` overrides the 14-day default. These are collection/comparison policies, not Google algorithm parameters.

# Collect actual Google diagnostics

In one Google Ads client account, create a script under Tools / Bulk actions / Scripts and paste the complete `google_ads_snapshot.js`. This JavaScript must execute in Google Ads; it cannot authenticate or collect account data from Jupyter. The historical Python tools can run in Jupyter.

1. Create a dedicated blank Google spreadsheet and put its URL in `CONFIG.spreadsheetUrl`.
2. Leave `dryRun: true`. Authorize the script and Preview. Review the logged date window, counts and example rows. Preview mode also suppresses sheet writes, even if `dryRun` is false.
3. Set `dryRun: false` and run when you want the spreadsheet written. Schedule daily if desired. It reads the ad account; it never pauses ads, changes bids, sends email, or creates labels. It appends only to the configured sheet.
4. Export all three sheet tabs as CSV: `KeywordSnapshots`, `AdSnapshots` and `SnapshotRuns`. Keep the raw exports and dated audits as your historical record. Do not change the sheet headers or hand-edit IDs/dates.

Fields collected:

- Actual current keyword Quality Score and its three components (expected CTR, ad relevance, landing page experience).
- Customer/campaign/ad-group/criterion IDs, keyword text/match type and URL overrides.
- Impressions, clicks, account-currency cost, conversions and conversion value over the last 28 completed account-local calendar days by default. CTR, CPC, CPA and conversion rate are derived in Python from totals, not averages of keyword rates.
- Enabled Search RSA assets and URLs in a separate table. These are configured assets, not observed served combinations or keyword/ad-attributed performance.
- Capture UTC, account timezone, currency, explicit performance-window dates and completion ledger.

Scope: enabled Search campaigns, ad groups and keywords with impressions in the performance window. Ad context covers enabled RSAs. DSA, Shopping, PMax, paused/removed keywords, zero-impression keywords and other ad formats are not comprehensively covered. Missing diagnostics remain unknown. A cap overflow stops before any writes; narrow the scope or deliberately raise the configured cap. Query/schema errors stop rather than silently remove requested fields.

The keyword diagnostics are current when the script runs. The performance window is historical. Do not interpret a snapshot as backfilled historical Quality Score. Capturing a series going forward records changes observed at collection time. Google may revise conversion totals after collection; the snapshots retain what was observed then.

Both query results are buffered, then sheet rows are appended; a completion ledger is written last. A failure can leave orphan rows without a completion record. The importer ignores those rows. Keep exports from all tabs synchronized; completed runs with missing rows fail validation. Identical duplicated exports are deduplicated; conflicting duplicates fail.

# Prepare inputs for a fresh landing page audit

From the extracted skill directory:

```bash
python3 scripts/history.py prepare --keywords exports/keywords.csv --ads exports/ads.csv --runs exports/runs.csv --output runs/audit-input.csv
```

By default this prepares the latest completed keyword snapshot. Use `--snapshot-id` to select one explicitly. Each candidate row preserves IDs, exact RSA text and the URL. A keyword override takes precedence over the ad final URLs; multiple URLs or ads produce multiple candidate rows. Coverage is written beside the CSV. These candidate pairings do not prove that Google served that ad for that keyword. Google keyword performance is never allocated to candidate ads.

Mobile URL variants are collected and flagged for manual destination review; preparation uses configured desktop final URLs. Tracking templates, URL suffixes, custom parameters, geo redirects and experiments may change the served destination. Verify the effective URL before auditing, especially for mobile. Query parameters, path case, scheme and trailing slash are retained in historical joins; URL fragments are ignored. No keyword-text-only fallback joins occur.

Run the usual audit:

```bash
.venv/bin/python scripts/audit.py --input runs/audit-input.csv --output runs/audit-2026-12-16 --config config.toml
```

Use a fresh output directory. The resulting JSON preserves `input_context` and each page's capture timestamp. Existing v1.0 audits without stable IDs cannot be automatically matched; rerun with prepared inputs. Saved HTML is dated at audit ingestion, not its unknown original download time; use it only for contemporaneously captured evidence, not retrospective claims about an old page.

# Compare over time

Collect another Google snapshot after the audit, export the tabs, then run:

```bash
python3 scripts/history.py compare --keywords exports/keywords.csv --ads exports/ads.csv --runs exports/runs.csv --audits runs/audit-*/audit.json --output runs/history
```

The engine chooses the latest audit at or before each Google capture time, no more than 14 days old by default. Consequently an audit created after the first snapshot will only match a later snapshot. This prevents future observations from being inserted into earlier dates. An unchanged old audit can be reused within the freshness limit; `same_audit_reused` makes that explicit.

Matching requires customer, campaign, ad-group, criterion and ad IDs, exact keyword and match type, URL and normalized input ad text. Edited copy, a different destination or a different account will not silently match. A previously captured page may have changed since capture; freshness is a policy, not proof the live content stayed identical.

Outputs:

- `history.json`: actual keyword diagnostics/performance and separate candidate-page comparisons, coverage, unknown values and audit provenance.
- `history.md`: readable Google ratings, internal scores and changes. None/unknown values mean unavailable evidence, never zero performance or Below average.

Internal deltas are withheld when model/config, dependency metadata, Lighthouse version or capture source changes. Page content changes are flagged; those changes are the intended subject of testing. Component-only partial audits retain available scores and explicitly report their status/errors; absent scores stay missing. This tool does not calibrate internal 0–100 scores into Google's bucket labels.

Performance deltas require equal window length, currency and account timezone. Rolling windows often overlap; they are flagged and never summed. Google ratings/performance appear once per keyword snapshot in `keyword_trends`; candidate comparisons repeat the same diagnostics for context and must not be aggregated as independent impressions/spend. There is no claimed causal relationship between internal score improvement, Quality Score, CPA or CPC. Changes in targeting, competition, traffic mix, ad rotation or conversion attribution can confound a trend.

# Reproduce the fixture example

All data below are explicitly synthetic:

```bash
python3 scripts/history.py prepare --keywords samples/history/keywords.csv --ads samples/history/ads.csv --runs samples/history/runs.csv --output runs/fixture-input.csv
python3 scripts/history.py compare --keywords samples/history/keywords.csv --ads samples/history/ads.csv --runs samples/history/runs.csv --audits samples/history/audit-01.json samples/history/audit-08.json samples/history/audit-15.json --output runs/fixture-history
python3 -m unittest discover -s tests -v
node tests/test_snapshot.js
```

In Jupyter, import `prepare_inputs` or `compare_history` from `scripts/history.py` and pass the same paths as arguments. Both use the standard Python library; no model downloads, browser, pandas or Google credentials are needed for comparison.

# References

- [Wookstar Google Ads Scripts skill](https://github.com/henkisdabro/wookstar-claude-plugins/blob/main/plugins/google-ads-scripts/skills/google-ads-scripts/SKILL.md): GAQL, server filtering, units and bounded operations.
- [Google keyword_view](https://developers.google.com/google-ads/api/fields/latest/keyword_view)
- [Google criterion fields and current quality_info](https://developers.google.com/google-ads/api/fields/latest/ad_group_criterion)

# Marketing exports (v1.2.0)

The collector now supports optional context tables and an expanded completion ledger. Use a fresh spreadsheet or fresh ledger tab when upgrading to avoid changing old headers. See [MARKETING.md](MARKETING.md). History accepts both v1.1 and v1.2 collector ledgers; keyword/ad schemas are preserved.
