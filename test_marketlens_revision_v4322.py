"""V4.32.2 offline quality tests. Mutations only inside temporary copies."""
import copy
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import audit_marketlens_v4171 as audit
import marketlens_revision_audit as rev
from generate_marketlens_check_status import SOURCE_FOR_FILE
ROOT=Path(__file__).resolve().parent
TODAY=dt.datetime.now(audit.KST).date()

class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.data=self.root/'data';shutil.copytree(ROOT/'data',self.data)
        self.baseline=ROOT/'data'
    def get(self,n):return json.loads((self.data/n).read_text())
    def put(self,n,d):(self.data/n).write_text(json.dumps(d))
    def mutate(self,n,fn):d=self.get(n);fn(d);self.put(n,d)
    def one(self,n,prior=True):return audit.check_file(self.data/n,TODAY,7,self.baseline if prior else None)
    def report(self,env=None,require=True,today=TODAY):
        rs=[audit.check_file(self.data/n,today,7,self.baseline) for n in sorted(rev.REGISTERED)];audit.check_us_curve_group(self.data,rs)
        with patch.dict(os.environ,env or {},clear=True):return rev.report_for(self.data,self.baseline,rs,require)
    def change_sofr(self):self.mutate('sofr.json',lambda d:d['points'][10].update(value=9.99))
    def store(self,r,run='1',attempt='1'):return rev.persist_accepted(r,self.data,self.baseline,self.root/'history',run,attempt)
    def test_01_registry(self):self.assertEqual(rev.REGISTERED,set(audit.STRICT_IDENTITIES));self.assertEqual(rev.REGISTERED,set(SOURCE_FOR_FILE));self.assertEqual(len(rev.REGISTERED),31)
    def test_02_unchanged(self):
        r=self.report();self.assertTrue(r['candidate_accepted']);self.assertIsNone(self.store(r));self.assertFalse((self.root/'history').exists())
    def test_03_revision_exact(self):
        old=self.get('sofr.json')['points'][10];self.change_sofr();r=self.report({'ML_SOURCE_SOFR':'success'});self.assertTrue(r['candidate_accepted']);c=r['files']['sofr.json']['change'];self.assertEqual(c['revisions'],[dict(date=old['date'],representation='points',field='value',kind='revision',old=old['value'],new=9.99)])
        p=self.store(r);self.assertEqual(set(json.loads(p.read_text())['files']),{'sofr.json'})
    def test_04_no_overwrite(self):
        self.change_sofr();r=self.report({'ML_SOURCE_SOFR':'success'});p=self.store(r);before=p.read_bytes()
        with self.assertRaises(FileExistsError):self.store(r)
        self.assertEqual(p.read_bytes(),before)
    def test_05_format_only(self):
        old=self.get('bok_rate.json');new=copy.deepcopy(old);new['points'][0]['value']=int(old['points'][0]['value']);self.assertFalse(rev.changed(rev.compare('bok_rate.json',old,new)))
    def test_06_collector_failure(self):
        self.change_sofr();r=self.report({'ML_SOURCE_SOFR':'failure'});self.assertFalse(r['candidate_accepted']);self.assertIsNone(self.store(r));self.assertEqual(len(r['files']['sofr.json']['change']['revisions']),1)
    def test_07_unknown_collector(self):self.change_sofr();self.assertFalse(self.report()['candidate_accepted'])
    def test_08_delete(self):
        self.mutate('sofr.json',lambda d:d['points'].pop(10));r=self.report({'ML_SOURCE_SOFR':'success'});self.assertFalse(r['candidate_accepted']);self.assertEqual(len(r['files']['sofr.json']['change']['deletions']),1)
    def test_09_append(self):
        def f(d):day=(dt.date.fromisoformat(d['as_of'])+dt.timedelta(days=1)).isoformat();d['points'].append({'date':day,'value':4.2});d['as_of']=day
        self.mutate('sofr.json',f);r=self.report({'ML_SOURCE_SOFR':'success'},today=max(TODAY,dt.date.fromisoformat(self.get('sofr.json')['as_of'])));self.assertTrue(r['candidate_accepted']);self.assertEqual(r['files']['sofr.json']['change']['added_count'],1);self.assertIsNone(self.store(r))
    def test_10_backfill(self):
        old=self.get('sofr.json');new=copy.deepcopy(old);removed=old['points'].pop(10);c=rev.compare('sofr.json',old,new);self.assertEqual(c['backfills'][0]['new'],removed['value']);self.assertFalse(rev.policy_errors(c))
    def test_11_pboc_on_strict(self):self.mutate('pboc_overnight.json',lambda d:d['points'][2].update(value=2));self.assertTrue(self.one('pboc_overnight.json')['errors'])
    def test_12_lpr_strict(self):self.mutate('lpr_cn.json',lambda d:d['points'][2].update(lpr_1y=9));self.assertTrue(self.one('lpr_cn.json')['errors'])
    def test_13_lpr_missing_anchors(self):self.mutate('lpr_cn.json',lambda d:d.pop('cfets_verified_announcements'));self.assertTrue(self.one('lpr_cn.json',False)['errors'])
    def test_14_lpr_future_anchor(self):self.mutate('lpr_cn.json',lambda d:d.update(cfets_latest_independently_verified_date='2099-01-01'));self.assertTrue(self.one('lpr_cn.json',False)['errors'])
    def test_15_lpr_wrong_url(self):self.mutate('lpr_cn.json',lambda d:d['cfets_verified_announcements'].update({'2026-11-20':'https://example.com'}));self.assertTrue(self.one('lpr_cn.json',False)['errors'])
    def test_16_lpr_increment(self):self.mutate('lpr_cn.json',lambda d:d['points'][2].update(lpr_1y=4.21));self.assertTrue(self.one('lpr_cn.json',False)['errors'])
    def test_17_lpr_new_boc_month(self):
        d=self.get('lpr_cn.json');d['points']=[r for r in d['points'] if r['date']<='2026-11-20'];d['cfets_verified_announcements']={k:v for k,v in d['cfets_verified_announcements'].items() if k<='2026-11-20'};d['cfets_latest_independently_verified_date']='2026-11-20';d['as_of']='2026-11-20';prior=self.root/'lpr_prior';prior.mkdir();(prior/'lpr_cn.json').write_text(json.dumps(d));d['points'].append(dict(date='2026-12-21',lpr_1y=3.0,lpr_5y_plus=3.5));d['as_of']='2026-12-21';self.put('lpr_cn.json',d);r=audit.check_file(self.data/'lpr_cn.json',dt.date(2026,12,22),7,prior);self.assertFalse(r['errors']);self.assertEqual(d['cfets_latest_independently_verified_date'],'2026-11-20')
    def test_18_pboc_url_date(self):self.mutate('pboc_overnight.json',lambda d:d.update(latest_source_url=d['latest_source_url'].replace('/'+d['as_of'].replace('-',''),'/'+(dt.date.fromisoformat(d['as_of'])-dt.timedelta(days=1)).strftime('%Y%m%d'))));self.assertTrue(self.one('pboc_overnight.json',False)['errors'])
    def test_19_us_group_reject(self):
        self.mutate('us10y.json',lambda d:d['points'][10].update(value=8.0));r=self.report({'ML_SOURCE_US':'success'});self.assertFalse(r['candidate_accepted']);self.assertEqual(r['files']['curve_us.json']['audit_state'],'error');self.assertIsNone(self.store(r))
    def test_20_us_lag_allowed(self):
        d=self.get('us10y.json');day=(dt.date.fromisoformat(d['as_of'])+dt.timedelta(days=1)).isoformat();d['points'].append(dict(date=day,value=4.0));d['as_of']=day;self.put('us10y.json',d);r=self.report({'ML_SOURCE_US':'success'},today=max(TODAY,dt.date.fromisoformat(day)));self.assertTrue(r['candidate_accepted']);self.assertIsNone(self.store(r))
    def test_21_fed_fields(self):
        old=self.get('fed_target.json');new=copy.deepcopy(old);new['points'][10]['upper']+=.01;c=rev.compare('fed_target.json',old,new);self.assertEqual(c['revisions'][0]['field'],'upper')
    def test_22_kr_representations(self):
        old=self.get('curve_kr.json');new=copy.deepcopy(old);new['snapshots'][10]['rates']['2Y']+=.01;day=new['snapshots'][10]['date'];next(r for r in new['tenor_history']['2Y'] if r['date']==day)['value']+=.01;c=rev.compare('curve_kr.json',old,new);self.assertEqual({v['representation'] for v in c['revisions']},{'curve','independent_tenor'})
    def test_23_tamper_after_report(self):
        self.change_sofr();r=self.report({'ML_SOURCE_SOFR':'success'});p=self.data/'sofr.json';p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.store(r)
    def test_24_report_cli_rollback(self):
        self.change_sofr();report=self.root/'candidate.json';cmd=[sys.executable,'-B',str(ROOT/'audit_marketlens_v4171.py'),'--data-dir',str(self.data),'--baseline-dir',str(self.baseline),'--revision-report',str(report),'--require-collector-evidence'];r=subprocess.run(cmd,env={**os.environ,'ML_SOURCE_SOFR':'failure'},capture_output=True,text=True);self.assertEqual(r.returncode,1);self.assertIn('[오류] sofr.json',r.stdout);candidate=json.loads(report.read_text());self.assertFalse(candidate['candidate_accepted']);shutil.copy2(self.baseline/'sofr.json',self.data/'sofr.json');self.assertTrue(self.report()['candidate_accepted']);self.assertIsNone(self.store(candidate));self.assertFalse((self.root/'history').exists())
    def test_25_malformed_report(self):
        (self.data/'sofr.json').write_text('{');r=self.report();self.assertFalse(r['candidate_accepted']);self.assertIn('extraction_error',r['files']['sofr.json']);self.assertIsNone(self.store(r))
    def test_26_unregistered_schema(self):
        with self.assertRaises(ValueError):rev.observation_map('future.json',{'points':[]})
    def test_27_workflow_evidence_wiring(self):
        s=(ROOT/'.github/workflows/static.yml').read_text();self.assertIn('--require-collector-evidence',s);self.assertIn('retention-days: 90',s);self.assertIn('audit_history/revisions/${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}.json',s)
        a=s.split('id: marketlens_data_audit',1)[1].split('        run: |',1)[0];b=s.split('name: Publish per-series check status',1)[1].split('        run: |',1)[0]
        self.assertEqual([l.strip() for l in a.splitlines() if 'ML_SOURCE_' in l],[l.strip() for l in b.splitlines() if 'ML_SOURCE_' in l]);self.assertNotIn('audit_history',s.split('name: Prepare public static site',1)[1])
if __name__=='__main__':unittest.main(verbosity=2)
