# v1.3.1
# CONFIG — test assets and isolated synthetic evidence; no live services are called.
from pathlib import Path
SKILL_ROOT = Path(__file__).resolve().parents[1]  # Skill package under test.
SAMPLE_URL = "https://example.com/invoicing"  # Synthetic report URL for URL matching tests.
SYNTHETIC_LOGIT = 3.0  # Injected deterministic output; never represents real inference.

import copy
import csv
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
from audit import DEFAULTS, VERSION, PageParser, canonical_claim, evaluate_query, has_cta, normalize, public_url, recommendations, run_audit, summarize_lighthouse, validate_config


class TestScorer:
    def score(self, query, passages):
        return [SYNTHETIC_LOGIT] * len(passages)


def fixture(url=SAMPLE_URL):
    return {"requestedUrl": url, "finalDisplayedUrl": url, "fetchTime": "2026-12-15T00:00:00Z",
            "configSettings": {"formFactor": "mobile"}, "lighthouseVersion": "synthetic-test",
            "categories": {name: {"score": 0.8} for name in DEFAULTS["technical_weights"]}, "audits": {}}


class AuditTests(unittest.TestCase):
    def setup_input(self, folder, *, report=True):
        html_path = folder / "page.html"
        html_path.write_text((SKILL_ROOT / "samples/aligned.html").read_text())
        if report:
            (folder / "lh.json").write_text(json.dumps(fixture()))
        source = folder / "input.csv"
        with source.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["url", "keyword", "ad_headlines", "ad_descriptions", "html_path", "lighthouse_json"])
            writer.writeheader()
            writer.writerow(dict(url=SAMPLE_URL, keyword="invoicing software for small business",
                ad_headlines="Small Business Invoicing", ad_descriptions="Get a quote", html_path="page.html",
                lighthouse_json="lh.json" if report else ""))
        return source

    def test_complete_internal_aggregate_and_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = self.setup_input(folder)
            report = run_audit(source, folder / "out", offline=True, scorer=TestScorer())
            row = report["results"][0]
            self.assertEqual(row["status"], "complete_internal_audit")
            expected = normalize(SYNTHETIC_LOGIT, DEFAULTS)
            self.assertEqual(row["semantic"]["keyword_page"]["score"], expected)
            w = DEFAULTS["weights"]
            self.assertEqual(row["overall_score"], round(expected*(w["keyword_page"]+w["ad_page"]) + 80*w["technical"], 1))
            self.assertEqual(report["version"], VERSION)
            self.assertIn("invoic", row["semantic"]["keyword_page"]["best_body_evidence"].lower())
            self.assertTrue((folder / "out/report.md").exists())

    def test_missing_components_never_reweighted(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            row = run_audit(self.setup_input(folder, report=False), folder / "out", offline=True,
                scorer=TestScorer(), skip_lighthouse=True)["results"][0]
            self.assertEqual(row["status"], "partial")
            self.assertNotIn("overall_score", row)
            self.assertEqual(row["coverage_weight"], 0.75)

    def test_missing_model_has_no_numeric_relevance(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            with patch("audit.SemanticScorer", side_effect=RuntimeError("unavailable")):
                row = run_audit(self.setup_input(folder), folder / "out", offline=True)["results"][0]
            self.assertFalse(row["semantic"])
            self.assertNotIn("overall_score", row)
            self.assertTrue(any("unavailable" in e for e in row["errors"]))

    def test_claim_absence_is_review_signal(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = self.setup_input(folder)
            source.write_text(source.read_text().replace("Get a quote", "Money-back guarantee"))
            row = run_audit(source, folder / "out", offline=True, scorer=TestScorer())["results"][0]
            self.assertTrue(any(f["issue"] == "Ad claim needs page verification" for f in row["findings"]))

    def test_bad_page_does_not_stop_other_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = self.setup_input(folder)
            source.write_text(source.read_text() + f"{SAMPLE_URL},data,Data,Quote,missing.html,lh.json\n")
            rows = run_audit(source, folder / "out", offline=True, scorer=TestScorer())["results"]
            self.assertEqual(rows[0]["status"], "complete_internal_audit")
            self.assertEqual(rows[1]["status"], "insufficient_evidence")

    def test_lighthouse_url_profile_and_runtime_errors_rejected(self):
        with self.assertRaises(ValueError):
            summarize_lighthouse([fixture("https://example.org")], SAMPLE_URL, DEFAULTS)
        report = fixture()
        report["configSettings"]["formFactor"] = "desktop"
        with self.assertRaises(ValueError):
            summarize_lighthouse([report], SAMPLE_URL, DEFAULTS)
        report = fixture()
        report["runtimeError"] = {"code": "NO_FCP"}
        with self.assertRaises(ValueError):
            summarize_lighthouse([report], SAMPLE_URL, DEFAULTS)

    def test_lighthouse_medians(self):
        reports = [fixture(), fixture(), fixture()]
        reports[0]["categories"]["performance"]["score"] = 0.1
        reports[2]["categories"]["performance"]["score"] = 1
        result = summarize_lighthouse(reports, SAMPLE_URL, DEFAULTS)
        self.assertEqual(result["categories"]["performance"], 80)

    def test_invalid_weights_rejected(self):
        cfg = copy.deepcopy(DEFAULTS)
        cfg["weights"]["technical"] = 0
        with self.assertRaises(ValueError):
            validate_config(cfg)

    def test_normalization_not_probability_and_nonfinite_rejected(self):
        self.assertEqual(normalize(-100, DEFAULTS), 0)
        self.assertEqual(normalize(100, DEFAULTS), 100)
        with self.assertRaises(ValueError):
            normalize(float("nan"), DEFAULTS)

    def test_internal_urls_blocked(self):
        for url in ("file:///etc/passwd", "http://127.0.0.1", "http://169.254.169.254", "http://[::1]"):
            with self.assertRaises(ValueError):
                public_url(url)

    def test_offline_scripts_are_not_page_content(self):
        parser = PageParser()
        parser.feed("<h1>Offer</h1><script>secret text</script><p>Service details</p>")
        self.assertNotIn("secret text", " ".join(parser.parts))
        self.assertIn("Service details", " ".join(parser.parts))

    def test_nested_headline_text_retained(self):
        parser = PageParser()
        parser.feed("<h1>Invoicing <span>for small</span> business</h1>")
        self.assertEqual(" ".join(parser.h1), "Invoicing for small business")

    def test_incomplete_capture_withholds_overall(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            row = run_audit(self.setup_input(folder), folder / "out", {"max_body_chars": 40},
                offline=True, scorer=TestScorer())["results"][0]
            self.assertNotIn("overall_score", row)
            self.assertEqual(row["status"], "partial")

    def test_shared_url_reuses_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = self.setup_input(folder)
            lines = source.read_text().splitlines()
            source.write_text("\n".join(lines + [lines[-1]]) + "\n")
            import audit
            with patch("audit.offline_page", wraps=audit.offline_page) as capture:
                rows = run_audit(source, folder / "out", offline=True, scorer=TestScorer())["results"]
            self.assertEqual(capture.call_count, 1)
            self.assertEqual(rows[1]["page_evidence_dir"], "row-001")


class ScriptedScorer:
    """Returns logits keyed by passage text; unknown text gets a low logit."""
    def __init__(self, table, default=-11.0):
        self.table, self.default = table, default

    def score(self, query, passages):
        return [self.table.get(p, self.default) for p in passages]


class V13Tests(unittest.TestCase):
    def test_empty_hero_not_scored_as_irrelevant(self):
        page = {"h1": [], "title": "", "body": "Invoicing software for small business"}
        result = evaluate_query("invoicing software", page, ["Invoicing software for small business"],
                                ScriptedScorer({"Invoicing software for small business": 9.5}), DEFAULTS)
        self.assertIsNone(result["hero_score"])
        self.assertFalse(result["hero_scored"])
        self.assertEqual(result["score"], result["body_score"])
        self.assertGreater(result["score"], 90)

    def test_empty_hero_flagged_once(self):
        page = {"h1": [], "title": "", "body": "x", "buttons": ["Request a quote"], "url": SAMPLE_URL}
        semantic = {"keyword_page": evaluate_query("q", page, ["x"], ScriptedScorer({"x": 9}), DEFAULTS)}
        row = {"keyword": "q", "ad_headlines": "", "ad_descriptions": ""}
        issues = [f["issue"] for f in recommendations(row, page, semantic, None, DEFAULTS)]
        self.assertEqual(sum("No H1" in i for i in issues), 1)
        self.assertFalse(any("does not match" in i for i in issues))

    def test_wider_anchors_separate_strong_matches(self):
        self.assertLess(normalize(7.0, DEFAULTS), normalize(9.5, DEFAULTS))
        self.assertLess(normalize(9.5, DEFAULTS), 100)
        self.assertGreater(normalize(-10.0, DEFAULTS), 0)

    def test_slogan_h1_reported_as_headline_issue(self):
        page = {"h1": ["Data you can trust"], "title": "", "body": "b", "buttons": ["Contact"]}
        semantic = {"keyword_page": evaluate_query("q", page, ["invoicing feature text"],
                    ScriptedScorer({"invoicing feature text": 8.0, "Data you can trust": -10.5}), DEFAULTS)}
        row = {"keyword": "invoicing software", "ad_headlines": "", "ad_descriptions": ""}
        findings = recommendations(row, page, semantic, None, DEFAULTS)
        h1 = [f for f in findings if "H1 does not reflect" in f["issue"]]
        self.assertEqual(len(h1), 1)
        self.assertEqual(h1[0]["priority"], "medium")
        self.assertFalse(any("Page content does not match" in f["issue"] for f in findings))

    def test_off_topic_body_is_high(self):
        page = {"h1": ["Office ideas"], "title": "", "body": "b", "buttons": ["Contact"]}
        semantic = {"keyword_page": evaluate_query("q", page, ["desks"], ScriptedScorer({}), DEFAULTS)}
        findings = recommendations({"keyword": "q", "ad_headlines": "", "ad_descriptions": ""}, page, semantic, None, DEFAULTS)
        self.assertTrue(any(f["priority"] == "high" and "Page content does not match" in f["issue"] for f in findings))

    def test_late_evidence_flagged(self):
        passages = [f"history {i}" for i in range(9)] + ["invoicing features"]
        page = {"h1": ["Billing tools"], "title": "", "body": "b", "buttons": ["Contact"]}
        semantic = {"keyword_page": evaluate_query("q", page, passages,
                    ScriptedScorer({"invoicing features": 8, "Billing tools": 6}), DEFAULTS)}
        self.assertEqual(semantic["keyword_page"]["best_passage_index"], 9)
        findings = recommendations({"keyword": "q", "ad_headlines": "", "ad_descriptions": ""}, page, semantic, None, DEFAULTS)
        self.assertTrue(any("appears late" in f["issue"] for f in findings))

    def claims(self, ad, body):
        page = {"h1": ["H"], "title": "", "body": body, "buttons": ["Contact"]}
        row = {"keyword": "q", "ad_headlines": ad, "ad_descriptions": ""}
        return [f["evidence"] for f in recommendations(row, page, {}, None, DEFAULTS) if f["issue"] == "Ad claim needs page verification"]

    def test_claim_variants_and_decimals(self):
        found = self.claims("Money-back guarantee. 99.9% uptime. 250K+ users. Results in 30-day trial. 24 hrs", "")
        joined = " | ".join(found).lower()
        for claim in ("guarantee", "99.9%", "250k+", "30-day", "24 hrs"):
            self.assertIn(claim, joined)
        self.assertNotIn("9%", found)

    def test_claim_spelling_variants_match_page(self):
        self.assertEqual(self.claims("30-day refund, guaranteed", "Refunds within 30 days with a guarantee."), [])
        self.assertEqual(canonical_claim("24 Hrs"), canonical_claim("24 hours"))

    def test_duplicate_claims_reported_once(self):
        self.assertEqual(len(self.claims("Free Trial | Start free", "")), 2)  # "free trial" and "free" differ
        self.assertEqual(len(self.claims("Free | free | FREE", "")), 1)

    def test_cta_phrases_whole_words(self):
        self.assertTrue(has_cta(["Talk to us"], DEFAULTS))
        self.assertTrue(has_cta(["Get started today"], DEFAULTS))
        self.assertFalse(has_cta(["Restart"], DEFAULTS))
        self.assertFalse(has_cta(["Read articles"], DEFAULTS))

    def test_partial_nested_config_merges(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = AuditTests().setup_input(folder)
            report = run_audit(source, folder / "out", {"technical_weights": {"performance": 0.65}},
                               offline=True, scorer=TestScorer())
            self.assertEqual(report["config"]["technical_weights"]["accessibility"], 0.2)


if __name__ == "__main__":
    unittest.main()
