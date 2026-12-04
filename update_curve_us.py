#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""US Treasury curve (11 tenors), official Fed H.15/FRED data.

Reuse the five existing official data/us*.json series and download only the six
additional tenors. Publish a common-date yield curve only when ALL are valid.
"""
from __future__ import annotations
import csv
import datetime as dt
import io
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
TENORS=['1M','3M','6M','1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y']
EXISTING={'3M':('us3m.json','UST3M'),'2Y':('us2y.json','UST2'),'5Y':('us5y.json','UST5'),'10Y':('us10y.json','UST10'),'30Y':('us30y.json','UST30')}
NEW={'1M':'DGS1MO','6M':'DGS6MO','1Y':'DGS1','3Y':'DGS3','7Y':'DGS7','20Y':'DGS20'}
OUT=DATA/'curve_us.json'

def download_csv(fid):
    if not shutil.which('curl'): raise RuntimeError('curl 설치가 필요합니다.')
    proc=subprocess.run(['curl','-fLsS','--connect-timeout','15','--max-time','60','--retry','2',
                         'https://fred.stlouisfed.org/graph/fredgraph.csv?id='+fid],
                        capture_output=True,timeout=195)
    if proc.returncode: raise RuntimeError(f'{fid}: curl {proc.returncode}: {proc.stderr.decode(errors="replace")[:240]}')
    return proc.stdout.decode('utf-8-sig')

def parsed_csv(s,fid):
    r=csv.DictReader(io.StringIO(s))
    if not r.fieldnames or not {'observation_date',fid}.issubset(r.fieldnames):
        raise ValueError(f'{fid}: CSV 필드가 예상과 다릅니다: {r.fieldnames}')
    out={}
    today=dt.datetime.now(dt.timezone.utc).date()
    for row in r:
        raw=(row.get(fid) or '').strip();day=(row.get('observation_date') or '').strip()
        if not raw or raw=='.':continue
        try:
            date=dt.date.fromisoformat(day);v=float(raw)
            if today.year-11<=date.year<=today.year and 0<=v<=30 and date<=today:
                out[day]=round(v,5)
        except (ValueError,OverflowError):continue
    return out

def load_existing(path,series):
    o=json.loads((DATA/path).read_text(encoding='utf-8'))
    if o.get('series')!=series or not isinstance(o.get('points'),list):
        raise ValueError(f'{path}: 공식 국채 JSON 형식 불일치')
    out={}
    for p in o['points']:
        try:
            v=p['value'];dt.date.fromisoformat(p['date'])
            if isinstance(v,(int,float)) and 0<=v<=30:out[p['date']]=round(float(v),5)
        except (ValueError,KeyError,TypeError):continue
    return out

def build(series,today=None):
    common=set.intersection(*(set(s) for s in series.values()))
    latest=max(common) if common else None
    if len(common)<90:raise ValueError('11개 만기의 공통 관측일이 90일 미만입니다.')
    t=today or dt.datetime.now(dt.timezone.utc).date()
    if (t-dt.date.fromisoformat(latest)).days>18:
        raise ValueError(f'공통 최신 관측일이 너무 오래됐습니다: {latest}')
    snapshots=[{'date':d,'rates':{tenor:series[tenor][d] for tenor in TENORS}} for d in sorted(common)]
    return {'series':'US_CURVE','country':'US','source':'Federal Reserve Board H.15 via FRED',
            'source_url':'https://fred.stlouisfed.org/graph/?id=DGS1MO,DGS3MO,DGS6MO,DGS1,DGS2,DGS3,DGS5,DGS7,DGS10,DGS20,DGS30',
            'tenors':TENORS,'as_of':latest,'snapshots':snapshots}

def main():
    series={}
    for tenor in TENORS:
        if tenor in EXISTING:
            path,fid=EXISTING[tenor]
            series[tenor]=load_existing(path,fid)
            print('기존 FRED 관측치 재사용:',tenor,len(series[tenor]))
        else:
            series[tenor]=parsed_csv(download_csv(NEW[tenor]),NEW[tenor])
            print('추가 FRED 관측치 수집:',tenor,len(series[tenor]))
    data=build(series)
    if OUT.exists():
        try:
            previous=json.loads(OUT.read_text(encoding='utf-8'))
            if previous.get('snapshots')==data['snapshots']:
                print('변경 없음. 기존 수익률곡선 JSON 유지:',data['as_of']);return
        except (ValueError,KeyError):pass
    DATA.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=DATA,delete=False,suffix='.tmp') as f:
        json.dump(data,f,ensure_ascii=False,separators=(',',':'));f.write('\n');temp=Path(f.name)
    temp.replace(OUT)
    print('성공: 미국 11개 만기 수익률곡선 저장',OUT,'공통 관측일',data['as_of'],'일수',len(data['snapshots']))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('오류: 미국 수익률곡선 수집 실패. 기존 JSON 유지:',exc)
        raise SystemExit(1)
