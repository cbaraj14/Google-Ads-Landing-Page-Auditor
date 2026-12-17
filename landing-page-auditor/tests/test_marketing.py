# v1.3.1
# CONFIG — synthetic business context and exact-window Google-shaped CSVs.
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]  # Package location.
FIXTURES=ROOT/'samples/marketing'  # Marketing fixtures.

import csv
import json
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0,str(ROOT/'scripts'))
from marketing import analyze_marketing, classify_term


class MarketingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        for source in FIXTURES.iterdir():
            if source.is_file():shutil.copyfile(source,self.base/source.name)

    def run_report(self, **overrides):
        options=dict(terms=self.base/'search-terms.csv',geography=self.base/'geography.csv',targets=self.base/'targets.csv',commercial=self.base/'commercial.csv')
        options.update(overrides)
        return analyze_marketing(ROOT/'samples/history/keywords.csv',self.base/'business.toml',self.base/'out',**options)

    def edit(self,name,operation):
        path=self.base/name
        with path.open() as f:
            reader=csv.DictReader(l for l in f if not l.startswith('#'));rows=list(reader);fields=reader.fieldnames
        operation(rows)
        with path.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)

    def test_four_diagnosis_types_and_commercial_context(self):
        r=self.run_report()
        self.assertEqual({f['diagnosis'] for f in r['ranked_findings']},{'traffic','ad_message','landing_page','geographic','commercial'})
        self.assertEqual(r['commercial']['verified_goal_count'],7)
        self.assertAlmostEqual(r['commercial']['cpa'],100/7)

    def test_assigned_values_never_labelled_revenue(self):
        r=self.run_report();self.assertIsNone(r['commercial']['reported_actual_revenue']);self.assertIsNone(r['commercial']['roas'])

    def test_missing_optional_commercial_keeps_relevance(self):
        r=self.run_report(commercial=None)
        self.assertEqual(r['commercial']['status'],'not_provided')
        self.assertTrue(any(f['diagnosis']=='traffic' for f in r['ranked_findings']))

    def test_hidden_terms_not_extrapolated_to_waste(self):
        r=self.run_report();summary=r['keyword_intent_rollups'][0]
        self.assertEqual(summary['visible_term_cost_coverage'],0.8)
        self.assertEqual(summary['off_offer_cost'],20)
        self.assertEqual(summary['unknown_cost'],10)

    def test_interest_location_not_treated_as_physical(self):
        self.edit('geography.csv',lambda rows:rows[1].update(location_basis='location_of_interest'))
        self.assertFalse(any(f['diagnosis']=='geographic' for f in self.run_report()['ranked_findings']))

    def test_service_coverage_unknown_does_not_invent_geo_problem(self):
        p=self.base/'business.toml';p.write_text(p.read_text().replace('serviceable_locations = ["US", "GB"]','serviceable_locations = []'))
        self.assertFalse(any(f['diagnosis']=='geographic' for f in self.run_report()['ranked_findings']))

    def test_secondary_conversions_not_counted_as_primary_goal(self):
        self.edit('commercial.csv',lambda rows:rows[1].update(conversions='10000'))
        self.assertEqual(self.run_report()['commercial']['verified_goal_count'],7)

    def test_unverified_outcomes_withhold_cpa(self):
        self.edit('commercial.csv',lambda rows:rows[0].update(tracking_verified='false'))
        self.assertIsNone(self.run_report()['commercial']['cpa'])

    def test_low_goal_count_withholds_target_conclusion(self):
        self.edit('commercial.csv',lambda rows:rows[0].update(conversions='1'))
        r=self.run_report();self.assertEqual(r['commercial']['target_assessment'],'insufficient_sample')
        self.assertFalse(any(f['diagnosis']=='commercial' for f in r['ranked_findings']))

    def test_window_mismatch_rejected(self):
        self.edit('search-terms.csv',lambda rows:rows[0].update(window_start='2026-01-01'))
        with self.assertRaises(ValueError):self.run_report()

    def test_cross_account_rows_excluded(self):
        self.edit('search-terms.csv',lambda rows:rows[1].update(customer_id='999'))
        r=self.run_report();self.assertEqual(r['coverage']['search_terms']['excluded'],1)
        self.assertFalse(any(f['diagnosis']=='traffic' for f in r['ranked_findings']))

    def test_terms_cannot_exceed_keyword_spend(self):
        self.edit('search-terms.csv',lambda rows:rows[0].update(cost='1000'))
        with self.assertRaises(ValueError):self.run_report()

    def test_priority_uses_cost_and_confidence(self):
        rows=self.run_report()['ranked_findings'];self.assertEqual(rows[0]['diagnosis'],'geographic')
        self.assertEqual(rows[0]['affected_cost'],30)

    def test_partial_word_does_not_trigger_rule(self):
        label,_,_=classify_term({'search_term':'capital requirements'},{'off_offer_phrases':['api']})
        self.assertEqual(label,'unknown')

    def test_mixed_intent_requires_review(self):
        label,_,_=classify_term({'search_term':'invoicing software api'},{'on_offer_phrases':['invoicing software'],'off_offer_phrases':['api']})
        self.assertEqual(label,'mixed')

    def test_ledger_checks_context_export_counts(self):
        path=self.base/'runs.csv'
        with path.open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=['snapshot_id','customer_id','status','search_term_rows','geo_rows','target_rows','commercial_rows'])
            writer.writeheader();writer.writerow(dict(snapshot_id='fixture-15',customer_id='1234567890',status='complete',search_term_rows=99,geo_rows=2,target_rows=1,commercial_rows=2))
        with self.assertRaises(ValueError):self.run_report(runs=path)

    def test_actual_revenue_allows_roas_with_verified_cost(self):
        self.edit('commercial.csv',lambda rows:rows[0].update(value_type='actual_revenue'))
        r=self.run_report();self.assertEqual(r['commercial']['reported_actual_revenue'],700)
        self.assertEqual(r['commercial']['roas'],7)

    def test_unverified_campaign_cost_withholds_ratios(self):
        p=self.base/'business.toml';p.write_text(p.read_text().replace('full_campaign_cost_verified = true','full_campaign_cost_verified = false'))
        self.assertIsNone(self.run_report()['commercial']['cpa'])

    def test_one_unverified_primary_goal_blocks_total(self):
        self.edit('commercial.csv',lambda rows:rows[1].update(primary='true',outcome='qualified_lead',tracking_verified='false'))
        r=self.run_report();self.assertEqual(r['commercial']['status'],'partially_verified_goals')
        self.assertIsNone(r['commercial']['cpa'])

    def test_context_currency_mismatch_rejected(self):
        self.edit('geography.csv',lambda rows:rows[0].update(currency='GBP'))
        with self.assertRaises(ValueError):self.run_report()

    def test_unmapped_country_id_not_assumed_unsupported(self):
        p=self.base/'business.toml';p.write_text(p.read_text().replace('"2356" = "IN"','"9999" = "IN"'))
        r=self.run_report()
        self.assertIsNone(r['geography'][1]['country_eligible'])
        self.assertFalse(any(f['diagnosis']=='geographic' for f in r['ranked_findings']))


if __name__=='__main__':unittest.main()
