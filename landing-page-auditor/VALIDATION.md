# v1.3.1

# CONFIG

Release validation date: 17 December 2026. Environment: Python 3.12 (uv venv, CPU PyTorch, Sentence Transformers 6.3.0) and Python 3.10.12 with `tomli`, Linux, Node.js 22.24.0.

# Version 1.3.1 validation

- Samples and test fixtures now use a generic SaaS example (small-business invoicing software) instead of the earlier industry-specific example. Scoring code is unchanged; `audit.json` reports version 1.3.1.
- 67 Python tests passed on Python 3.12 and 3.10, and the Node collector fixture suite passed.
- `verify_semantic.py` passed with real model inference. Sample pages: aligned 97.3 keyword-to-page and 79.0 ad-to-page with no findings; unrelated 4.8 and 7.6 with high findings, a free-trial claim flag and a missing-CTA flag.
- `samples/marketing/example-marketing.md`, `samples/history/example-history.md` and `samples/history/prepared-input.csv` were regenerated from the new fixtures with the package's own CLIs and match their outputs.
- The 1.3.0 records below were measured on the earlier samples; their sample scores differ from these.

# Version 1.3.0 record


Release validation date: 16 December 2026. Environment: Python 3.12 (uv venv, CPU PyTorch 2.15.0, Sentence Transformers 6.3.0) and Python 3.10.12 with `tomli`, Linux, Node.js 22.24.0. Google Ads tools were called read-only; nothing in any account was changed.

# Version 1.3.0 validation

- 67 Python tests passed on Python 3.12 and 3.10: the 51 earlier tests (one expectation updated for the new anchors), 11 new scoring tests and 5 converter tests. New tests cover empty-heading scoring, anchor spread, H1-versus-body diagnosis, the late-content flag, claim variants and decimals, single reporting per claim, whole-word CTA phrases, partial config merges, connector JSON with the MCP wrapper, UI downloads with title lines, totals rows and UTF-16 tab encoding, truncation warnings, and converter output feeding `audit.py`.
- The Node collector fixture suite passed unchanged. All Python scripts compile; the collector passes `node --check`.
- Real model inference (`cross-encoder/ms-marco-MiniLM-L6-v2`, downloaded through Sentence Transformers): `verify_semantic.py` passed. Sample pages scored 95.4 (aligned) and 3.1 (unrelated) for keyword-to-page.
- Review test pages with real inference, before and after: page with no H1 or title 50.0 → 97.6 (body only, flagged); brand-slogan H1 with a relevant body 45.5 → 41.5, now reported as a medium H1 finding instead of weak relevance; off-topic API page stays near 3 with high findings; relevant content at the end of the page 71.3 → 66.7 with a late-content flag.
- Real-page smoke test: three keywords and one RSA from a connected Google Ads tool, converted with `ads_to_csv.py`, audited against saved HTML of the ad's final URL. Output: H1 findings on two keywords, a late-content flag, unverified ad claims listed once each, and an off-intent finding for the combined 19-asset ad text. That account data is not in the package.
- Google Ads connectors checked: one local connector (keyword, ad creative, search term and campaign reports; 200-row cap; ad ID only; no Quality Score parts) and Adspirer (Quality Score parts, targeting and conversion tools; an account-wide keyword call returned zero rows for an account outside its nightly sweep; the plan quota ran out after 15 calls). Findings are in `references/DATA-SOURCES.md`.
- Not tested in this release: the browser route through ads.google.com, the PageSpeed Insights route for Lighthouse JSON, live Playwright capture and live Lighthouse (no Chrome on the test machine).
- Scores are not comparable with 1.2.0 or earlier because the logit anchors changed.

# Prior release validation records

# v1.2.0

# CONFIG

Release validation date: 16 December 2026. This update uses synthetic inputs and mocked Google services; no live account or spreadsheet was accessed.

# Version 1.2.0 validation

- 51 Python tests passed: previous 30 audit/history checks plus 21 marketing-context tests.
- New marketing checks cover four mismatch types, campaign commercial interpretation, visible term coverage, unknown service coverage, physical versus interest location, unmapped country IDs remaining unknown, primary versus secondary outcomes, actual revenue versus assigned values, tracking and cost verification, low-count target safeguards, conflicting windows/currencies, cross-account exclusion, excess term spend, evidence-based ranking, phrase boundaries, mixed intent and context ledger counts.
- Expanded Node fixture suite passed: core and optional marketing query schemas, term resource-to-criterion mapping, physical-country basis, action metadata left unverified, optional sheet/ledger writes, cost conversion exactly once, Preview/dry-run isolation and cap overflow before writes.
- The marketing CLI fixture completed with five findings: traffic, ad-message, landing-page, geographic and commercial. Visible term cost covered 80% of observed keyword cost; hidden intent/spend were not inferred. Seven verified primary qualified leads yielded CPA 100/7; assigned lead values were not labelled revenue and no ROAS was produced.
- Existing v1.1 snapshot/history fixtures remain compatible. The v1.2 collector has additive context tables and expanded completion-ledger columns; a fresh sheet or ledger tab is required for an existing v1.1 deployment.
- Skill frontmatter validation, Python compilation, JavaScript syntax and ZIP integrity checks are part of release packaging.
- These tests establish deterministic behavior, not general intent-classifier accuracy, live GAQL authorization/compatibility, causal marketing impact, or independent verification of user-provided conversion definitions. Intent and offer-fit judgments beyond explicit rules require agent/auditor review.
- Original model/Lighthouse functionality was regression-tested without another model download; prior real-module validation records follow. The internal page-scoring formula is unchanged. No global installation, page publication or campaign mutation was performed.

# Prior release validation records


# CONFIG

Release validation date: 16 December 2026. New collector/history functionality was tested with synthetic fixtures only. No live Google Ads account or Google Sheet was accessed.

# Version 1.1.0 validation

- 30 Python behavioral tests passed, including the original 14 audit tests and 16 history/integration tests.
- Node collector fixture checks passed: relative date boundaries, GAQL field selection, cost micros converted once, missing diagnostics, RSA schema, dry-run isolation, Preview isolation, completion marker written last, and cap overflow before sheet writes.
- History CLI fixture run completed with 3 completed runs, 3 keyword snapshots, 3 candidate comparisons and 3 matching preceding audits.
- Preparation preserves stable IDs, exact RSA copy and URL query parameters; a prepared row retains that context and its capture timestamp through the audit runner.
- Unknown Google buckets / QS 0 remain unknown; zero conversions yield no CPA. Future/stale audits, changed ad copy and cross-account IDs do not silently match.
- Changing scoring config withholds internal deltas. Changing performance-window length withholds performance deltas. Rolling-window overlap is flagged; snapshots are never summed.
- Missing completed-export rows and conflicting duplicates fail; orphan rows without a completed run are ignored.
- The collector is a complete original JavaScript file for Google Ads Scripts. Mock tests do not prove live GAQL compatibility, authorization or Google Sheets behavior. Run its default dry-run/Preview against the intended account before scheduling.
- Model weights, browsers, global skill installations and ad account changes are not included in this release update. Existing model/Lighthouse capability was regression-tested through the audit test suite; prior real-module validation is retained below rather than claimed as newly repeated.

# Prior version 1.0.0 validation record


# CONFIG

Validation date: 15 December 2026. Environment: Python 3.12.13, macOS arm64, Node.js 26.13.0. Exact Python versions are recorded in `requirements-tested.txt`. No live ad account was accessed or changed.

# Completed checks

- Skill Creator `quick_validate.py`: passed (frontmatter, naming, no unfinished placeholders).
- Python compilation: audit script, real semantic smoke script and behavioral tests passed.
- Fourteen behavioral tests passed: weighted aggregate, missing-component handling, unavailable model, claim review flags, isolated row failures, Lighthouse URL/profile/runtime rejection, repeated-run median calculation, invalid weights, non-finite logits, internal destination rejection, script exclusion, nested headline extraction, truncated capture handling and shared-URL capture reuse.
- Offline CLI smoke: sample inputs produced reports and exit code 2 with both scoring components explicitly skipped. No fake numerical semantic scores or overall score were returned.
- Live Playwright capture: used installed Chrome in an isolated browser context, received HTTP 200, saved rendered HTML and a mobile screenshot; screenshot visually inspected. Captured page was the public Example Domain documentation page.
- Live Lighthouse 13.8.0 mobile run: no runtime error. Performance 100, accessibility 96, best practices 100. The package's technical aggregator consumed the genuine JSON and returned internal technical score 99.2. This was one live run; three-run median handling was separately tested with synthetic fixtures.
- Real Sentence Transformers inference: version 6.3.0 with PyTorch 2.15.0 and Transformers 5.27.1. Loaded the actual `cross-encoder/ms-marco-MiniLM-L6-v2` weights from a locally downloaded model directory with remote code disabled and offline loading enabled. Relevant synthetic service page scored 100.0 versus 0.0 for the unrelated synthetic page. These are the configured clamped internal scores, not probabilities or Google ratings.
- Combined real-data integration: actual model inference + saved browser-rendered HTML + the genuine mobile Lighthouse JSON produced `complete_internal_audit`, no evidence errors, semantic component scores 82.5 / 78.0, technical 99.2, overall internal score 85.1. This integration used saved evidence; it was not a fresh three-run live audit in one invocation.

# Scope of confidence

These checks establish that the scoring components run and integrate, and that missing evidence is handled explicitly. They do not establish predictive agreement with Google, causal score improvements, multilingual accuracy, effectiveness across industries, or robustness against every hostile website. The qualitative recommendations layer is an agent workflow, illustrated by `samples/example-recommendations.md`; it is not a separately validated autonomous copywriting model.

The actual model smoke test used pre-downloaded weights because the runtime download was slow. Default Hugging Face online model-resolution behavior is delegated to Sentence Transformers; a fresh automated first-run download through that library was not separately tested. The broad dependency ranges in `requirements.txt` are not fully exhaustively tested. `requirements-tested.txt` records the successful environment but is not a platform-independent lockfile.

The package does not include model weights, browsers, node_modules or virtual environments. Installation is documented in `references/USAGE.md` and requires network access on first setup.
