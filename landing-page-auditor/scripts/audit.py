# v1.3.1
# CONFIG — defaults; override audit settings through config.toml or run_audit(config=...).
DEFAULTS = {
    "model": "cross-encoder/ms-marco-MiniLM-L6-v2",  # English query/passage relevance model.
    "model_revision": "",  # Optional Hugging Face commit SHA for repeatability.
    "model_device": "cpu",  # Inference device; CPU is portable.
    "local_models_only": False,  # Disable model downloads after first setup.
    "max_tokens": 512,  # Cross-encoder token budget per pair.
    "chunk_words": 140,  # Maximum page passage length, avoiding model truncation.
    "max_passages": 60,  # Cap body passages; coverage is reported.
    "batch_size": 16,  # Number of pairs scored in one inference batch.
    "semantic_floor": -12.0,  # Heuristic low logit anchor (v1.3: widened from -6 to stop pile-up at 0), not a Google threshold.
    "semantic_ceiling": 10.0,  # Heuristic high logit anchor (v1.3: widened from +6 to stop pile-up at 100), not a probability.
    "review_below": 60.0,  # Internal relevance score triggering an investigation.
    "weights": {"keyword_page": 0.4, "ad_page": 0.35, "technical": 0.25},  # Internal overall weights.
    "technical_weights": {"performance": 0.65, "accessibility": 0.2, "best-practices": 0.15},  # Lab-quality weights.
    "viewport_width": 390,  # Mobile capture viewport width in CSS pixels.
    "browser_executable": "",  # Optional absolute Chrome path; empty uses Playwright Chromium.
    "viewport_height": 844,  # Mobile capture viewport height in CSS pixels.
    "navigation_ms": 45000,  # Browser navigation timeout.
    "render_wait_ms": 1500,  # Extra render time after DOM content loaded.
    "max_body_chars": 200000,  # Limit text stored in each capture.
    "max_rows": 200,  # Maximum rows per batch.
    "form_field_review_above": 6,  # Page-wide field count triggering manual form review.
    "lighthouse_issue_below": 0.9,  # Native audit scores below this value become findings.
    "lighthouse_high_below": 0.5,  # Native audit scores below this value get high priority.
    "hero_weight": 0.5,  # Hero contribution to each semantic component; ignored when the page has no H1 or title.
    "late_evidence_fraction": 0.5,  # Best passage this far down the page gets a "relevant content appears late" flag.
    "lighthouse_timeout": 180,  # Seconds allowed for each Lighthouse process.
    "lighthouse_bin": "node_modules/.bin/lighthouse",  # Relative to skill directory, or absolute path.
    "lighthouse_runs": 3,  # Repeat lab runs; use median category scores.
    "required_page_fields": ["url", "keyword", "ad_headlines", "ad_descriptions"],  # Required CSV columns.
    "google_fields": ["google_landing_page_experience", "google_ad_relevance", "google_expected_ctr", "google_quality_score"],  # Optional user-supplied platform diagnostics, never inferred.
    "context_fields": ["customer_id", "campaign_id", "ad_group_id", "criterion_id", "ad_id", "match_type", "campaign_name", "ad_group_name", "mapping_note", "ad_headlines", "ad_descriptions"],  # Historical join keys and exact input copy.
    "cta_terms": ["quote", "contact", "talk to", "speak to", "call", "chat", "buy", "shop", "order", "sign up",
                  "register", "subscribe", "book", "schedule", "start", "get started", "try", "demo", "request",
                  "apply", "download", "enquire", "inquire", "get in touch", "sample"],  # English CTA phrases, matched as whole words.
    "claim_pattern": (r"\b(?:free(?:\s+(?:trial|sample|quote|demo|shipping|consultation))?|guarantee[ds]?|money.back"
                      r"|same.day|24/7|unlimited|no.credit.card|risk.free"
                      r"|\d+(?:[.,]\d+)?\s*(?:%|x\b|[kmb]\+|\+|-?\s*(?:days?|hours?|hrs?|minutes?|mins?|weeks?|months?|years?)\b))"),  # Claims needing manual verification.
}

VERSION = "1.3.1"  # Skill package version written into audit.json.

import argparse
import copy
import csv
import hashlib
import html
import importlib.metadata
import ipaddress
import json
import math
from pathlib import Path
import re
import shutil
import socket
import statistics
import subprocess
import sys
import time
from urllib.parse import urlparse
from html.parser import HTMLParser


class PageParser(HTMLParser):
    """Visible-text approximation for offline captures; never executes HTML."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.tag = ""
        self.capture_tags = []
        self.parts = []
        self.h1 = []
        self.title = []
        self.buttons = []
        self.links = []
        self.inputs = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden += 1
        self.tag = tag
        if tag in {"h1", "title", "a", "button"}:
            self.capture_tags.append(tag)
        if tag == "input" and attrs.get("type", "text") not in {"hidden", "submit", "button"}:
            self.inputs += 1
        if tag == "a":
            self.links.append(attrs.get("href", ""))

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden = max(0, self.hidden - 1)
        self.tag = ""
        if tag in self.capture_tags:
            self.capture_tags.remove(tag)

    def handle_data(self, data):
        data = " ".join(data.split())
        if self.hidden or not data:
            return
        if "title" in self.capture_tags:
            self.title.append(data)
            return
        self.parts.append(data)
        if "h1" in self.capture_tags:
            self.h1.append(data)
        if any(tag in self.capture_tags for tag in {"button", "a"}):
            self.buttons.append(data)


def public_url(url):
    """Reject obvious internal destinations; browser isolation is still required."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Use a public http(s) URL without embedded credentials")
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Private, loopback or reserved destination blocked")
    return url


def capture_page(url, output_dir, cfg):
    from playwright.sync_api import sync_playwright
    public_url(url)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=cfg["browser_executable"] or None)
        try:
            context = browser.new_context(viewport={"width": cfg["viewport_width"], "height": cfg["viewport_height"]})
            def route_handler(route):
                try:
                    public_url(route.request.url)
                    route.continue_()
                except Exception:
                    route.abort()
            context.route("**/*", route_handler)
            page = context.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=cfg["navigation_ms"])
            page.wait_for_timeout(cfg["render_wait_ms"])
            public_url(page.url)
            if not response or response.status >= 400:
                raise ValueError(f"Page HTTP status: {response.status if response else 'missing'}")
            data = page.evaluate("""() => ({title: document.title,
                h1: [...document.querySelectorAll('h1')].map(e=>e.innerText).filter(Boolean),
                body: document.body.innerText,
                buttons: [...document.querySelectorAll('button,a,input[type=submit]')]
                    .filter(e=>e.getBoundingClientRect().width>0).map(e=>e.innerText||e.value).filter(Boolean),
                links: [...document.querySelectorAll('a[href]')].map(e=>e.href),
                input_count: [...document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),textarea,select')].length,
                horizontal_overflow: document.documentElement.scrollWidth > innerWidth,
                language: document.documentElement.lang || 'unknown'})""")
            data.update({"url": page.url, "source": "playwright-rendered", "http_status": response.status})
            data["capture_truncated"] = len(data["body"]) > cfg["max_body_chars"]
            data["body"] = data["body"][:cfg["max_body_chars"]]
            page.screenshot(path=str(output_dir / "mobile.png"), full_page=True)
            (output_dir / "rendered.html").write_text(page.content(), encoding="utf-8")
            return data
        finally:
            browser.close()


def offline_page(path, url, cfg):
    parser = PageParser()
    parser.feed(Path(path).read_text(encoding="utf-8"))
    return {"url": url, "title": " ".join(parser.title), "h1": parser.h1,
            "body": "\n".join(parser.parts)[:cfg["max_body_chars"]], "buttons": parser.buttons,
            "capture_truncated": len("\n".join(parser.parts)) > cfg["max_body_chars"],
            "links": parser.links, "input_count": parser.inputs,
            "source": "offline-html-approximation", "language": "unknown", "horizontal_overflow": None}


def passages_for(page, cfg):
    words = page["body"].split()
    size = cfg["chunk_words"]
    passages = [" ".join(words[i:i+size]) for i in range(0, len(words), size)]
    return passages[:cfg["max_passages"]], len(passages)


class SemanticScorer:
    def __init__(self, cfg):
        from sentence_transformers import CrossEncoder
        import torch
        self.cfg = cfg
        kwargs = {"device": cfg["model_device"], "max_length": cfg["max_tokens"],
                  "trust_remote_code": False, "local_files_only": cfg["local_models_only"],
                  "activation_fn": torch.nn.Identity()}
        if cfg["model_revision"]:
            kwargs["revision"] = cfg["model_revision"]
        self.model = CrossEncoder(cfg["model"], **kwargs)

    def score(self, query, passages):
        values = self.model.predict([(query, p) for p in passages], batch_size=self.cfg["batch_size"], show_progress_bar=False)
        return [float(v) for v in values]


def normalize(raw, cfg):
    if not math.isfinite(raw):
        raise ValueError("Non-finite model output")
    return round(max(0, min(100, 100 * (raw-cfg["semantic_floor"]) /
                                    (cfg["semantic_ceiling"]-cfg["semantic_floor"]))), 1)


def evaluate_query(query, page, passages, scorer, cfg):
    """Score hero (H1, else title) and strongest body passage. A page with no hero is scored on body only and flagged."""
    if not passages:
        raise ValueError("No body passages to score")
    hero = " ".join(page.get("h1", [])).strip() or str(page.get("title", "")).strip()
    texts = ([hero] if hero else []) + passages
    raw = scorer.score(query, texts)
    if len(raw) != len(texts):
        raise ValueError("Model returned incorrect number of scores")
    offset = 1 if hero else 0
    best = max(range(offset, len(texts)), key=lambda i: raw[i])
    body_score = normalize(raw[best], cfg)
    hero_score = normalize(raw[0], cfg) if hero else None
    score = body_score if hero_score is None else round(cfg["hero_weight"]*hero_score+(1-cfg["hero_weight"])*body_score, 1)
    return {"score": score, "hero_score": hero_score, "body_score": body_score, "hero_scored": bool(hero),
            "hero_raw": raw[0] if hero else None, "body_raw": raw[best], "hero_evidence": hero,
            "best_body_evidence": texts[best], "best_passage_index": best - offset,
            "passages_scored": len(passages), "query": query}


def lighthouse(url, output_dir, cfg):
    public_url(url)
    binary = Path(cfg["lighthouse_bin"])
    if not binary.is_absolute():
        binary = Path(__file__).resolve().parents[1] / binary
    if not binary.exists():
        resolved = shutil.which(cfg["lighthouse_bin"])
        if not resolved:
            raise FileNotFoundError("Lighthouse missing; run npm install in the skill folder")
        binary = Path(resolved)
    reports = []
    for i in range(cfg["lighthouse_runs"]):
        target = output_dir / f"lighthouse-mobile-{i+1}.json"
        proc = subprocess.run([str(binary), url, "--quiet", "--chrome-flags=--headless",
            "--only-categories=performance,accessibility,best-practices,seo",
            "--output=json", f"--output-path={target}"], capture_output=True, text=True,
            timeout=cfg["lighthouse_timeout"], check=False)
        if proc.returncode != 0:
            raise RuntimeError("Lighthouse failed: " + proc.stderr[-1000:])
        reports.append(json.loads(target.read_text(encoding="utf-8")))
    return summarize_lighthouse(reports, url, cfg)


def summarize_lighthouse(reports, expected_url, cfg):
    for report in reports:
        if report.get("runtimeError"):
            raise ValueError("Lighthouse runtime error: " + str(report["runtimeError"]))
        if report.get("requestedUrl", "").rstrip("/") != expected_url.rstrip("/"):
            raise ValueError("Lighthouse report requested URL does not match input")
        if report.get("configSettings", {}).get("formFactor") != "mobile":
            raise ValueError("A mobile Lighthouse report is required")
    scores = {}
    for name in cfg["technical_weights"]:
        values = [r.get("categories", {}).get(name, {}).get("score") for r in reports]
        if any(not isinstance(v, (float, int)) or not 0 <= v <= 1 for v in values):
            raise ValueError(f"Lighthouse category unavailable: {name}")
        scores[name] = round(statistics.median(values)*100, 1)
    issues = []
    for key, audit in reports[0].get("audits", {}).items():
        value = audit.get("score")
        if isinstance(value, (int, float)) and value < cfg["lighthouse_issue_below"] and audit.get("scoreDisplayMode") not in {"manual", "notApplicable"}:
            issues.append({"id": key, "title": audit.get("title", key), "description": audit.get("description", ""),
                           "score": value, "display_value": audit.get("displayValue", ""),
                           "details": audit.get("details", {})})
    return {"score": round(sum(scores[k]*v for k, v in cfg["technical_weights"].items()), 1),
            "categories": scores, "issues": issues, "runs": len(reports),
            "version": reports[0].get("lighthouseVersion"), "measured_at": reports[0].get("fetchTime"),
            "final_url": reports[0].get("finalDisplayedUrl", reports[0].get("finalUrl")),
            "note": "Lab scores; not field INP, Google Ads ratings or Google scoring weights."}


def finding(priority, issue, evidence, action, kind="observation"):
    return dict(priority=priority, issue=issue, evidence=evidence, action=action, kind=kind)


def canonical_claim(text):
    """Normalize spelling variants so '30-day', '30 days' and '30 Days' compare equal."""
    text = text.casefold().replace("\u2011", "-")
    text = re.sub(r"(\d)\s*-\s*(?=[a-z])", r"\1 ", text)
    text = re.sub(r"\bhrs?\b", "hour", text)
    text = re.sub(r"\bmins?\b", "minute", text)
    text = re.sub(r"\bguarantee[ds]?\b", "guarantee", text)
    text = re.sub(r"\b(day|hour|minute|week|month|year)s\b", r"\1", text)
    text = re.sub(r"(\d),(\d{3})", r"\1\2", text)
    return re.sub(r"[\s\-]+", " ", text).strip()


def has_cta(buttons, cfg):
    text = " ".join(buttons).casefold()
    return any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text) for term in cfg["cta_terms"])


def recommendations(row, page, semantic, technical, cfg):
    items = []
    for key, result in semantic.items():
        label = key.replace("_", " ")
        evidence = {"query": result["query"], "headline": result["hero_evidence"], "body": result["best_body_evidence"],
                    "hero_score": result.get("hero_score"), "body_score": result.get("body_score")}
        if result["body_score"] < cfg["review_below"]:
            items.append(finding("high", f"Page content does not match the {label} query", evidence,
                f"No passage on the page answers '{result['query'][:120]}'. Check whether this is the right destination; "
                f"if it is, add an opening section that names the actual service/product, audience and delivery details "
                "for that intent. Verify every proposed claim.", "model-inference"))
        elif result.get("hero_score") is not None and result["hero_score"] < cfg["review_below"]:
            items.append(finding("medium", f"H1 does not reflect the {label} query (body content does)", evidence,
                f"The body already covers this intent, so this is a headline fix, not a page rebuild. Test an H1 that "
                f"names the offer behind '{row['keyword']}' while keeping the brand line elsewhere.", "model-inference"))
        if (result["body_score"] >= cfg["review_below"] and result.get("passages_scored", 1) > 1
                and result.get("best_passage_index", 0) / result["passages_scored"] >= cfg["late_evidence_fraction"]):
            items.append(finding("low", f"Best match for the {label} query appears late on the page",
                {"passage": result["best_passage_index"] + 1, "of": result["passages_scored"], "text": result["best_body_evidence"]},
                "Move this content, or a summary of it, near the top. Check the screenshot: offline HTML cannot show the fold.", "heuristic"))
    if not (page.get("h1") or str(page.get("title", "")).strip()):
        items.append(finding("medium", "No H1 or title captured; relevance scored on body text only", page.get("url", ""),
            f"Add a clear primary heading describing the actual offer for '{row['keyword']}'."))
    elif not page.get("h1"):
        items.append(finding("medium", "No H1 captured", page.get("title", ""),
            f"Add a clear primary heading describing the actual offer for '{row['keyword']}'."))
    ad = row["ad_headlines"] + " " + row["ad_descriptions"]
    body = canonical_claim(page["body"])
    seen = set()
    for match in re.finditer(cfg["claim_pattern"], ad, re.I):
        claim = match.group(0)
        key = canonical_claim(claim)
        if key in seen:
            continue
        seen.add(key)
        if key not in body:
            items.append(finding("high", "Ad claim needs page verification", claim,
                f"Verify '{claim}' is true. If true, explain it and its conditions next to the page offer; "
                "otherwise revise the ad. Literal absence is a review signal, not proof of a broken promise.", "heuristic"))
    if not has_cta(page.get("buttons", []), cfg):
        items.append(finding("medium", "No recognized English CTA captured", page.get("buttons", []),
            "Inspect the screenshot and choose one clear next step, such as 'Request a quote', if appropriate.", "heuristic"))
    if page.get("input_count", 0) > cfg["form_field_review_above"]:
        items.append(finding("medium", "Many form fields on page", page["input_count"],
            "Inspect individual forms. Remove nonessential required fields from the initial enquiry; retain qualification fields that improve lead quality.", "heuristic"))
    if page.get("horizontal_overflow"):
        items.append(finding("high", "Horizontal overflow at mobile viewport", cfg["viewport_width"],
            "Identify the overflowing element; constrain widths and retest at this viewport."))
    for audit in (technical or {}).get("issues", []):
        items.append(finding("high" if audit["score"] < cfg["lighthouse_high_below"] else "medium", audit["title"], audit,
            "Use the named audit's affected elements/resources in the raw Lighthouse JSON. " + audit["description"], "lighthouse"))
    return items


def validate_config(cfg):
    for key in ("weights", "technical_weights"):
        if not cfg[key] or any(v < 0 for v in cfg[key].values()) or not math.isclose(sum(cfg[key].values()), 1):
            raise ValueError(f"{key} must be nonnegative and sum to 1")
    if set(cfg["weights"]) != {"keyword_page", "ad_page", "technical"}:
        raise ValueError("weights must contain keyword_page, ad_page and technical")
    if not 0 <= cfg["late_evidence_fraction"] <= 1:
        raise ValueError("late_evidence_fraction must be between 0 and 1")
    if cfg["semantic_ceiling"] <= cfg["semantic_floor"]:
        raise ValueError("semantic_ceiling must exceed semantic_floor")
    if not 0 <= cfg["hero_weight"] <= 1:
        raise ValueError("hero_weight must be between 0 and 1")
    for key in ("chunk_words", "max_passages", "batch_size", "max_rows", "lighthouse_runs"):
        if cfg[key] < 1:
            raise ValueError(f"{key} must be positive")


def markdown_report(report):
    lines = ["# Landing page audit", "", "Internal heuristic scores; not Google Quality Score or a prediction of Google's rating.", ""]
    for item in report["results"]:
        lines += [f"## {item['id']}", f"URL: {item['url']}", f"Keyword: {item['keyword']}",
                  f"Status: {item['status']}", f"Overall: {item.get('overall_score', 'unscored')}", ""]
        for key, value in item.get("semantic", {}).items():
            hero = "not scored (no H1/title)" if value.get("hero_score") is None else f"{value['hero_score']}/100"
            lines += [f"- {key}: {value['score']}/100 (H1 {hero}; body {value.get('body_score')}/100, "
                      f"passage {value.get('best_passage_index', 0) + 1} of {value.get('passages_scored', '?')})",
                      f"  - Headline evidence: {value['hero_evidence'] or '(none)'}",
                      f"  - Body evidence: {value['best_body_evidence']}"]
        if item.get("technical"):
            lines += [f"- Technical: {item['technical']['score']}/100 ({item['technical']['runs']} lab run(s))"]
        lines += ["", "### Issues and recommended changes", ""]
        for f in item.get("findings", []):
            lines += [f"- **{f['priority']}: {f['issue']}** ({f['kind']})",
                      "  - Evidence: " + json.dumps(f["evidence"], ensure_ascii=False), "  - Action: " + f["action"]]
        lines += ["", "Errors / missing evidence: " + "; ".join(item.get("errors", [])), ""]
    return "\n".join(lines)


def run_audit(input_csv, output_dir, config=None, *, offline=False, skip_semantic=False,
              skip_lighthouse=False, scorer=None):
    """Notebook-compatible entry point. Relative capture/report paths resolve beside CSV."""
    cfg = copy.deepcopy(DEFAULTS)
    for key, value in (config or {}).items():
        if isinstance(value, dict) and isinstance(cfg.get(key), dict):
            cfg[key] = {**cfg[key], **value}  # Partial [weights] overrides keep unspecified defaults.
        else:
            cfg[key] = value
    validate_config(cfg)
    source = Path(input_csv).resolve()
    out = Path(output_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(line for line in stream if not line.startswith("#"))
        if not set(cfg["required_page_fields"]).issubset(reader.fieldnames or []):
            raise ValueError("Missing required CSV columns: " + ", ".join(cfg["required_page_fields"]))
        rows = list(reader)
    if len(rows) > cfg["max_rows"]:
        raise ValueError("Input exceeds max_rows")
    model_error = None
    if not skip_semantic and scorer is None:
        try:
            scorer = SemanticScorer(cfg)
        except Exception as exc:
            model_error = f"Semantic model unavailable: {type(exc).__name__}: {exc}"
    results = []
    page_cache = {}
    technical_cache = {}
    for i, row in enumerate(rows, 1):
        ident = f"row-{i:03d}"
        folder = out / ident
        folder.mkdir(exist_ok=True)
        item = {"id": ident, "url": row.get("url", ""), "keyword": row.get("keyword", ""),
                "status": "insufficient_evidence", "semantic": {}, "technical": None, "errors": [], "findings": []}
        item["supplied_google_ratings"] = {k: row[k] for k in cfg["google_fields"] if row.get(k)}
        item["input_context"] = {k: row[k] for k in cfg["context_fields"] if row.get(k)}
        results.append(item)
        try:
            if any(not str(row.get(k, "")).strip() for k in cfg["required_page_fields"]):
                raise ValueError("Required input value is empty")
            page_key = (row["url"], row.get("html_path", ""), offline)
            if page_key in page_cache:
                page, evidence_folder = page_cache[page_key]
            elif offline:
                if not row.get("html_path"):
                    raise ValueError("offline mode requires html_path")
                page = offline_page(source.parent / row["html_path"], row["url"], cfg)
                evidence_folder = folder
                page_cache[page_key] = (page, evidence_folder)
            else:
                page = capture_page(row["url"], folder, cfg)
                evidence_folder = folder
                page_cache[page_key] = (page, evidence_folder)
            if not page["body"].strip():
                raise ValueError("No page content captured")
            if "captured_at_utc" not in page:
                page["captured_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            item["captured_at_utc"] = page["captured_at_utc"]
            (folder / "page.json").write_text(json.dumps(page, indent=2, ensure_ascii=False), encoding="utf-8")
            item["page_source"] = page["source"]
            item["page_evidence_dir"] = evidence_folder.name
            if page.get("capture_truncated"):
                item["errors"].append("Captured text exceeded max_body_chars; content coverage incomplete")
            item["page_sha256"] = hashlib.sha256(page["body"].encode()).hexdigest()
            passages, total = passages_for(page, cfg)
            item["passage_coverage"] = {"used": len(passages), "available": total}
            if total > len(passages):
                item["errors"].append("Page passage cap reached; content coverage incomplete")
            if scorer and not skip_semantic:
                try:
                    for key, query in {"keyword_page": row["keyword"],
                        "ad_page": row["ad_headlines"] + " " + row["ad_descriptions"]}.items():
                        item["semantic"][key] = evaluate_query(query, page, passages, scorer, cfg)
                except Exception as exc:
                    item["errors"].append(f"Semantic scoring failed: {exc}")
            else:
                item["errors"].append(model_error or "Semantic scoring explicitly skipped")
            if not skip_lighthouse:
                try:
                    imported = row.get("lighthouse_json", "").strip()
                    technical_key = (row["url"], imported)
                    if technical_key in technical_cache:
                        item["technical"] = technical_cache[technical_key]
                    elif imported:
                        report = json.loads((source.parent / imported).read_text(encoding="utf-8"))
                        item["technical"] = summarize_lighthouse([report], row["url"], cfg)
                        item["technical"]["source"] = "imported-report; verify freshness manually"
                    elif offline:
                        raise ValueError("Offline mode needs lighthouse_json or --skip-lighthouse")
                    else:
                        item["technical"] = lighthouse(row["url"], evidence_folder, cfg)
                    technical_cache[technical_key] = item["technical"]
                except Exception as exc:
                    item["errors"].append(f"Technical evidence unavailable: {type(exc).__name__}: {exc}")
            else:
                item["errors"].append("Lighthouse explicitly skipped")
            components = {k: v["score"] for k, v in item["semantic"].items()}
            if item["technical"]:
                components["technical"] = item["technical"]["score"]
            item["coverage_weight"] = round(sum(cfg["weights"].get(k, 0) for k in components), 3)
            if set(components) == set(cfg["weights"]) and not item["errors"]:
                item["overall_score"] = round(sum(components[k]*w for k, w in cfg["weights"].items()), 1)
                item["status"] = "complete_internal_audit"
            elif components:
                item["status"] = "partial"
            item["findings"] = recommendations(row, page, item["semantic"], item["technical"], cfg)
        except Exception as exc:
            item["errors"].append(f"Page/input failure: {type(exc).__name__}: {exc}")
    versions = {}
    for package in ("sentence-transformers", "torch", "playwright"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    report = {"version": VERSION, "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "score_type": "uncalibrated_internal_audit", "config": cfg, "dependencies": versions, "results": results}
    (out / "audit.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    (out / "report.md").write_text(markdown_report(report), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="Audit keyword/ad/landing page alignment; internal scores only")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--config")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--skip-semantic", action="store_true")
    parser.add_argument("--skip-lighthouse", action="store_true")
    args = parser.parse_args()
    cfg = None
    if args.config:
        try:
            import tomllib
        except ModuleNotFoundError:  # Python 3.10 and older.
            try:
                import tomli as tomllib
            except ModuleNotFoundError:
                sys.exit("Reading config.toml needs Python 3.11+ or `pip install tomli`.")
        with open(args.config, "rb") as stream:
            cfg = tomllib.load(stream)
    report = run_audit(args.input, args.output, cfg, offline=args.offline,
                       skip_semantic=args.skip_semantic, skip_lighthouse=args.skip_lighthouse)
    print(json.dumps({"output": str(Path(args.output).resolve()), "statuses": [r["status"] for r in report["results"]]}))
    return 0 if report["results"] and all(r["status"] == "complete_internal_audit" for r in report["results"]) else 2


if __name__ == "__main__":
    sys.exit(main())
