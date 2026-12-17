# v1.3.0
# CONFIG — transparent audit heuristics, not Google scoring or causal estimates.
CONFIG = {
    "version": "1.2.0",  # Marketing-context feature version.
    "minimum_goal_count": 5,  # Minimum verified outcome count before assessing a CPA/ROAS target.
    "minimum_target_clicks": 30,  # Minimum keyword clicks before a low-score page hypothesis.
    "review_below": 60,  # Internal score requiring investigation, not a Google bucket threshold.
    "max_context_audit_days": 14,  # Current-state audit freshness relative to the snapshot; not a historical backfill.
    "confidence": {"reviewed": 0.9, "rule": 0.65, "hypothesis": 0.45, "geography": 0.95},  # Evidence confidence for ranking.
    "severity": {"traffic": 3, "ad_message": 3, "landing_page": 3, "geographic": 4, "commercial": 2},  # Relative issue severity.
    "term_fields": ["snapshot_id","customer_id","campaign_id","ad_group_id","criterion_id","search_term","window_start","window_end","currency","impressions","clicks","cost"],  # Term input schema.
    "geo_fields": ["snapshot_id","customer_id","campaign_id","location_id","location_basis","window_start","window_end","currency","impressions","clicks","cost"],  # Actual location input schema.
    "target_fields": ["snapshot_id","customer_id","campaign_id","location_id","excluded","positive_geo_target_type"],  # Target settings input schema.
    "commercial_fields": ["snapshot_id","customer_id","campaign_id","action_name","window_start","window_end","currency","conversions","conversion_value"],  # Optional action-level campaign outcomes.
    "truthy": ["true","1","yes"],  # Explicit verification values.
}

import argparse
from datetime import date
import json
import math
from pathlib import Path
import re
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 and older.
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        sys.exit("marketing.py needs Python 3.11+ or `pip install tomli` to read the business profile.")
from history import read_csv, number, unique, identity, canonical_url, timestamp


def truth(value):
    return str(value).lower() in CONFIG["truthy"]


def phrase_matches(text, phrases):
    return [p for p in phrases if re.search(r"(?<!\w)" + re.escape(p.casefold()).replace(r"\ ",r"\s+") + r"(?!\w)", text.casefold())]


def classify_term(row, profile):
    if row.get("review_status") == "reviewed" and row.get("review_evidence", "").strip() and row.get("intent_label") in {"on_offer","off_offer","unknown","mixed"}:
        return row["intent_label"], "reviewed", row["review_evidence"]
    good=phrase_matches(row["search_term"],profile.get("on_offer_phrases",[]))
    bad=phrase_matches(row["search_term"],profile.get("off_offer_phrases",[]))
    if good and bad:
        return "mixed", "rule", {"on_offer":good,"off_offer":bad}
    if bad:
        return "off_offer", "rule", bad
    if good:
        return "on_offer", "rule", good
    return "unknown", "hypothesis", "No explicit business rule or reviewed intent evidence"


def load_context(path, fields, profile, keywords, snapshot_id):
    if not path:
        return [], {"provided":False,"accepted":0,"excluded":0}
    rows=read_csv(path,fields)
    rows=unique(rows,lambda r:tuple(r.get(k,"") for k in fields if k not in {"cost","clicks","impressions","conversions","conversion_value"}) + (r.get('targeting_location',''),r.get('action_resource','')))
    sample=keywords[0]
    accepted=[]; excluded=0
    for row in rows:
        if row["customer_id"]!=profile["customer_id"] or row["campaign_id"]!=profile["campaign_id"] or row["snapshot_id"]!=snapshot_id:
            excluded+=1;continue
        if "window_start" in row and (row["window_start"]!=sample["window_start"] or row["window_end"]!=sample["window_end"] or row["currency"]!=sample["currency"]):
            raise ValueError("Context window/currency differs from keyword data")
        for metric in ["cost","clicks","impressions","conversions","conversion_value"]:
            if metric in row:
                row[metric]=number(row[metric])
        if "impressions" in row and row["clicks"]>row["impressions"]:
            raise ValueError("Context clicks exceed impressions")
        accepted.append(row)
    return accepted,{"provided":True,"accepted":len(accepted),"excluded":excluded}


def analyze_marketing(keyword_csv, profile_path, output, *, terms=None, geography=None, targets=None, commercial=None, audits=None, snapshot_id=None, runs=None):
    with Path(profile_path).open("rb") as stream:
        profile=tomllib.load(stream)
    for field in ["customer_id","campaign_id","offer","audience"]:
        if not str(profile.get(field,"")).strip():
            raise ValueError("Business profile requires " + field)
    rows=read_csv(keyword_csv,["snapshot_id","captured_at_utc"]+["customer_id","campaign_id","ad_group_id","criterion_id","keyword","window_start","window_end","currency","impressions","clicks","cost"])
    rows=[r for r in rows if r["customer_id"]==profile["customer_id"] and r["campaign_id"]==profile["campaign_id"]]
    ledger=None
    if runs:
        ledger={r['snapshot_id']:r for r in read_csv(runs,['snapshot_id','customer_id','status']) if r['status']=='complete' and r['customer_id']==profile['customer_id']}
        rows=[r for r in rows if r['snapshot_id'] in ledger]
    if not rows:
        raise ValueError("No keyword data for the specified account/campaign")
    sid=snapshot_id or max(rows,key=lambda r:timestamp(r["captured_at_utc"]))["snapshot_id"]
    keywords=unique([r for r in rows if r["snapshot_id"]==sid],identity)
    if not keywords:
        raise ValueError("Snapshot not found")
    baseline=keywords[0]
    if ledger is not None:
        for path,field,required in [(terms,'search_term_rows',CONFIG['term_fields']),(geography,'geo_rows',CONFIG['geo_fields']),(targets,'target_rows',CONFIG['target_fields']),(commercial,'commercial_rows',CONFIG['commercial_fields'])]:
            if not path:continue
            expected=ledger[sid].get(field,'')
            if expected=='':raise ValueError('Ledger does not establish collection for '+field)
            exported=read_csv(path,required)
            observed=sum(r['snapshot_id']==sid and r['customer_id']==profile['customer_id'] for r in exported)
            if observed!=int(expected):raise ValueError('Incomplete context export: '+field)
    for row in keywords:
        if any(row[k]!=baseline[k] for k in ["window_start","window_end","currency"]):
            raise ValueError("Keyword snapshot mixes windows or currencies")
        if date.fromisoformat(row["window_end"])<date.fromisoformat(row["window_start"]):
            raise ValueError("Invalid window")
        identity(row)
        for field in ["impressions","clicks","cost"]:
            row[field]=number(row[field])
    keyword_map={identity(k):k for k in keywords}
    term_rows,term_coverage=load_context(terms,CONFIG["term_fields"],profile,keywords,sid)
    geo_rows,geo_coverage=load_context(geography,CONFIG["geo_fields"],profile,keywords,sid)
    target_rows,target_coverage=load_context(targets,CONFIG["target_fields"],profile,keywords,sid)
    commercial_rows,commercial_coverage=load_context(commercial,CONFIG["commercial_fields"],profile,keywords,sid)
    findings=[];term_details=[];keyword_rollups={};location_details=[]
    def add(kind,scope,evidence,cost,action,confidence_kind):
        confidence=CONFIG["confidence"][confidence_kind]
        severity=CONFIG["severity"][kind]
        findings.append({"diagnosis":kind,"scope":scope,"evidence":evidence,"affected_cost":round(cost,2),
            "currency":baseline["currency"],"confidence":confidence,"evidence_type":confidence_kind,"severity":severity,
            "priority_index":round(severity*confidence*math.log1p(cost),4),"recommended_action":action})
    for row in term_rows:
        if not row.get("criterion_id"):
            term_coverage["unmapped_rows"]=term_coverage.get("unmapped_rows",0)+1
            continue
        key=identity(row)
        if key not in keyword_map:
            term_coverage["unmapped_rows"]=term_coverage.get("unmapped_rows",0)+1
            continue
        label,source,evidence=classify_term(row,profile)
        term_details.append({**row,"intent_assessment":label,"assessment_source":source,"assessment_evidence":evidence})
        summary=keyword_rollups.setdefault(key,{"visible_term_cost":0,"off_offer_cost":0,"unknown_cost":0})
        summary["visible_term_cost"]+=row["cost"]
        if label=="off_offer":
            summary["off_offer_cost"]+=row["cost"]
            add("traffic",dict(zip(["customer_id","campaign_id","ad_group_id","criterion_id"],key)),
                {"search_term":row["search_term"],"intent":label,"basis":evidence},row["cost"],
                "Review this query against the actual offer. If unsuitable, draft a targeted negative or separate intent/ad group; check valuable conversion evidence before excluding.",source)
        elif label in {"unknown","mixed"}:
            summary["unknown_cost"]+=row["cost"]
        if source=="reviewed" and label=="on_offer":
            for field,kind in [("ad_fit","ad_message"),("page_fit","landing_page")]:
                if row.get(field)=="fail":
                    add(kind,dict(zip(["customer_id","campaign_id","ad_group_id","criterion_id"],key)),
                        {"search_term":row["search_term"],"review_evidence":evidence},row["cost"],
                        "Match the verified offer and search intent in the " + ("ad assets; test specific benefits and CTA." if kind=="ad_message" else "page H1, opening offer and CTA, or route to the appropriate service/product page."),"reviewed")
    rollups=[]
    for key,kw in keyword_map.items():
        summary=keyword_rollups.get(key,{"visible_term_cost":0,"off_offer_cost":0,"unknown_cost":0})
        if summary["visible_term_cost"]>kw["cost"]+0.01:
            raise ValueError("Visible search-term cost exceeds keyword cost; check network, scope, duplicates and window")
        rollups.append({"identity":dict(zip(["customer_id","campaign_id","ad_group_id","criterion_id"],key)),"keyword":kw["keyword"],
            **summary,"keyword_cost":kw["cost"],"visible_term_cost_coverage":summary["visible_term_cost"]/kw["cost"] if kw["cost"] else None})
    aliases=profile.get("location_aliases",{})
    def location(value):
        value=str(value).split('/')[-1].upper().strip()
        return str(aliases.get(value,value)).upper()
    coverage_locations={location(v) for v in profile.get("serviceable_locations",[])}
    for row in geo_rows:
        loc=location(row["location_id"])
        namespace_matches=(loc.isdigit() and any(c.isdigit() for c in coverage_locations)) or (len(loc)==2 and loc.isalpha() and any(len(c)==2 and c.isalpha() for c in coverage_locations))
        assessed=row["location_basis"]=="physical_country" and bool(coverage_locations) and namespace_matches and loc not in {"","0","UNKNOWN"}
        supported=loc in coverage_locations if assessed else None
        location_details.append({**row,"normalized_location":loc,"country_eligible":supported,"serviceability_scope":"Country eligibility only; subregional and address-level coverage unverified"})
        if supported is False:
            add("geographic",{"customer_id":profile["customer_id"],"campaign_id":profile["campaign_id"]},
                {"physical_location":loc,"declared_service_coverage":sorted(coverage_locations)},row["cost"],
                "Verify service eligibility, then review location exclusions and presence-versus-interest targeting. If this market is valid, localize availability, currency and messaging instead.","geography")
    target_notes=[{"location_id":r["location_id"],"excluded":truth(r["excluded"]),"positive_geo_target_type":r["positive_geo_target_type"]} for r in target_rows]
    commercial_summary={"status":"not_provided" if not commercial else "unverified", "primary_goal":profile.get('primary_goal'),"target_cpa":profile.get('target_cpa'),"target_roas":profile.get('target_roas'),"verified_goal_count":None,"reported_actual_revenue":None,"cpa":None,"roas":None}
    trusted=[]
    for row in commercial_rows:
        required=["primary","tracking_verified","deduplicated"]
        if all(truth(row.get(k,"")) for k in required) and row.get("outcome")==profile.get("primary_goal") and row.get("attribution_window_days","").isdigit():
            trusted.append(row)
    # Campaign outcomes cannot be divided by an incomplete sum of enabled keyword costs.
    campaign_cost=profile.get("campaign_cost")
    exact_cost=profile.get("full_campaign_cost_verified",False) and campaign_cost is not None and profile.get("campaign_cost_window_start")==baseline["window_start"] and profile.get("campaign_cost_window_end")==baseline["window_end"] and profile.get("currency")==baseline["currency"]
    goal_rows=[r for r in commercial_rows if truth(r.get("primary","")) and r.get("outcome")==profile.get("primary_goal")]
    if trusted and len(trusted)!=len(goal_rows):
        commercial_summary["status"]="partially_verified_goals"
    if trusted and len(trusted)==len(goal_rows):
        windows={r["attribution_window_days"] for r in trusted}
        count=sum(r["conversions"] for r in trusted)
        revenue_rows=[r for r in trusted if r.get("value_type")=="actual_revenue"]
        actual_revenue=sum(r["conversion_value"] for r in revenue_rows) if len(revenue_rows)==len(trusted) else None
        commercial_summary.update(status="verified_counts" if len(windows)==1 else "mixed_attribution_windows",verified_goal_count=count,reported_actual_revenue=actual_revenue)
        if exact_cost and len(windows)==1:
            spend=number(campaign_cost)
            cpa=spend/count if count else None;roas=actual_revenue/spend if actual_revenue is not None and spend else None
            commercial_summary.update(cpa=cpa,roas=roas,campaign_cost=spend)
            enough=count>=CONFIG["minimum_goal_count"]
            commercial_summary["target_assessment"]="eligible" if enough else "insufficient_sample"
            poor=(profile.get("target_cpa") is not None and cpa is not None and cpa>number(profile["target_cpa"])) or (profile.get("target_roas") is not None and roas is not None and roas<number(profile["target_roas"]))
            if poor and enough:
                add("commercial",{"customer_id":profile["customer_id"],"campaign_id":profile["campaign_id"]},commercial_summary.copy(),spend,
                    "Investigate the highest-confidence traffic, geography and page findings against the primary outcome. Above-target CPA or below-target ROAS does not identify a page as the cause.","reviewed")
    audit_context=[]
    for path in audits or []:
        document=json.loads(Path(path).read_text())
        for row in document.get("results",[]):
            ctx=row.get("input_context",{})
            if all(ctx.get(k) for k in ["customer_id","campaign_id","ad_group_id","criterion_id"]) and identity(ctx) in keyword_map:
                kw=keyword_map[identity(ctx)]; score=(row.get("semantic",{}).get("keyword_page") or {}).get("score")
                captured=row.get("captured_at_utc",document.get("created_utc"))
                if not captured or abs((timestamp(captured)-timestamp(kw['captured_at_utc'])).total_seconds())>CONFIG['max_context_audit_days']*86400 or row.get('keyword')!=kw['keyword']:
                    continue
                verified_destination=canonical_url(row['url']) in {canonical_url(u) for u in profile.get('reviewed_audit_urls',[])} and ctx.get('ad_id') in profile.get('reviewed_ad_ids',[])
                audit_context.append({"audit_path":str(path),"url":row["url"],"ad_id":ctx.get('ad_id'),"destination_mapping_verified":verified_destination,"captured_at_utc":row.get("captured_at_utc",document.get("created_utc")),"keyword":row["keyword"],"scores":{k:v.get("score") for k,v in row.get("semantic",{}).items()},"status":row.get("status")})
                if verified_destination and score is not None and score<CONFIG["review_below"] and kw["clicks"]>=CONFIG["minimum_target_clicks"]:
                    add("landing_page",{"keyword_identity":list(identity(ctx)),"url":row["url"]},
                        {"internal_keyword_page_score":score,"audit_at":row.get("captured_at_utc"),"note":"Model hypothesis; review actual search intent and page evidence."},kw["cost"],
                        "Inspect the page's main offer against on-offer searches. Draft a specific H1/offer/CTA test only when the business facts support it.","hypothesis")
    findings.sort(key=lambda f:f["priority_index"],reverse=True)
    for rank,f in enumerate(findings,1):f["rank"]=rank
    report={"version":CONFIG["version"],"snapshot_id":sid,"fixture":bool(profile.get("fixture",False)),"business_context":profile,
        "scope":{"customer_id":profile["customer_id"],"campaign_id":profile["campaign_id"],"currency":baseline["currency"],"window_start":baseline["window_start"],"window_end":baseline["window_end"]},
        "coverage":{"completion_ledger_verified":ledger is not None,"search_terms":term_coverage,"geography":geo_coverage,"targeting":target_coverage,"commercial":commercial_coverage},
        "search_terms":term_details,"keyword_intent_rollups":rollups,"geography":location_details,"target_settings":target_notes,
        "commercial":commercial_summary,"audit_context":audit_context,"ranked_findings":findings,
        "limitations":["Affected-cost figures can overlap; do not sum them or call them recoverable waste.","Rules are user-declared intent hypotheses unless explicitly reviewed with evidence.","Search term visibility is partial; no hidden-term intent or spend is inferred.","Physical-country data are campaign-level; no geographic spend is allocated to a keyword or page.","Conversion value is not assumed to be revenue; optional data can remain unavailable.","Context analysis describes a reporting window; it is not a causal before/after experiment or a Google score prediction."]}
    target=Path(output);target.mkdir(parents=True,exist_ok=True)
    (target/'marketing.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    lines=["# Marketing landing page audit", "", "SYNTHETIC FIXTURE DATA" if report["fixture"] else "User-supplied business context", "",f"Offer: {profile['offer']}",f"Audience: {profile['audience']}",f"Period: {baseline['window_start']} to {baseline['window_end']} · Currency: {baseline['currency']}","", "## Input coverage", "", "| Input | Provided | Accepted rows | Excluded rows |", "|---|---|---|---|"]
    for name,coverage in report['coverage'].items():
        if isinstance(coverage,dict):lines.append(f"| {name} | {coverage['provided']} | {coverage['accepted']} | {coverage['excluded']} |")
    lines += ["",f"Completion ledger verified: {ledger is not None}","", "## Commercial interpretation", "",f"Status: {commercial_summary['status']}",f"Primary goal: {profile.get('primary_goal','Not supplied')}",f"Targets: CPA {profile.get('target_cpa','Not supplied')} / ROAS {profile.get('target_roas','Not supplied')}",""]
    for name,label in [('verified_goal_count','Verified primary outcomes'),('reported_actual_revenue','Reported actual revenue'),('cpa','Cost per primary outcome'),('roas','Revenue / ad spend')]:
        value=commercial_summary.get(name)
        lines.append(f"- {label}: "+(f"{value:.2f}" if value is not None else 'Not established from available evidence'))
    lines += ["", "## Prioritized findings", ""]
    for f in findings:
        lines += [f"### {f['rank']}. {f['diagnosis'].replace('_',' ').title()}","",f"Affected cost: {f['affected_cost']:.2f} {f['currency']} · Evidence weight: {f['confidence']} · Basis: {f['evidence_type']}","","Evidence: "+json.dumps(f['evidence']),"","Action: "+f['recommended_action'],""]
    if not findings:lines += ["No supported mismatch identified from the available inputs. Missing inputs are not a clean bill of health.",""]
    lines += ["## Interpretation limits",""]+["- "+v for v in report['limitations']]
    (target/'marketing.md').write_text('\n'.join(lines)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description="Assess search intent, geography and optional commercial evidence")
    for name in ['keywords','profile','output']:parser.add_argument('--'+name,required=True)
    for name in ['terms','geography','targets','commercial','snapshot-id','runs']:parser.add_argument('--'+name)
    parser.add_argument('--audits',nargs='*',default=[])
    a=parser.parse_args()
    result=analyze_marketing(a.keywords,a.profile,a.output,terms=a.terms,geography=a.geography,targets=a.targets,commercial=a.commercial,audits=a.audits,snapshot_id=a.snapshot_id,runs=a.runs)
    print(json.dumps({'findings':len(result['ranked_findings']),'coverage':result['coverage']}))


if __name__=='__main__':main()
