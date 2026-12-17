# v1.3.1
# CONFIG — collector-compatible synthetic fixtures; no live account connection.
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]  # Skill folder.
FIXTURES = ROOT / "samples/history"  # Dated fixture snapshots and audits.

import csv
import json
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(ROOT / "scripts"))
from history import compare_history, prepare_inputs, canonical_url


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        for source in FIXTURES.iterdir():
            if source.is_file():
                shutil.copyfile(source, self.base/source.name)

    def compare(self, **kwargs):
        return compare_history(self.base/'keywords.csv',self.base/'ads.csv',self.base/'runs.csv',
            sorted(self.base.glob('audit-*.json')),self.base/'out',**kwargs)

    def edit_csv(self, name, change):
        path = self.base/name
        with path.open() as stream:
            reader = csv.DictReader(line for line in stream if not line.startswith('#'))
            rows = list(reader); fields = reader.fieldnames
        change(rows)
        with path.open('w', newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(rows)

    def edit_audit(self, name, change):
        path=self.base/name; document=json.loads(path.read_text());change(document);path.write_text(json.dumps(document))

    def test_actual_buckets_and_internal_trends_are_separate(self):
        report=self.compare()
        self.assertEqual(report['coverage']['matched'],3)
        self.assertEqual(report['keyword_trends'][-1]['delta_quality_score'],2)
        self.assertEqual(report['keyword_trends'][-1]['component_direction']['landing_page_experience'],'improved')
        self.assertEqual(report['comparisons'][-1]['delta_internal']['keyword_page'],15)
        self.assertTrue(report['comparisons'][-1]['fixture'])

    def test_prepare_keeps_ids_copy_and_query_parameters(self):
        result=prepare_inputs(self.base/'keywords.csv',self.base/'ads.csv',self.base/'runs.csv',self.base/'input.csv')
        self.assertEqual(result['candidate_rows'],1)
        text=(self.base/'input.csv').read_text()
        self.assertIn('?plan=starter',text);self.assertIn('400',text)

    def test_future_audits_not_backfilled(self):
        self.edit_audit('audit-01.json',lambda d: d['results'][0].update(captured_at_utc='2026-12-02T11:00:00Z'))
        self.assertEqual(self.compare()['comparisons'][0]['status'],'no_preceding_matching_audit')

    def test_stale_audit_rejected(self):
        self.assertEqual(self.compare(max_age_days=0)['coverage']['matched'],0)

    def test_changed_ad_copy_not_matched(self):
        self.edit_audit('audit-01.json',lambda d: d['results'][0]['input_context'].update(ad_headlines='Different offer'))
        self.assertEqual(self.compare()['comparisons'][0]['status'],'no_preceding_matching_audit')

    def test_wrong_account_not_matched_by_keyword_text(self):
        for name in ['audit-01.json','audit-08.json','audit-15.json']:
            self.edit_audit(name,lambda d: d['results'][0]['input_context'].update(customer_id='9999999999'))
        self.assertEqual(self.compare()['coverage']['matched'],0)

    def test_unknown_buckets_and_zero_qs_remain_unknown(self):
        self.edit_csv('keywords.csv',lambda rows: rows[0].update(quality_score='0',landing_page_experience='UNKNOWN'))
        report=self.compare()
        self.assertIsNone(report['keyword_trends'][0]['google']['quality_score'])
        self.assertIsNone(report['keyword_trends'][1]['component_direction']['landing_page_experience'])

    def test_zero_conversions_produces_no_cpa(self):
        self.edit_csv('keywords.csv',lambda rows: rows[0].update(conversions='0'))
        self.assertIsNone(self.compare()['keyword_trends'][0]['performance']['cpa'])

    def test_changed_scoring_config_withholds_internal_delta(self):
        self.edit_audit('audit-15.json',lambda d: d['config'].update(model='different-fixture-model'))
        self.assertIsNone(self.compare()['comparisons'][-1]['delta_internal'])

    def test_overlapping_rolling_windows_not_summed(self):
        report=self.compare()
        self.assertTrue(report['keyword_trends'][-1]['overlapping_windows'])
        self.assertEqual(report['keyword_trends'][-1]['performance']['cost'],100)
        self.assertNotIn('total_cost',report)

    def test_changed_window_length_withholds_performance_delta(self):
        self.edit_csv('keywords.csv',lambda rows: rows[-1].update(window_start='2026-12-01'))
        self.assertIsNone(self.compare()['keyword_trends'][-1]['performance_delta'])

    def test_missing_export_rows_fail_closed(self):
        self.edit_csv('runs.csv',lambda rows: rows[0].update(keyword_rows='2'))
        with self.assertRaises(ValueError): self.compare()

    def test_conflicting_duplicate_fails(self):
        self.edit_csv('keywords.csv',lambda rows: rows.append({**rows[0],'quality_score':'10'}))
        with self.assertRaises(ValueError): self.compare()

    def test_orphan_rows_ignored(self):
        self.edit_csv('runs.csv',lambda rows: rows.pop(0))
        report=self.compare()
        self.assertEqual(report['coverage']['ignored_orphan_rows'],2)
        self.assertEqual(report['coverage']['keyword_snapshots'],2)

    def test_url_query_differences_are_not_collapsed(self):
        self.assertNotEqual(canonical_url('https://example.com/?plan=a'),canonical_url('https://example.com/?plan=b'))

    def test_prepared_ids_survive_audit_runner(self):
        from audit import run_audit
        prepare_inputs(self.base/'keywords.csv',self.base/'ads.csv',self.base/'runs.csv',self.base/'input.csv')
        source=self.base/'input.csv'
        with source.open() as stream:
            reader=csv.DictReader(line for line in stream if not line.startswith('#'));rows=list(reader);fields=reader.fieldnames
        shutil.copyfile(ROOT/'samples/aligned.html',self.base/'page.html')
        rows[0]['html_path']='page.html'
        with source.open('w',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=fields+['html_path']);writer.writeheader();writer.writerows(rows)
        report=run_audit(source,self.base/'audit',offline=True,skip_semantic=True,skip_lighthouse=True)
        row=report['results'][0]
        self.assertEqual(row['input_context']['criterion_id'],'300')
        self.assertEqual(row['input_context']['ad_id'],'400')
        self.assertIn('captured_at_utc',row)
        self.assertIn('Invoicing Software',row['input_context']['ad_headlines'])


if __name__ == '__main__':
    unittest.main()
