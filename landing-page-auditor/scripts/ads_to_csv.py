# v1.3.0
# CONFIG — converts connector JSON or Google Ads UI exports into the audit input CSV; read-only, no network.
CONFIG = {
    "connector_row_cap": 200,  # A connector page this size is treated as possibly truncated.
    "aliases": {  # Lower-case source column -> canonical field. Covers connector JSON keys and Google Ads UI headers.
        "keyword_text": "keyword", "keyword": "keyword", "search keyword": "keyword",
        "campaign_name": "campaign_name", "campaign": "campaign_name",
        "ad_group_name": "ad_group_name", "ad group": "ad_group_name",
        "campaign_id": "campaign_id", "campaign id": "campaign_id",
        "ad_group_id": "ad_group_id", "ad group id": "ad_group_id",
        "criterion_id": "criterion_id", "keyword id": "criterion_id", "keyword_id": "criterion_id",
        "match_type": "match_type", "match type": "match_type", "search keyword match type": "match_type",
        "quality_score": "google_quality_score", "quality score": "google_quality_score",
        "landing page exp.": "google_landing_page_experience", "landing_page_experience": "google_landing_page_experience",
        "post_click_quality_score": "google_landing_page_experience",
        "ad relevance": "google_ad_relevance", "ad_relevance": "google_ad_relevance", "creative_quality_score": "google_ad_relevance",
        "exp. ctr": "google_expected_ctr", "expected_ctr": "google_expected_ctr", "search_predicted_ctr": "google_expected_ctr",
        "final url": "final_url", "final_url": "final_url", "final_urls": "final_url",
        "ad_id": "ad_id", "ad id": "ad_id", "impressions": "impressions", "impr.": "impressions",
        "status": "status", "ad status": "status", "keyword status": "status",
    },
    "empty_values": ["", "--", " --", "null", "none"],  # Google Ads UI and connector placeholders for unknown.
    "output_fields": ["url", "keyword", "ad_headlines", "ad_descriptions", "html_path", "lighthouse_json",
                      "customer_id", "campaign_id", "ad_group_id", "criterion_id", "ad_id", "match_type",
                      "campaign_name", "ad_group_name", "google_quality_score", "google_landing_page_experience",
                      "google_ad_relevance", "google_expected_ctr", "mapping_note"],  # Audit CSV columns written.
}

import argparse
import csv
import io
import json
from pathlib import Path
import re
import sys


def clean(value):
    if isinstance(value, list):
        value = value[0] if value else ""
    text = "" if value is None else str(value).strip()
    return "" if text.casefold() in CONFIG["empty_values"] else text


def canonical(record):
    out = {}
    for key, value in record.items():
        name = CONFIG["aliases"].get(str(key).strip().casefold())
        if name and not out.get(name):
            out[name] = clean(value)
    return out


def read_text(path):
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def unwrap_json(data):
    """Accept raw connector output, including MCP [{type:text,text:...}] wrappers."""
    if isinstance(data, list) and data and isinstance(data[0], dict) and "text" in data[0] and "type" in data[0]:
        return unwrap_json(json.loads(data[0]["text"]))
    return data


def rows_from_json(text, kind):
    data = unwrap_json(json.loads(text))
    meta = {}
    if isinstance(data, dict):
        meta = {k: v for k, v in data.items() if not isinstance(v, list)}
        lists = [v for k, v in data.items() if isinstance(v, list) and k in (kind, "items", "rows", "results", "keywords", "ads")]
        data = lists[0] if lists else []
    return data, meta, "connector-json"


def rows_from_csv(text, kind):
    """Google Ads UI downloads start with a title and date line; find the real header row."""
    lines = text.splitlines()
    marker = "keyword" if kind == "keywords" else "headline"
    start = next((i for i, line in enumerate(lines) if "campaign" in line.casefold() and marker in line.casefold()), None)
    if start is None:
        raise ValueError(f"No header row with 'Campaign' and '{marker.title()}' columns found")
    body = "\n".join(lines[start:])
    delimiter = "\t" if body.split("\n", 1)[0].count("\t") > body.split("\n", 1)[0].count(",") else ","
    rows = [r for r in csv.DictReader(io.StringIO(body), delimiter=delimiter)
            if not str(next(iter(r.values()), "")).strip().casefold().startswith("total")]
    meta = {"report_title": lines[0].strip() if start else "", "report_period": lines[1].strip() if start > 1 else ""}
    return rows, meta, "google-ads-ui-export"


def load(path, kind):
    text = read_text(path)
    return rows_from_json(text, kind) if text.lstrip()[:1] in "[{" else rows_from_csv(text, kind)


def ad_text(record):
    """Headlines and descriptions from connector lists ({text}) or UI columns (Headline 1..15, Description 1..4)."""
    out = {}
    for part in ("headline", "description"):
        values = record.get(part + "s")
        if isinstance(values, list):
            texts = [clean(v.get("text") if isinstance(v, dict) else v) for v in values]
        else:
            numbered = sorted((int(m.group(1)), v) for k, v in record.items()
                              if (m := re.fullmatch(part + r"\s*(\d+)", str(k).strip().casefold())))
            texts = [clean(v) for _, v in numbered]
        out[part] = [t for t in texts if t]
    return " | ".join(out["headline"]), " ".join(out["description"])


def group_key(row):
    if row.get("ad_group_id"):
        return ("id", row.get("campaign_id", ""), row["ad_group_id"])
    return ("name", row.get("campaign_name", "").casefold(), row.get("ad_group_name", "").casefold())


def convert(keywords_path, ads_path, output, *, min_impressions=0, include_paused=False):
    kw_rows, kw_meta, kw_source = load(keywords_path, "keywords")
    ad_rows, ad_meta, ad_source = load(ads_path, "ads")
    ads_by_group, warnings = {}, []
    for raw in ad_rows:
        rec = canonical(raw)
        if not include_paused and rec.get("status", "").upper() in {"PAUSED", "REMOVED"}:
            continue
        headlines, descriptions = ad_text(raw)
        if not headlines and not descriptions:
            continue
        rec.update(ad_headlines=headlines, ad_descriptions=descriptions)
        ads_by_group.setdefault(group_key(rec), []).append(rec)
    out_rows, unmatched, used_groups, no_url = [], [], set(), 0
    for raw in kw_rows:
        kw = canonical(raw)
        if not kw.get("keyword") or (not include_paused and kw.get("status", "").upper() in {"PAUSED", "REMOVED"}):
            continue
        try:
            if float(str(kw.get("impressions") or 0).replace(",", "")) < min_impressions:
                continue
        except ValueError:
            pass
        key = group_key(kw)
        ads = ads_by_group.get(key) or (ads_by_group.get(("name", kw.get("campaign_name", "").casefold(), kw.get("ad_group_name", "").casefold())) if key[0] == "id" else None)
        if not ads:
            unmatched.append({k: kw.get(k, "") for k in ("keyword", "campaign_name", "ad_group_name")})
            continue
        used_groups.add(key)
        for ad in ads:
            url = kw.get("final_url") or ad.get("final_url", "")
            if not url:
                no_url += 1
                continue
            basis = "ids" if key[0] == "id" else "campaign and ad group names"
            note = (f"Keyword joined to ad by {basis}; URL from {'keyword' if kw.get('final_url') else 'ad'} final URL. "
                    "Combined RSA text, not a served combination.")
            row = {f: "" for f in CONFIG["output_fields"]}
            row.update({k: v for k, v in kw.items() if k in row})
            row.update(url=url, keyword=kw["keyword"], ad_headlines=ad["ad_headlines"], ad_descriptions=ad["ad_descriptions"],
                       ad_id=ad.get("ad_id", ""), mapping_note=note)
            out_rows.append(row)
    if kw_meta.get("count") == CONFIG["connector_row_cap"] or len(kw_rows) == CONFIG["connector_row_cap"]:
        warnings.append(f"Keyword source returned exactly {CONFIG['connector_row_cap']} rows; it is probably truncated. "
                        "Re-pull per campaign_id or use a UI export.")
    if len(ad_rows) == CONFIG["connector_row_cap"]:
        warnings.append("Ad source returned a full page of rows; it is probably truncated.")
    if not any(r["google_landing_page_experience"] for r in out_rows):
        warnings.append("No Quality Score components (landing page experience, ad relevance, expected CTR) in the keyword source.")
    if not any(r["criterion_id"] for r in out_rows):
        warnings.append("No keyword/ad group IDs: fine for an audit, but history.py compare needs IDs (use the collector or ID columns).")
    if out_rows and all("names" in r["mapping_note"] for r in out_rows):
        warnings.append("Joined by names only; renamed or duplicate-named ad groups can mis-join. Spot-check mapping.")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CONFIG["output_fields"])
        writer.writeheader()
        writer.writerows(out_rows)
    coverage = {"version": "1.3.0", "keyword_source": kw_source, "ad_source": ad_source,
                "keyword_source_meta": kw_meta, "ad_source_meta": ad_meta,
                "keywords_read": len(kw_rows), "ads_read": len(ad_rows), "audit_rows": len(out_rows),
                "keywords_without_ads": unmatched, "ad_groups_with_unused_ads": len(set(ads_by_group) - used_groups),
                "rows_without_url": no_url, "warnings": warnings}
    output.with_suffix(".coverage.json").write_text(json.dumps(coverage, indent=2, ensure_ascii=False), encoding="utf-8")
    return coverage


def main():
    parser = argparse.ArgumentParser(description="Build audit input CSV from Google Ads connector JSON or UI exports")
    parser.add_argument("--keywords", required=True, help="Keyword JSON (connector output) or Search keywords CSV export")
    parser.add_argument("--ads", required=True, help="Ad JSON (connector output) or Ads CSV export")
    parser.add_argument("--output", required=True, help="Audit input CSV to write; coverage JSON is written beside it")
    parser.add_argument("--min-impressions", type=float, default=0)
    parser.add_argument("--include-paused", action="store_true")
    args = parser.parse_args()
    coverage = convert(args.keywords, args.ads, args.output, min_impressions=args.min_impressions, include_paused=args.include_paused)
    print(json.dumps({k: coverage[k] for k in ("audit_rows", "keywords_read", "ads_read", "warnings")}, indent=2))
    return 0 if coverage["audit_rows"] else 2


if __name__ == "__main__":
    sys.exit(main())
