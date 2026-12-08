#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.4 — ECB official €STR daily unsecured overnight rate.

python3 update_estr.py --check   # ECB API live read-only check
python3 update_estr.py --apply   # Atomic write of official observations
python3 update_estr.py --check-csv /path/to/fixture.csv --check  # offline parser test

The TIME_PERIOD is the *trade/observation* date, not the next business-day
publication date. No pre-€STR backfill, interpolation, or demo series.
"""
from __future__ import annotations
import argparse
import csv
import datetime as dt
import io
import json
import math
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT/'data'/'estr.json'
KEY = 'EST.B.EU000A2X2A25.WT'
URL = 'https://data-api.ecb.europa.eu/service/data/EST/B.EU000A2X2A25.WT?startPeriod=2019-10-01&format=csvdata'
SOURCE_URL = 'https://data.ecb.europa.eu/data/datasets/EST/'+KEY
ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')

def fetch(url=URL):
    errs=[]
    try:
        req=Request(url,headers={'Accept':'text/csv','User-Agent':'Mozilla/5.0'})
        with urlopen(req,timeout=40) as rsp:
            body=rsp.read(8_000_001)
            if len(body)>8_000_000:raise ValueError('ECB €STR response too large')
            return body.decode('utf-8-sig')
    except Exception as exc:errs.append('urllib: '+str(exc)[:160])
    try:
        result=subprocess.run(['curl','-fLsS','--connect-timeout','15','--max-time','65',
            '--retry','3','--retry-delay','2','-H','Accept: text/csv',url],capture_output=True,timeout=100,check=True)
        if len(result.stdout)>8_000_000:raise ValueError('ECB €STR response too large')
        return result.stdout.decode('utf-8-sig')
    except Exception as exc:errs.append('curl: '+str(exc)[:160])
    raise RuntimeError('ECB official €STR download failed; last verified JSON retained. '+'; '.join(errs))

def parse_csv(body):
    if '<html' in body[:500].lower():raise ValueError('HTML returned instead of ECB CSV')
    reader=csv.DictReader(io.StringIO(body))
    if not reader.fieldnames or not {'TIME_PERIOD','OBS_VALUE'}.issubset(reader.fieldnames):
        raise ValueError('ECB €STR CSV lacks TIME_PERIOD/OBS_VALUE')
    if not any(k in reader.fieldnames for k in ('KEY','SERIES_KEY')):
        raise ValueError('ECB €STR CSV lacks series-key identity')
    obs={}
    for row in reader:
        rowkey=(row.get('KEY') or row.get('SERIES_KEY') or '').strip()
        if rowkey!=KEY:raise ValueError('Wrong ECB series key: '+rowkey[:90])
        day=(row.get('TIME_PERIOD') or '').strip()
        value=(row.get('OBS_VALUE') or '').strip()
        if not value or value.lower() in ('nan','null'):continue
        if not ISO.fullmatch(day):raise ValueError('Invalid ECB €STR observation date '+day[:30])
        dt.date.fromisoformat(day)
        val=float(value)
        if not math.isfinite(val) or not -10<=val<=25:raise ValueError('ECB €STR implausible value')
        if day in obs and abs(obs[day]-val)>0.0000001:raise ValueError('Conflicting ECB €STR observation date '+day)
        obs[day]=round(val,6)
    return obs

def validate(obs):
    dates=sorted(obs)
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    if len(dates)<500 or dates[0]!='2019-10-01':
        raise ValueError('ECB €STR official history is incomplete or starts on a wrong date')
    if dates[-1]>today:raise ValueError('ECB €STR contains future observation date')
    age=(dt.date.fromisoformat(today)-dt.date.fromisoformat(dates[-1])).days
    if age>21:raise ValueError(f'ECB €STR feed appears stale ({age} days); retaining verified JSON')
    points=[{'date':date,'value':obs[date]} for date in dates]
    return {'series':'ESTR','country':'EA','frequency':'daily_businessweek',
      'series_key':KEY, 'source':'European Central Bank, euro short-term rate (€STR)',
      'source_url':SOURCE_URL,'date_meaning':'underlying trade date (not publication date)',
      'as_of':dates[-1], 'points':points}

# ML_V4291_ESTR_INCREMENTAL: merge official recent data into verified long history.
RECENT_URL = URL.split('?', 1)[0] + '?lastNObservations=160&format=csvdata'

def load_verified_observations():
    """Read only: reject a malformed, truncated, or unrelated cached series."""
    old=json.loads(OUT.read_text(encoding='utf-8-sig'))
    if old.get('series')!='ESTR' or old.get('series_key')!=KEY or not isinstance(old.get('points'),list):
        raise RuntimeError('Existing estr.json identity/history invalid; refusing incremental refresh')
    obs={}
    prev=''
    for p in old['points']:
        if not isinstance(p,dict):
            raise RuntimeError('Existing €STR point malformed')
        day=p.get('date')
        val=p.get('value')
        if not isinstance(day,str) or not ISO.fullmatch(day) or day<=prev:
            raise RuntimeError('Existing €STR dates malformed, duplicated or unsorted')
        dt.date.fromisoformat(day)
        if isinstance(val,bool) or not isinstance(val,(int,float)) or not math.isfinite(val) or not -10<=val<=25:
            raise RuntimeError('Existing €STR value malformed')
        obs[day]=round(float(val),6)
        prev=day
    if len(obs)<500 or min(obs,default='')!='2019-10-01' or old.get('as_of')!=prev:
        raise RuntimeError('Existing €STR history metadata invalid; refusing incremental refresh')
    return obs

def retrieve_official_history(force_full=False, fixture=None):
    if fixture is not None:
        return validate(parse_csv(fixture.read_text(encoding='utf-8-sig')))
    if force_full or not OUT.exists():
        print('ECB €STR mode: full official history')
        return validate(parse_csv(fetch(URL)))
    existing=load_verified_observations()
    fresh=parse_csv(fetch(RECENT_URL))
    if not fresh:
        raise RuntimeError('ECB latest observations empty; retaining verified JSON')
    previous_latest=max(existing)
    if previous_latest not in fresh:
        raise RuntimeError('Recent ECB response does not overlap last verified observation; '
                           'retaining original JSON. Inspect source and use --full if needed.')
    edits=[]
    for day,val in fresh.items():
        if day in existing and abs(existing[day]-val)>1e-7:
            edits.append((day,existing[day],val))
        existing[day]=val
    if edits:
        print('ECB official revisions in overlap:',len(edits))
        for day,old,new in edits[:5]:
            print('  official revision',day,old,'->',new)
    print('ECB €STR mode: last 160 official observations, overlap confirmed; '
          'older verified history preserved')
    return validate(existing)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    action=ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--check',action='store_true')
    action.add_argument('--apply',action='store_true')
    ap.add_argument('--check-csv',type=Path,help='Offline ECB CSV test; only with --check')
    ap.add_argument('--full',action='store_true',help='Force official full-history refresh (maintenance/recovery)')
    a=ap.parse_args()
    if a.apply and a.check_csv:ap.error('Do not write data from an offline fixture')
    if a.full and a.check_csv:ap.error('Offline fixture and --full cannot be combined')
    obj=retrieve_official_history(force_full=a.full, fixture=a.check_csv)
    points=obj['points']
    print(f'ECB €STR official: {len(points)} actual trading-day observations, {points[0]["date"]} ~ {obj["as_of"]}, latest {points[-1]["value"]:.3f}%')
    print('Date represents underlying transaction day, not next TARGET business-day publication')
    if a.check:
        print('Read-only check succeeded; no project file modified');return
    OUT.parent.mkdir(parents=True,exist_ok=True)
    if OUT.exists():
        old=json.loads(OUT.read_text(encoding='utf-8-sig'))
        if old.get('series')!='ESTR' or old.get('series_key')!=KEY:
            raise RuntimeError('Existing estr.json has different series identity; refusing overwrite')
        old_pts=old.get('points') or []
        if old_pts and old_pts[-1].get('date','')>obj['as_of']:
            raise RuntimeError('ECB returned older history; last verified JSON retained')
        new_days={p['date'] for p in points}
        if any(p.get('date') not in new_days for p in old_pts):
            raise RuntimeError('ECB history lost previously verified dates; refusing truncation')
        if old_pts==points:
            print('Observations unchanged; preserving prior verified JSON and mtime');return
    with tempfile.NamedTemporaryFile('w',dir=OUT.parent,encoding='utf-8',prefix='.estr-',suffix='.tmp',delete=False) as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':'));f.write('\n');tmp=Path(f.name)
    tmp.replace(OUT)
    print('Saved official ECB €STR:',OUT)

if __name__=='__main__':main()
