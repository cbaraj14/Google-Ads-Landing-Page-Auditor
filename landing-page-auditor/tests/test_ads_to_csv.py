# v1.3.1
# CONFIG — synthetic connector/UI fixtures only; no live Google Ads access.
from pathlib import Path
SKILL_ROOT = Path(__file__).resolve().parents[1]  # Skill package under test.
FIXTURES = SKILL_ROOT / "samples/ads-sources"  # Synthetic connector JSON and UI CSV exports.

import csv
import json
import sys
import tempfile
import unittest
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
from ads_to_csv import convert
from audit import run_audit


class ScorerStub:
    def score(self, query, passages):
        return [5.0] * len(passages)


def read(path):
    with open(path, newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


class AdsToCsvTests(unittest.TestCase):
    def test_connector_json_with_mcp_wrapper(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "in.csv"
            cov = convert(FIXTURES / "connector-keywords.json", FIXTURES / "connector-ads.json", out)
            rows = read(out)
            self.assertEqual(len(rows), 2)  # orphan keyword has no ad; paused ad skipped
            self.assertEqual(rows[0]["ad_headlines"], "Small Business Invoicing | Start Free Trial")
            self.assertEqual(rows[0]["google_quality_score"], "6")
            self.assertEqual(rows[1]["google_quality_score"], "")  # null stays unknown
            self.assertEqual(cov["keywords_without_ads"][0]["keyword"], "orphan keyword")
            self.assertTrue(any("names only" in w for w in cov["warnings"]))
            self.assertTrue(any("Quality Score components" in w for w in cov["warnings"]))
            self.assertTrue(out.with_suffix(".coverage.json").exists())

    def test_ui_export_preamble_totals_ids_components(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "in.csv"
            cov = convert(FIXTURES / "ui-keywords.csv", FIXTURES / "ui-ads.csv", out)
            rows = read(out)
            self.assertEqual([r["keyword"] for r in rows], ["invoicing software for small business", "recurring billing software"])
            self.assertEqual(rows[0]["google_landing_page_experience"], "Below average")
            self.assertEqual(rows[0]["criterion_id"], "31")
            self.assertEqual(rows[1]["google_quality_score"], "")  # "--" is unknown, not zero
            self.assertIn("by ids", rows[0]["mapping_note"])
            self.assertEqual(cov["warnings"], [])

    def test_utf16_tab_export(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for name in ("ui-keywords.csv", "ui-ads.csv"):
                text = (FIXTURES / name).read_text().splitlines()
                rows = text[:2] + [line.replace(",", "\t") for line in text[2:]]
                (folder / name).write_bytes("\n".join(rows).encode("utf-16"))
            convert(folder / "ui-keywords.csv", folder / "ui-ads.csv", folder / "in.csv")
            self.assertEqual(len(read(folder / "in.csv")), 2)

    def test_truncation_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            data = json.loads(json.loads((FIXTURES / "connector-keywords.json").read_text())[0]["text"])
            data["count"] = 200
            (folder / "kw.json").write_text(json.dumps(data))
            cov = convert(folder / "kw.json", FIXTURES / "connector-ads.json", folder / "in.csv")
            self.assertTrue(any("truncated" in w for w in cov["warnings"]))

    def test_output_feeds_audit(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            convert(FIXTURES / "ui-keywords.csv", FIXTURES / "ui-ads.csv", folder / "in.csv")
            rows = read(folder / "in.csv")
            (folder / "page.html").write_text((SKILL_ROOT / "samples/aligned.html").read_text())
            for r in rows:
                r["html_path"] = "page.html"
            with (folder / "in.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            report = run_audit(folder / "in.csv", folder / "out", offline=True, skip_lighthouse=True, scorer=ScorerStub())
            first = report["results"][0]
            self.assertEqual(first["supplied_google_ratings"]["google_landing_page_experience"], "Below average")
            self.assertEqual(first["input_context"]["criterion_id"], "31")


if __name__ == "__main__":
    unittest.main()
