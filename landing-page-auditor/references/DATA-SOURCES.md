# v1.3.0

# CONFIG

Read this before collecting Google Ads data or page evidence for an audit. It sets the order of sources: a connected Google Ads tool first, then the Google Ads website in a browser, then exports from the user. `scripts/ads_to_csv.py` turns either source into the audit input CSV. All Google Ads access here is read-only.

# What the audit needs

| Need | Used by | Required? |
|---|---|---|
| Keyword text, campaign and ad group | audit | Yes |
| RSA headlines, descriptions, final URL | audit | Yes |
| Keyword final URL (when it overrides the ad's) | audit | When set |
| Quality Score and its three parts (landing page experience, ad relevance, expected CTR) | supplied ratings, calibration | Optional |
| Campaign, ad group, keyword and ad IDs | `history.py compare` | For history only |
| Search terms with their matched keyword | `marketing.py --terms` | Marketing only |
| Physical user country with cost | `marketing.py --geography` | Marketing only |
| Location targets, exclusions, presence/interest setting | `marketing.py --targets` | Marketing only |
| Conversion actions per campaign (primary/secondary) | `marketing.py --commercial` | Optional |

# Step 1: use a connected Google Ads tool

Look for Google Ads tools in the session before anything else (search the tool list for "google ads", "keyword", "quality score", "ad creative"). Call read-only tools only. Never call tools that create, update, pause, remove or change bids, even when one would be convenient. For each field above, note which tool supplied it; that list goes in the report's coverage section.

Two connectors seen in testing (December 2026), with what each covered:

| Field | `google_ads_get_*` connector (local) | Adspirer connector |
|---|---|---|
| Keywords + Quality Score 1–10 | `get_keyword_performance` | `get_keyword_performance` |
| Quality Score parts | No | `get_keyword_performance` with `campaign_id`, `include_live_fields: true`, `raw_data: true` |
| Keyword final URL | No | Same call as above (`raw_data` only) |
| RSA copy + final URL + ad ID | `get_ad_creatives` | `get_ad_creative` |
| Campaign / ad group / keyword IDs | Ad ID only | Yes |
| Search terms | `get_search_terms_report` (no matched keyword in output) | `analyze_search_terms` with `analysis_type: "raw_report"` |
| Location targets | No | `get_campaign_targeting` |
| Physical user country | No | No |
| Conversion actions | No | `get_conversion_action_performance` |

Connector limits found in testing; check for the same in any connector:

- The local connector returned exactly 200 rows per call with no paging. Treat a full page as truncated and re-pull per `campaign_id`. `ads_to_csv.py` warns when it sees this.
- Adspirer's account-wide keyword call reads only its nightly copy; an account outside that sweep returned zero rows with `"account_wide_no_live"`. Pass a `campaign_id` to get live data.
- Adspirer has a per-plan call quota (15 calls in the period tested). Budget calls: `list_campaigns` once, then one keyword call and one creative call per campaign in scope.
- Connector output without IDs can only be joined by campaign and ad group name. That is acceptable for an audit but not for `history.py`.

Save each raw tool result to a file unchanged (`raw/keywords.json`, `raw/ads.json`), then build the CSV:

```bash
python3 scripts/ads_to_csv.py --keywords raw/keywords.json --ads raw/ads.json --output runs/my-audit/input.csv --min-impressions 1
```

It accepts the raw connector text, including the `[{"type":"text","text":...}]` wrapper, and writes `input.coverage.json` beside the CSV. Read its warnings and carry them into the report.

# Step 2: open Google Ads in a browser for anything missing

If no Google Ads tool is connected, or a needed field is missing from it, open the browser at `https://ads.google.com` (the built-in browser, or Claude in Chrome if the user prefers it). Load the matching browser skill first.

- The user signs in. Do not type passwords or verification codes. If the page asks for them, ask the user to complete sign-in, then continue.
- If the login has several accounts, confirm the account with the user before reading anything.
- Read only. Do not edit campaigns, apply recommendations or dismiss notifications. Adding columns for a download is fine; do not save the change to a shared or saved view.
- Downloading a report is a file download: name the report and ask before each download.

Where to find each field. Google renames menus; if a path below is not found, type the page name into the search box at the top of Google Ads.

| Need | Page | Columns to add |
|---|---|---|
| Keywords, Quality Score and parts, IDs, final URL | Campaigns › Audiences, keywords and content › Search keywords | Quality Score, Landing page exp., Ad relevance, Exp. CTR, Final URL, Campaign ID, Ad group ID, Keyword ID |
| RSA copy | Campaigns › Ads | Ad ID, Final URL (headlines and descriptions are in the download) |
| Search terms | Campaigns › Insights and reports › Search terms | Keyword (the matched keyword) |
| Physical user country | Insights and reports › Report editor › predefined Geographic › User locations | Country, Location type, Cost |
| Location targets | Campaigns › Locations (or campaign Settings › Locations) | Targeted and excluded; presence vs interest option in Settings |
| Conversion actions | Goals › Conversions › Summary | Primary/secondary, counting, attribution window |

Set the date range to the same window for every report. Download as CSV and pass the files to `ads_to_csv.py` (it skips Google's title and date lines and the Total rows, and reads UTF-16 tab files). For marketing inputs, normalize the downloads into the `samples/marketing/` schemas as described in [MARKETING.md](MARKETING.md).

If downloads are not allowed, read the visible table into a CSV with the same column names, and state in the report that the data was transcribed from the screen.

# Step 3: ask for exports

If neither a connector nor a browser is available, ask the user for the two CSV downloads above (Search keywords and Ads), or set up the Ads Script collector described in [HISTORY.md](HISTORY.md). Do not proceed on keywords or ad copy that were guessed.

# Page evidence when live capture fails

`audit.py` live mode needs Playwright, Chrome and network access to the landing page. In a sandbox that blocks the page, get the HTML another way, save it to a file, put the file name in `html_path` and run with `--offline`:

1. A connected page-fetch tool (for example a scrape tool that returns HTML). Ask for HTML, not markdown, and let it render JavaScript when the page needs it.
2. The browser: open the landing page, wait for it to settle, save the rendered HTML (`document.documentElement.outerHTML`) and take a mobile-width screenshot for the visual checks in SKILL.md.

Record in the report how the HTML was obtained. Offline HTML still cannot show the fold, overlays or mobile layout without the screenshot.

For technical scores without local Lighthouse, Google's PageSpeed Insights API returns a Lighthouse report: open `https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url=<encoded page URL>&strategy=mobile` in the browser, save only the `lighthouseResult` object as JSON and set it as `lighthouse_json`. The audit accepts it only if its requested URL matches the row and its form factor is mobile. This path was not tested live during packaging.
