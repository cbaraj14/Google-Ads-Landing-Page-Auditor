# v1.2.0
# CONFIG — internal comparison policy, not Google rating thresholds.
CONFIG = {
    "max_audit_age_days": 14,  # Maximum age of a preceding audit to match a snapshot.
    "ids": ["customer_id", "campaign_id", "ad_group_id", "criterion_id"],  # Stable keyword identity.
    "buckets": {"BELOW_AVERAGE": 0, "AVERAGE": 1, "ABOVE_AVERAGE": 2},  # Ordinal direction only.
    "google_components": ["landing_page_experience", "ad_relevance", "expected_ctr"],  # Actual bucket fields.
    "metrics": ["impressions", "clicks", "cost", "conversions", "conversion_value"],  # Account-currency metrics.
    "audit_scores": ["keyword_page", "ad_page", "technical", "overall"],  # Internal 0–100 scores.
    "schema_version": "1.1.0",  # Supported collector schema.
    "compatible_schemas": ["1.1.0","1.2.0"],  # Additive marketing exports preserve keyword/ad schemas.
    "input_columns": ["url", "keyword", "ad_headlines", "ad_descriptions", "customer_id", "campaign_id",
        "ad_group_id", "criterion_id", "ad_id", "match_type", "mapping_note"],  # Prepared audit CSV.
}

import argparse
import csv
from datetime import datetime, timedelta, timezone, date
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit


def read_csv(path, required):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(line for line in stream if not line.startswith("#"))
        if not set(required).issubset(reader.fieldnames or []):
            raise ValueError(f"{path}: missing columns {sorted(set(required)-set(reader.fieldnames or []))}")
        return list(reader)


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include UTC offset")
    return parsed.astimezone(timezone.utc)


def identity(row):
    values = tuple(str(row.get(k, "")).strip() for k in CONFIG["ids"])
    if any(not re.fullmatch(r"\d+", v) for v in values):
        raise ValueError("Stable numeric IDs are required; keyword text is not a join key")
    return values


def number(value, *, nullable=False):
    if value in (None, "") and nullable:
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"Invalid nonnegative metric: {value}")
    return result


def urls(value):
    result = json.loads(value or "[]")
    if not isinstance(result, list) or any(not isinstance(v, str) for v in result):
        raise ValueError("Expected JSON array of strings")
    return result


def canonical_url(value):
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Expected http(s) URL without credentials")
    # Keep query strings, scheme, path case and trailing slashes; these may change the page.
    return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))


def copy_key(headlines, descriptions):
    # CSV represents RSA arrays using pipes; preserve word/case content, normalize separators/spacing.
    return " ".join((headlines + " " + descriptions).replace("|", " ").split())


def unique(rows, key):
    found = {}
    for row in rows:
        k = key(row)
        if k in found and found[k] != row:
            raise ValueError(f"Conflicting duplicate record: {k}")
        found[k] = row
    return list(found.values())


def load_snapshots(keyword_csv, ad_csv, run_csv):
    runs = unique(read_csv(run_csv, ["snapshot_id", "captured_at_utc", "customer_id", "schema_version", "status", "keyword_rows", "ad_rows"]),
                  lambda r: r["snapshot_id"])
    keywords = unique(read_csv(keyword_csv, CONFIG["ids"] + ["snapshot_id", "captured_at_utc", "keyword", "match_type",
        "keyword_final_urls", "keyword_mobile_urls", "quality_score", "account_timezone", "currency", "window_start", "window_end"]
        + CONFIG["google_components"] + CONFIG["metrics"]), lambda r: (r["snapshot_id"], identity(r)))
    ads = unique(read_csv(ad_csv, ["snapshot_id", "customer_id", "campaign_id", "ad_group_id", "ad_id", "final_urls", "mobile_urls", "headlines", "descriptions"]),
                 lambda r: (r["snapshot_id"], r["customer_id"], r["campaign_id"], r["ad_group_id"], r["ad_id"]))
    complete = {r["snapshot_id"]: r for r in runs if r["status"] == "complete"}
    for sid, run in complete.items():
        if run["schema_version"] not in CONFIG["compatible_schemas"]:
            raise ValueError("Unsupported snapshot schema: " + run["schema_version"])
        timestamp(run["captured_at_utc"])
        ks = [r for r in keywords if r["snapshot_id"] == sid]
        aa = [r for r in ads if r["snapshot_id"] == sid]
        if len(ks) != int(run["keyword_rows"]) or len(aa) != int(run["ad_rows"]):
            raise ValueError("Incomplete export for completed snapshot: " + sid)
        if any(r["customer_id"] != run["customer_id"] for r in ks + aa):
            raise ValueError("Account mismatch in snapshot: " + sid)
        if any(r["captured_at_utc"] != run["captured_at_utc"] for r in ks):
            raise ValueError("Snapshot timestamp mismatch: " + sid)
    ignored = sum(r["snapshot_id"] not in complete for r in keywords + ads)
    keywords = [r for r in keywords if r["snapshot_id"] in complete]
    ads = [r for r in ads if r["snapshot_id"] in complete]
    for row in keywords:
        for name in CONFIG["metrics"]:
            row[name] = number(row[name])
        if row["clicks"] > row["impressions"] or any(row[k] != int(row[k]) for k in ("clicks", "impressions")):
            raise ValueError("Invalid click/impression counts")
        qs = number(row["quality_score"], nullable=True)
        row["quality_score"] = qs if qs not in (None, 0) else None
        if row["quality_score"] is not None and (qs > 10 or qs != int(qs)):
            raise ValueError("Quality Score must be 1–10 or missing")
        for field in CONFIG["google_components"]:
            value = row[field].upper().replace(" ", "_")
            row[field] = value if value in CONFIG["buckets"] else None
        start, end = date.fromisoformat(row["window_start"]), date.fromisoformat(row["window_end"])
        if end < start:
            raise ValueError("Invalid performance window")
        row["window_days"] = (end-start).days + 1
    return keywords, ads, {"complete_runs": len(complete), "ignored_orphan_rows": ignored}


def candidates(keyword, ads):
    result = []
    for ad in ads:
        if ad["snapshot_id"] != keyword["snapshot_id"] or any(ad[k] != keyword[k] for k in CONFIG["ids"][:-1]):
            continue
        selected = urls(keyword["keyword_final_urls"]) or urls(ad["final_urls"])
        mobile = urls(keyword["keyword_mobile_urls"]) or urls(ad["mobile_urls"])
        note = "keyword URL override" if urls(keyword["keyword_final_urls"]) else "ad final URL"
        if mobile:
            note += "; mobile URLs exist: verify mobile destination manually"
        for url in selected:
            result.append((ad, url, note))
    return result


def prepare_inputs(keyword_csv, ad_csv, run_csv, output, snapshot_id=None):
    keywords, ads, coverage = load_snapshots(keyword_csv, ad_csv, run_csv)
    if not keywords:
        raise ValueError("No completed keyword snapshots")
    sid = snapshot_id or max(keywords, key=lambda r: timestamp(r["captured_at_utc"]))["snapshot_id"]
    if not any(r["snapshot_id"] == sid for r in keywords):
        raise ValueError("Snapshot ID not found in completed keyword data: " + sid)
    rows = []
    unmapped = []
    for keyword in (r for r in keywords if r["snapshot_id"] == sid):
        matches = candidates(keyword, ads)
        if not matches:
            unmapped.append(identity(keyword))
        for ad, url, note in matches:
            rows.append({**{k: keyword[k] for k in CONFIG["ids"]}, "ad_id": ad["ad_id"], "url": url,
                "keyword": keyword["keyword"], "match_type": keyword["match_type"],
                "ad_headlines": " | ".join(urls(ad["headlines"])),
                "ad_descriptions": " | ".join(urls(ad["descriptions"])), "mapping_note": note})
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="") as stream:
        stream.write("# v1.1.0\n")
        writer = csv.DictWriter(stream, fieldnames=CONFIG["input_columns"])
        writer.writeheader()
        writer.writerows(rows)
    summary = {**coverage, "snapshot_id": sid, "candidate_rows": len(rows), "unmapped_keywords": unmapped,
        "note": "Candidates in the same ad group; not observed served keyword/ad combinations. No Google performance allocated to ads."}
    target.with_suffix(".coverage.json").write_text(json.dumps(summary, indent=2))
    return summary


def load_audits(paths):
    audits = []
    for path in paths:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
        signature_base = {k: document.get(k) for k in ("score_type", "config", "dependencies")}
        for row in document["results"]:
            context = row.get("input_context", {})
            if not all(context.get(k) for k in CONFIG["ids"] + ["ad_id"]):
                continue  # Old audits remain usable alone but cannot be joined by text.
            identity(context)
            when = timestamp(row.get("captured_at_utc", document["created_utc"]))
            signature = hashlib.sha256(json.dumps({**signature_base,
                "lighthouse_version": (row.get("technical") or {}).get("version"),
                "page_source": row.get("page_source")}, sort_keys=True).encode()).hexdigest()
            audits.append({"row": row, "context": context, "at": when, "path": str(path),
                           "signature": signature, "fixture": document.get("fixture", False)})
    return audits


def component_scores(row):
    result = {k: v.get("score") for k, v in row.get("semantic", {}).items() if k in CONFIG["audit_scores"]}
    result["technical"] = (row.get("technical") or {}).get("score")
    result["overall"] = row.get("overall_score")
    for score in result.values():
        if score is not None and (not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 100):
            raise ValueError("Invalid internal audit score")
    return result


def performance(row):
    return {**{k: row[k] for k in CONFIG["metrics"]},
            "ctr_pct": 100*row["clicks"]/row["impressions"] if row["impressions"] else None,
            "cpc": row["cost"]/row["clicks"] if row["clicks"] else None,
            "cpa": row["cost"]/row["conversions"] if row["conversions"] else None,
            "conversion_rate_pct": 100*row["conversions"]/row["clicks"] if row["clicks"] else None}


def difference(current, previous):
    return round(current-previous, 4) if current is not None and previous is not None else None


def compare_history(keyword_csv, ad_csv, run_csv, audit_paths, output, max_age_days=None):
    max_age = CONFIG["max_audit_age_days"] if max_age_days is None else max_age_days
    if not math.isfinite(max_age) or max_age < 0:
        raise ValueError("max_age_days must be finite and nonnegative")
    keywords, ads, coverage = load_snapshots(keyword_csv, ad_csv, run_csv)
    audits = load_audits(audit_paths)
    comparisons, keyword_trends = [], []
    previous_keywords, previous_pairs = {}, {}
    for keyword in sorted(keywords, key=lambda r: (timestamp(r["captured_at_utc"]), identity(r))):
        key = identity(keyword)
        now = timestamp(keyword["captured_at_utc"])
        previous = previous_keywords.get(key)
        item = {"snapshot_id": keyword["snapshot_id"], "captured_at_utc": keyword["captured_at_utc"],
            "identity": dict(zip(CONFIG["ids"], key)), "keyword": keyword["keyword"],
            "google": {k: keyword[k] for k in ["quality_score"]+CONFIG["google_components"]},
            "currency": keyword["currency"], "window_start": keyword["window_start"], "window_end": keyword["window_end"],
            "performance": performance(keyword), "delta_quality_score": None, "component_direction": {},
            "previous_snapshot_id": previous["snapshot_id"] if previous else None,
            "performance_delta": None, "overlapping_windows": None}
        if previous:
            item["delta_quality_score"] = difference(keyword["quality_score"], previous["quality_score"])
            for c in CONFIG["google_components"]:
                delta = difference(CONFIG["buckets"].get(keyword[c]), CONFIG["buckets"].get(previous[c]))
                item["component_direction"][c] = None if delta is None else ("improved" if delta > 0 else "declined" if delta < 0 else "unchanged")
            same_window = keyword["window_days"] == previous["window_days"] and keyword["currency"] == previous["currency"] and keyword["account_timezone"] == previous["account_timezone"]
            if same_window:
                item["performance_delta"] = {k: difference(v, performance(previous)[k]) for k, v in item["performance"].items()}
            item["overlapping_windows"] = max(keyword["window_start"], previous["window_start"]) <= min(keyword["window_end"], previous["window_end"])
        keyword_trends.append(item)
        previous_keywords[key] = keyword
        matches = candidates(keyword, ads)
        if not matches:
            comparisons.append({"snapshot_id": keyword["snapshot_id"], "identity": item["identity"], "status": "no_ad_url_context"})
        for ad, url, note in matches:
            url_key = canonical_url(url)
            expected_copy = copy_key(" | ".join(urls(ad["headlines"])), " | ".join(urls(ad["descriptions"])))
            eligible = [a for a in audits if identity(a["context"]) == key and a["context"]["ad_id"] == ad["ad_id"]
                and canonical_url(a["row"]["url"]) == url_key
                and copy_key(a["context"].get("ad_headlines", ""), a["context"].get("ad_descriptions", "")) == expected_copy
                and a["row"].get("keyword") == keyword["keyword"]
                and a["context"].get("match_type") == keyword["match_type"]
                and a["at"] <= now and now-a["at"] <= timedelta(days=max_age)]
            entry = {"snapshot_id": keyword["snapshot_id"], "captured_at_utc": keyword["captured_at_utc"],
                "identity": item["identity"], "ad_id": ad["ad_id"], "url": url,
                "google": item["google"], "mapping_note": note,
                "status": "no_preceding_matching_audit", "scores": None, "delta_internal": None}
            if eligible:
                audit = max(eligible, key=lambda a: a["at"])
                scores = component_scores(audit["row"])
                entry.update({"status": "matched" if any(v is not None for v in scores.values()) else "matched_unscored",
                    "scores": scores, "audit_path": audit["path"], "audit_at_utc": audit["at"].isoformat(),
                    "audit_status": audit["row"].get("status"), "audit_errors": audit["row"].get("errors", []),
                    "audit_age_days": round((now-audit["at"]).total_seconds()/86400, 4),
                    "page_sha256": audit["row"].get("page_sha256"), "fixture": audit["fixture"]})
                pair = key + (ad["ad_id"], url_key)
                prior = previous_pairs.get(pair)
                entry["internal_comparable"] = bool(prior and prior["signature"] == audit["signature"])
                if entry["internal_comparable"]:
                    entry["delta_internal"] = {k: difference(scores.get(k), prior["scores"].get(k)) for k in CONFIG["audit_scores"]}
                entry["page_content_changed"] = bool(prior and prior["hash"] != entry["page_sha256"])
                entry["same_audit_reused"] = bool(prior and prior["at"] == audit["at"])
                entry["previous_internal_snapshot_id"] = prior["snapshot_id"] if prior else None
                entry["previous_internal_audit_at_utc"] = prior["at"].isoformat() if prior else None
                previous_pairs[pair] = {"signature": audit["signature"], "scores": scores, "hash": entry["page_sha256"], "at": audit["at"], "snapshot_id": keyword["snapshot_id"]}
            comparisons.append(entry)
    report = {"version": CONFIG["schema_version"], "fixture_data": any(a["fixture"] for a in audits), "max_audit_age_days": max_age, "coverage": {**coverage,
        "keyword_snapshots": len(keywords), "candidate_comparisons": len(comparisons),
        "matched": sum(r["status"] == "matched" for r in comparisons)},
        "keyword_trends": keyword_trends, "comparisons": comparisons,
        "note": "Google diagnostics are keyword-level current snapshots. Candidate ad pairings are not served combinations. Rolling performance windows must not be summed. Internal score changes are not evidence of causation or Google algorithm replication."}
    target = Path(output)
    target.mkdir(parents=True, exist_ok=True)
    (target/"history.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    lines = ["# Google diagnostics and internal audit history", "", "SYNTHETIC FIXTURE DATA" if report["fixture_data"] else "User-supplied snapshots; authenticity not independently verified.", "", report["note"], "", "Coverage: " + json.dumps(report["coverage"]), "",
             "## Actual Google diagnostics (one row per keyword snapshot)", "",
             "| Captured UTC | Keyword identity | QS | Landing page | Ad relevance | Expected CTR | CTR % | CPA | QS change |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in keyword_trends:
        g, p = r["google"], r["performance"]
        lines.append(f"| {r['captured_at_utc']} | {'/'.join(r['identity'].values())} | {g['quality_score']} | {g['landing_page_experience']} | {g['ad_relevance']} | {g['expected_ctr']} | {p['ctr_pct']} | {p['cpa']} | {r['delta_quality_score']} |")
    lines += ["", "## Internal comparisons", ""]
    for r in comparisons:
        lines.append(f"- {r['snapshot_id']} / {r['identity']['criterion_id']} / ad {r.get('ad_id', 'unknown')}: {r['status']}; scores={r.get('scores')}; changes={r.get('delta_internal')}")
    (target/"history.md").write_text("\n".join(lines)+"\n")
    return report


def main():
    parser = argparse.ArgumentParser(description="Prepare audit candidates or compare dated Google snapshots with internal audits")
    parser.add_argument("mode", choices=["prepare", "compare"])
    for name in ("keywords", "ads", "runs", "output"):
        parser.add_argument("--"+name, required=True)
    parser.add_argument("--snapshot-id")
    parser.add_argument("--audits", nargs="+", default=[])
    parser.add_argument("--max-audit-age-days", type=float, default=CONFIG["max_audit_age_days"])
    args = parser.parse_args()
    if args.mode == "prepare":
        report = prepare_inputs(args.keywords,args.ads,args.runs,args.output,args.snapshot_id)
    else:
        report = compare_history(args.keywords,args.ads,args.runs,args.audits,args.output,args.max_audit_age_days)
    print(json.dumps(report.get("coverage", report)))


if __name__ == "__main__":
    main()
