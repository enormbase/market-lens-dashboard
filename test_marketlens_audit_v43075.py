#!/usr/bin/env python3
"""Offline regression tests on copies of the installed project's official JSON.
No upstream requests or project data writes. Simulated policy decisions are test-only.
"""
import sys
sys.dont_write_bytecode=True
import copy
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import audit_marketlens_v4171 as a
import generate_marketlens_check_status as status

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'data'
TODAY=dt.datetime.now(a.KST).date()

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,d):p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
def day(d):return dt.date.fromisoformat(d)
def iso(d):return d.isoformat()
def add(d,n):return d+dt.timedelta(days=n)

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)/'data';shutil.copytree(SOURCE,self.folder)
    def get(self,n):return load(self.folder/n)
    def put(self,n,d):save(self.folder/n,d)
    def audit(self,n,today=TODAY,prior=True):return a.check_file(self.folder/n,today,7,SOURCE if prior else None)
    def good(self,n,today=TODAY,prior=True):
        r=self.audit(n,today,prior);self.assertFalse(r['errors'],(n,r['errors']));self.assertTrue(r['covered']);return r
    def bad(self,n,mut,prior=True):
        d=self.get(n);mut(d);self.put(n,d);r=self.audit(n,prior=prior);self.assertTrue(r['errors'],(n,r));return r
    def test_01_baseline(self):
        self.assertEqual(set(a.STRICT_IDENTITIES),set(status.SOURCE_FOR_FILE))
        rs=[self.good(n) for n in sorted(a.STRICT_IDENTITIES)]
        a.check_us_curve_group(self.folder,rs);self.assertFalse([(r['name'],r['errors']) for r in rs if r['errors']])
    def test_02_bad_bok_action(self):self.bad('bok_decision.json',lambda d:d['latest_confirmed'].update(action='invalid'))
    def test_03_bad_bok_url(self):self.bad('bok_decision.json',lambda d:d['latest_confirmed'].update(statement_url='https://example.com/'))
    def test_04_bad_bok_bp(self):self.bad('bok_decision.json',lambda d:d['latest_confirmed'].update(change_bp=99))
    def test_05_bad_bok_stamp(self):self.bad('bok_decision.json',lambda d:d['latest_confirmed'].update(first_verified_at_utc='2099-01-01T00:00:00Z'))
    def test_06_bad_pboc_identity(self):self.bad('pboc_overnight.json',lambda d:d.update(series='OTHER'))
    def test_07_bad_pboc_rate(self):self.bad('pboc_overnight.json',lambda d:d['points'][0].update(value=-999))
    def test_08_bad_pboc_url(self):self.bad('pboc_overnight.json',lambda d:d.update(latest_source_url='https://example.com/index.html'))
    def test_09_bad_fed_range(self):self.bad('fed_target.json',lambda d:d['points'][0].update(lower=-999,upper=999))
    def test_10_bad_fed_metadata(self):self.bad('fed_target.json',lambda d:d.update(lower=-1))
    def test_11_bad_fed_change(self):self.bad('fed_target.json',lambda d:d['last_change'].update(lower_bp=1234))
    def test_12_bad_fomc_url(self):self.bad('fomc_decision.json',lambda d:d['latest_meeting'].update(statement_url='https://example.com/'))
    def test_13_bad_fomc_action(self):self.bad('fomc_decision.json',lambda d:d['latest_meeting'].update(action='invalid'))
    def test_14_history_deletion(self):self.bad('us10y.json',lambda d:d['points'].pop(100))
    def test_15_kr_independent_history_deletion(self):self.bad('curve_kr.json',lambda d:d['tenor_history']['2Y'].pop(3))
    def test_16_future_observation(self):self.bad('sofr.json',lambda d:d['points'].append({'date':iso(add(TODAY,1)),'value':4.0}))
    def test_17_duplicate_day(self):self.bad('effr.json',lambda d:d['points'].insert(1,copy.deepcopy(d['points'][0])))
    def test_18_unordered_day(self):self.bad('us5y.json',lambda d:d['points'].reverse())
    def test_19_bad_number(self):self.bad('tona.json',lambda d:d['points'][0].update(value=True))
    def test_20_number_string(self):self.bad('cd91.json',lambda d:d['points'][0].update(value='3.25'))
    def test_21_bad_asof(self):self.bad('call_kr.json',lambda d:d.update(as_of=d['points'][0]['date']))
    def test_22_bad_curve_tenor(self):self.bad('curve_jp.json',lambda d:d['snapshots'][0]['rates'].pop('1Y'))
    def test_23_bad_curve_value(self):self.bad('curve_us.json',lambda d:d['snapshots'][0]['rates'].update({'10Y':999}))
    def test_24_curve_group_disagreement(self):
        n='us10y.json';d=self.get(n);d['points'][100]['value']+=.1;self.put(n,d)
        rs=[self.good(n) for n in ('curve_us.json','us3m.json','us2y.json','us5y.json','us10y.json','us30y.json')]
        a.check_us_curve_group(self.folder,rs)
        self.assertTrue(next(r for r in rs if r['name']=='curve_us.json')['errors'])
        self.assertTrue(next(r for r in rs if r['name']==n)['errors'])
    def test_25_negative_rate_allowed(self):
        for n in ('ecb_dfr.json','boj_policy.json','curve_jp.json','bund10.json','estr.json'):self.good(n)
    def test_26_event_history_no_daily_requirement(self):
        r=self.good('rba_policy.json',add(TODAY,45));self.assertFalse(r['warnings'])
    def test_27_valid_revision_allowed(self):
        d=self.get('call_kr.json');d['points'][0]['value']+=.001;self.put('call_kr.json',d);self.good('call_kr.json')
    def test_28_duplicate_json_key(self):
        p=self.folder/'call_kr.json';p.write_text('{"series":"a","series":"b"}');self.assertTrue(self.audit(p.name)['errors'])
    def test_29_invalid_json_constant(self):self.bad('cd91.json',lambda d:d['points'][0].update(value=float('nan')))
    def test_30_bad_rba_watermark(self):self.bad('rba_policy.json',lambda d:d.update(observation_as_of='2015-01-01'))
    def test_31_bad_ecb_decision(self):self.bad('ecb_decision.json',lambda d:d['latest_confirmed'].update(action='invalid'))
    def test_32_bad_boj_decision(self):self.bad('boj_decision.json',lambda d:d['latest_confirmed'].update(change_bp=100))
    def test_33_bad_rba_decision(self):self.bad('rba_decision.json',lambda d:d['latest_meeting'].update(statement_url='https://example.com/'))
    def test_34_missing_file(self):
        (self.folder/'us5y.json').unlink();self.assertTrue(self.audit('us5y.json')['errors'])
        run=subprocess.run([sys.executable,str(ROOT/'audit_marketlens_v4171.py'),'--data-dir',str(self.folder),'--baseline-dir',str(SOURCE)],capture_output=True,text=True)
        self.assertEqual(run.returncode,1);self.assertIn('[오류] us5y.json',run.stdout)
    def test_35_status_rollback(self):
        log=Path(self.tmp.name)/'log';log.write_text('[확인] bok_rate.json\n[오류] us10y.json\n',encoding='utf-8')
        target=Path(self.tmp.name)/'status.json';env=dict(os.environ,ML_AUDIT_RESULT='failure',ML_SOURCE_BOK='success',ML_SOURCE_US='success')
        restored=Path(self.tmp.name)/'restored';restored.write_text(''.join(f'[확인] {n}\n' for n in status.SOURCE_FOR_FILE),encoding='utf-8')
        subprocess.run([sys.executable,str(ROOT/'generate_marketlens_check_status.py'),'--audit-log',str(log),'--stored-audit-log',str(restored),'--output',str(target)],env=env,check=True,capture_output=True)
        files=load(target)['files'];self.assertTrue(all(v['storage_verified'] for v in files.values()));self.assertEqual(set(files),set(a.STRICT_IDENTITIES));self.assertFalse(any(v['audit_ok'] for v in files.values()))
    def test_36_status_success_and_warning(self):
        log=Path(self.tmp.name)/'log';log.write_text(''.join(f'[{"주의" if n in ("us10y.json","us5y.json") else "확인"}] {n}\n' for n in status.SOURCE_FOR_FILE),encoding='utf-8')
        target=Path(self.tmp.name)/'status.json';env=dict(os.environ,ML_AUDIT_RESULT='success',ML_SOURCE_BOK='success',ML_SOURCE_US='success')
        subprocess.run([sys.executable,str(ROOT/'generate_marketlens_check_status.py'),'--audit-log',str(log),'--output',str(target)],env=env,check=True,capture_output=True)
        files=load(target)['files'];self.assertTrue(files['bok_rate.json']['audit_ok']);self.assertFalse(files['us10y.json']['audit_ok']);self.assertFalse(files['us5y.json']['audit_ok'])
    def pending_fixture(self,bank,delta):
        specs={'BOK':('bok_decision.json','bok_rate.json','latest_confirmed'), 'RBA':('rba_decision.json','rba_policy.json','latest_meeting'), 'ECB':('ecb_decision.json','ecb_dfr.json','latest_confirmed'), 'BOJ':('boj_decision.json','boj_policy.json','latest_confirmed'), 'FOMC':('fomc_decision.json','fed_target.json','latest_meeting')}
        name,pname,mkey=specs[bank];d=self.get(name);p=self.get(pname);m=d[mkey];a0=day(p['as_of']);md=add(max(a0,day(m['date'])),1);eff=add(md,1);nxt=add(md,40)
        if d.get('pending_meeting'):self.skipTest('real pending already exists; baseline validated separately')
        if bank=='FOMC':
            bl,bh=m['lower'],m['upper'];self.assertEqual((p['lower'],p['upper']),(bl,bh));lo,hi=bl+delta,bh+delta
            url='https://www.federalreserve.gov/newsevents/pressreleases/monetary'+md.strftime('%Y%m%d')
            d['pending_meeting']=dict(date=iso(md),effective_date=iso(eff),action='hike' if delta>0 else 'cut',change_bp=delta*100,lower=lo,upper=hi,before_lower=bl,before_upper=bh,fred_as_of=iso(a0),next_scheduled_decision_date=iso(nxt),statement_url=url+'a.htm',implementation_url=url+'a1.htm')
        else:
            before=m['after'];self.assertAlmostEqual(p['points'][-1]['value'],before)
            pending=dict(date=iso(md),effective_date=None if bank in ('BOK','RBA') else iso(eff),series_as_of=iso(a0),before=before,after=before+delta,change_bp=delta*100,action='hike' if delta>0 else 'cut')
            if bank=='BOK':pending['statement_url']='https://www.bok.or.kr/portal/bbs/P0000559/view.do?nttId=99999999&menuNo=200690'
            if bank=='RBA':
                pending['statement_url']=f'https://www.rba.gov.au/media-releases/{md.year}/mr-{md:%y}-99.html';d.update(next_scheduled_meeting_start=iso(add(nxt,-1)),next_scheduled_decision_date=iso(nxt))
            if bank=='ECB':
                pending['statement_url']=f'https://www.ecb.europa.eu/press/pr/date/{md.year}/html/ecb.mp{md:%y%m%d}~abcdef.en.html';d['next_meeting']=iso(nxt)
            if bank=='BOJ':
                pending['statement_url']=f'https://www.boj.or.jp/en/mopo/mpmdeci/mpr_{md.year}/k{md:%y%m%d}a.pdf';pending['previous_statement_url']=m['statement_url'];d.update(next_meeting_start=iso(add(nxt,-1)),next_meeting=iso(nxt))
            d['pending_meeting']=pending
        self.put(name,d);self.good(name,md)
        stale=self.good(name,add(eff,9));self.assertTrue(stale['warnings'])
        # Pending state with impossible official URL must be rejected.
        broken=copy.deepcopy(d);broken['pending_meeting']['statement_url']='https://example.com/';self.put(name,broken);self.assertTrue(self.audit(name,md)['errors'])
        # Simulate confirmed series advance and decision replacement, not a source response.
        new=copy.deepcopy(d['pending_meeting']);d.pop('pending_meeting');effective=iso(eff)
        if bank=='FOMC':
            p['points'].append(dict(date=effective,lower=new['lower'],upper=new['upper']));p.update(as_of=effective,lower=new['lower'],upper=new['upper'],last_change=dict(date=effective,lower_bp=delta*100,upper_bp=delta*100,previous_lower=new['before_lower'],previous_upper=new['before_upper']))
            d[mkey]={k:new[k] for k in ('date','action','change_bp','lower','upper','statement_url')}
            d['last_change_meeting']=dict(date=new['date'],effective_date=effective,action=new['action'],change_bp=new['change_bp'],before_lower=new['before_lower'],before_upper=new['before_upper'],after_lower=new['lower'],after_upper=new['upper'],statement_url=new['statement_url']);d.update(checked_on=effective,next_scheduled_decision_date=iso(nxt))
        else:
            p['points'].append(dict(date=effective,value=new['after']));p['as_of']=effective
            if bank in ('BOK','RBA','ECB'):p['last_change']=dict(date=effective,before=new['before'],after=new['after'],change_bp=new['change_bp'])
            new.pop('series_as_of');new['effective_date']=effective
            if bank=='BOK':new.pop('effective_date')
            if bank=='BOJ':new['first_bis_observation_date']=effective
            d[mkey]=new
            if bank!='BOK':d['last_change_decision']=copy.deepcopy(new)
            if bank=='RBA':d['source_url']=f'https://www.rba.gov.au/monetary-policy/int-rate-decisions/{md.year}/';p['observation_as_of']=None
        self.put(pname,p);self.put(name,d);self.good(pname,eff);self.good(name,eff)
    def test_37_bok_hike(self):self.pending_fixture('BOK',.25)
    def test_38_bok_cut(self):self.pending_fixture('BOK',-.25)
    def test_39_rba_hike(self):self.pending_fixture('RBA',.25)
    def test_40_rba_cut(self):self.pending_fixture('RBA',-.25)
    def test_41_ecb_hike(self):self.pending_fixture('ECB',.25)
    def test_42_ecb_cut(self):self.pending_fixture('ECB',-.25)
    def test_43_boj_hike(self):self.pending_fixture('BOJ',.25)
    def test_44_boj_cut(self):self.pending_fixture('BOJ',-.25)
    def test_45_fomc_hike(self):self.pending_fixture('FOMC',.25)
    def test_46_fomc_cut(self):self.pending_fixture('FOMC',-.25)

    def test_47_jp_year_rollover(self):
        import update_curve_jp as jp
        from types import SimpleNamespace
        p=self.folder/'curve_jp.json';old=load(p)
        simulated=dt.date(2027,1,5)
        # Fixed archived baseline for this release; on later snapshots use a date after the last observation.
        simulated=max(simulated,add(day(old['as_of']),1))
        new=copy.deepcopy(old['snapshots'][-1]);new['date']=iso(simulated)
        source={r['date']:r for r in old['snapshots']};source[new['date']]=new
        class Clock:
            @staticmethod
            def now(*args):return dt.datetime.combine(simulated,dt.time(12),tzinfo=dt.timezone.utc)
        clock=SimpleNamespace(datetime=Clock,date=dt.date,timezone=dt.timezone)
        with patch.object(jp,'OUT',p),patch.object(jp,'DATA',self.folder),patch.object(jp,'dt',clock),patch.object(jp,'fetch',return_value='offline fixture'),patch.object(jp,'parse',return_value=source):
            jp.main()
        self.assertEqual(load(p)['snapshots'][0],old['snapshots'][0]);self.good(p.name,simulated)

if __name__=='__main__':unittest.main(verbosity=2)
