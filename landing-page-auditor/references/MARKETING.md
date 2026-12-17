# v1.2.0

# CONFIG

Use `samples/marketing/business.toml` as the business-profile template. Analysis policies are at the top of `scripts/marketing.py`. The Google collector's `CONFIG.collectMarketingContext` enables additional exports. This is a feature addition; existing audit inputs and v1.1 keyword/ad history remain usable.

# Request inputs together

When a marketing assessment is requested, ask once for all missing core/context inputs, using connected files if already provided:

1. Actual offer, intended audience, keyword/ad/page inputs and search-term report linked to triggering keywords. Include IDs, reporting period, currency, impressions, clicks and cost.
2. Where users actually are, the campaign's targeted/excluded locations and presence/interest settings, and where the business can serve customers. Country data alone cannot confirm eligibility within a state, city or postcode.
3. Optionally: primary/secondary conversion definitions, qualified leads or sales, actual revenue versus assigned values, attribution window, tracking confidence and target CPA/ROAS.

Optional commercial data must not block a relevance/offer-fit audit. If search terms, geography or coverage are unavailable, proceed with the supplied page/ad evidence, explicitly mark the missing analysis and avoid a clean-bill-of-health conclusion. Do not assume the business's offer or serviceable geography from page keywords.

# Collect or import

The existing `google_ads_snapshot.js` now optionally exports:

| Sheet | Contents | Scope |
|---|---|---|
| SearchTermSnapshots | Search term, triggering criterion ID, impressions, clicks, cost | Keyword-linked visible terms |
| UserCountrySnapshots | Physical user country, targeting flag, impressions, clicks, cost | Campaign/country; not page/keyword geography |
| LocationTargetSnapshots | Location criterion, exclusion flag, positive location targeting setting | Campaign configuration |
| ConversionActionSnapshots | Action resource/name, conversions, conversion value | Campaign/action; definitions require verification |

Set `collectMarketingContext: true`, keep `dryRun: true`, and Preview in the intended client account. Review counts/queries, then run with dry-run disabled when sheet collection is requested. All enabled queries finish before any write. The ledger is written last and includes context counts. Defaults still avoid account mutations and external messages.

For upgrading an existing v1.1 spreadsheet, use a fresh spreadsheet for v1.2 or change `runSheet` to a fresh tab name. The completion-ledger header has added columns; the collector deliberately refuses mismatched existing headers. Do not overwrite old ledger headers. Retained v1.1 CSVs remain compatible with `history.py`; preserve historical exports separately.

Google may omit some search terms; an absent term is not zero traffic. A missing triggering keyword ID remains unmapped rather than being joined by text. Physical-country data and presence/interest configuration are separate concepts. Configured targets can be regions/cities: do not compare those IDs directly to country coverage without an explicit mapping.

Google conversion value can represent a lead valuation, not revenue. Collector rows intentionally leave `primary`, `outcome`, `value_type`, `attribution_window_days`, `tracking_verified`, and `deduplicated` blank. An analyst must confirm them using account configuration/business records. Keep raw exports unchanged and make an annotated analysis copy. Do not set verification flags merely to obtain a result.

Manual UI exports are also supported: normalize them into the sample CSV schemas, documenting column mapping. Preserve resource IDs, currency and inclusive dates. Do not silently mix a 30-day term report with 28-day keyword totals. For collector exports pass the matching completion ledger with `--runs`; incomplete context exports then fail. Without a ledger, analysis accepts user-provided tables but explicitly reports that completion was not verified.

# Business context and intent review

Analyze one account/campaign/offer per invocation. The TOML template declares actual offer, audience, allowed/unsuitable intent phrases, serviceable country labels and optional commercial targets. Use `location_aliases` to map Google country IDs to the same coverage labels (e.g. 2840 → US). Unmapped or ambiguous geography should remain unknown, not be guessed from names. Empty service coverage means no geographic mismatch conclusion.

Phrase rules are a transparent triage aid, not an intent classifier validated across businesses. Overlapping positive/negative phrases yield `mixed`; unmatched terms yield `unknown`. Agent review is required for ambiguous business meaning, intent stage, geography, competitors, negation and informational searches. A term mentioning an API can still be suitable if the business actually sells one.

For reviewed terms, optionally add these columns to the annotated term CSV:

- `intent_label`: on_offer / off_offer / mixed / unknown.
- `review_status`: reviewed only after examining the actual offer and query.
- `review_evidence`: specific evidence explaining the judgment.
- `ad_fit`, `page_fit`: pass / fail / unknown based on exact ad/page text. These fit judgments must apply to the reviewed ad/page candidate; if several candidates differ, split the analysis inputs to the reviewed pairing rather than applying one judgment to every ad.

Only an on-offer term with reviewed evidence and `ad_fit=fail` supports an ad-message finding. The corresponding `page_fit=fail` supports a landing-page finding. Off-offer terms support traffic review; drafting negatives requires checking business intent and valuable conversions, not blindly excluding low-score queries. Model relevance below the configured threshold is only a low-confidence page hypothesis. Add a specific H1, opening paragraph, offer and CTA proposal only after verifying business facts.

# Optional commercial evidence

Accepted `outcome` should name a business outcome, e.g. qualified_lead or purchase. `primary` identifies the chosen primary goal; secondary form/page events do not count toward its CPA. `value_type=actual_revenue` is required for revenue/ROAS interpretation; assigned_value remains distinct. Use the action resource to distinguish actions even when names coincide.

`tracking_verified=true`, `deduplicated=true`, and a known numeric `attribution_window_days` are required before counts are trusted. All supplied primary rows for the chosen goal must be verified. Different attribution windows prevent CPA/ROAS target judgments. Counts must not double-count the same lead across actions or funnel stages. The script cannot independently validate these user declarations.

Campaign outcomes are campaign-level. Supply independently verified full campaign cost, its dates/currency and `full_campaign_cost_verified=true` in the profile to calculate CPA/ROAS. The engine deliberately does not use the sum of enabled keyword costs as a full campaign denominator. Minimum verified outcome count defaults to five before target assessment; this is a configurable triage guard, not a statistical significance claim. Delayed conversions, cohort differences and attribution changes still require interpretation.

# Run

From the extracted skill directory (replace sample paths for real analysis):

```bash
python3 scripts/marketing.py --keywords samples/history/keywords.csv --profile samples/marketing/business.toml --terms samples/marketing/search-terms.csv --geography samples/marketing/geography.csv --targets samples/marketing/targets.csv --commercial samples/marketing/commercial.csv --audits samples/history/audit-15.json --output runs/marketing-fixture
```

Omit `--commercial` to perform the same relevance/geography review without commercial data. Omit any unavailable context CSV; coverage reports that dimension as missing. Use `--snapshot-id` for a specific period and `--runs exports/runs.csv` to validate collector completion counts. Dates/currency must match for all provided performance tables. Analysis imports no model/browser dependencies; in Jupyter import `analyze_marketing` from the scripts directory and pass paths/keyword arguments directly.

The marketing layer uses audit files as current-state evidence within 14 days either side of the selected snapshot, preserving each capture date. It does not rewrite historical observations. Use `history.py` for strict preceding-only historical joins. Audit URLs/ad contexts must still be reviewed against the analyzed campaign's destination; do not infer served combinations. List verified candidate URLs in `reviewed_audit_urls` and ad IDs in `reviewed_ad_ids` in the business profile to allow automatic low-score page hypotheses. Without these declarations, audit scores remain contextual evidence and do not generate that finding. When intent varies between candidates, review each candidate separately.

# Outputs and priorities

`marketing.json` contains input coverage, keyword-level visible term coverage, term judgments, country eligibility, targeting notes, verified commercial context and ranked findings. `marketing.md` is the readable diagnosis/action report. The standard page audit and historical outputs remain separate linked evidence; marketing priority never changes their numerical scores or Google's actual buckets.

Rank = relative severity × evidence confidence × log(1 + affected cost). All values are exposed in CONFIG and output; this is an internal review-order heuristic, not expected savings or incremental revenue. Campaign-level geographic/commercial findings and keyword-level term/page findings can overlap. Never sum their affected-cost figures or call all of it wasted/recoverable spend. Cost and confidence influence review order; implementation effort and business importance must be added by the auditor before approving an action plan.

The final agent report should explain each diagnosis in plain language: finding, evidence, commercial relevance, exact proposed change, confidence and success measure. Include a comparison of search intent → ad offer → page offer, and account for language/currency/local availability when geography matters. Low CPA alone cannot override a wrong business outcome; a poor internal score alone does not justify changing a profitable page.

Sources: [Search term fields](https://developers.google.com/google-ads/api/fields/latest/search_term_view), [actual user location fields](https://developers.google.com/google-ads/api/fields/latest/user_location_view), [location settings](https://developers.google.com/google-ads/api/fields/latest/campaign), [conversion action definitions](https://developers.google.com/google-ads/api/fields/latest/conversion_action).
