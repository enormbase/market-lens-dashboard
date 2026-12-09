#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.3 — ECB deposit facility rate, policy effective dates.

Source: ECB Data Portal FM.B.U2.EUR.4F.KR.DFR.LEV (official ECB SDMX API).
Fallback: ECB official historical key-rate table (effective dates). No demo data.
No modifications on --check. On failure, keep the last verified JSON.
"""
from __future__ import annotations
import argparse
import csv
import datetime as dt
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'data' / 'ecb_dfr.json'
SERIES = 'FM.B.U2.EUR.4F.KR.DFR.LEV'
API = 'https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR.LEV?startPeriod=2014-01-01&format=csvdata'
OFFICIAL_PAGE = 'https://www.ecb.europa.eu/stats/policy_and_exchange_rates/key_ecb_interest_rates/html/index.en.html'
MONTHS = {month:i for i,month in enumerate(('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'),1)}
ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def fetch(url, accept):
    # Small, bounded HTTPS-only request; curl can work when macOS Python TLS differs.
    if not url.startswith('https://'): raise ValueError('non-HTTPS source refused')
    failures=[]
    try:
        req=Request(url,headers={'Accept':accept,'User-Agent':'Mozilla/5.0'})
        with urlopen(req,timeout=35) as res:
            raw=res.read(2_000_001)
            if res.read(1) or len(raw)>2_000_000: raise ValueError('oversize ECB response')
            return raw.decode('utf-8-sig')
    except Exception as exc: failures.append('urllib '+str(exc)[:160])
    try:
        # Retry temporary ECB server errors such as HTTP 503.
        cmd=['curl','-fLsS','--connect-timeout','12','--max-time','55',
             '--retry','4','--retry-delay','3','--retry-max-time','125',
             '-H','Accept: '+accept,url]
        result=subprocess.run(cmd,capture_output=True,timeout=165,check=True)
        if len(result.stdout)>2_000_000: raise ValueError('oversize ECB response')
        return result.stdout.decode('utf-8-sig')
    except Exception as exc: failures.append('curl '+str(exc)[:160])
    raise RuntimeError('ECB HTTPS request failed: '+'; '.join(failures))


def parse_csv(body):
    if '<html' in body[:300].lower(): raise ValueError('expected ECB CSV, received HTML')
    rows=list(csv.DictReader(io.StringIO(body)))
    if not rows or not {'TIME_PERIOD','OBS_VALUE'}.issubset(rows[0]):
        raise ValueError('ECB SDMX CSV TIME_PERIOD/OBS_VALUE columns missing')
    seen={}
    for row in rows:
        if row.get('KEY') and SERIES not in row['KEY']:
            raise ValueError('ECB SDMX series key mismatch: '+str(row['KEY'])[:100])
        day=str(row.get('TIME_PERIOD','')).strip()
        value=str(row.get('OBS_VALUE','')).strip()
        if not value or value.lower() in ('nan','null'):continue
        if not ISO.fullmatch(day):raise ValueError('ECB effective date is not YYYY-MM-DD: '+day[:40])
        dt.date.fromisoformat(day)
        rate=float(value)
        if not math.isfinite(rate) or not -5<=rate<=20: raise ValueError('ECB policy rate out of range')
        if day in seen and seen[day]!=rate:raise ValueError('ECB conflicting effective dates')
        seen[day]=rate
    return seen


class Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.rows=[];self.row=None;self.cell=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.row=[]
        elif tag in ('td','th') and self.row is not None and self.cell is None:self.cell=[]
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            if self.row:self.rows.append(self.row)
            self.row=None


def parse_official_table(body):
    lower=body.lower()
    if 'deposit facility' not in lower or 'ecb' not in lower or '<table' not in lower:
        raise ValueError('ECB official table page not recognized')
    parser=Table();parser.feed(body)
    year=None;seen={}
    for cells in parser.rows:
        if not cells:continue
        fields=[x.replace('\xa0',' ').strip() for x in cells]
        offset=0
        if re.fullmatch(r'(?:19|20)\d\d',fields[0]):
            year=int(fields[0]);offset=1
        if year is None or len(fields)<offset+2:continue
        date_m=re.search(r'\b(\d{1,2})\s+([A-Za-z]{3})\b',fields[offset])
        if not date_m:continue
        month=MONTHS.get(date_m.group(2).title())
        if month is None:continue
        try:day=dt.date(year,month,int(date_m.group(1))).isoformat()
        except ValueError:raise ValueError('Invalid official ECB table date')
        rate_text=fields[offset+1].replace('−','-').replace('–','-').replace(' ','')
        try:rate=float(rate_text)
        except ValueError:continue
        if not math.isfinite(rate) or not -5<=rate<=20: raise ValueError('ECB official table policy rate invalid')
        if day in seen and seen[day]!=rate:raise ValueError('ECB official table conflicting date')
        seen[day]=rate
    return seen


def build_observation(seen):
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    for required_day,required_rate in (('2016-03-16',-0.40),('2019-09-18',-0.50)):
        if abs(seen.get(required_day,999)-required_rate)>.001:
            raise ValueError('ECB deposit facility series historical cross-check failed at '+required_day)
    points=[{'date':day,'value':round(value,4)} for day,value in sorted(seen.items()) if day>= '2014-01-01' and day<=today]
    if len(points)<18 or points[0]['date']>'2016-01-01' or points[-1]['date']<'2024-01-01':
        raise ValueError('ECB historical coverage or latest effective date insufficient (no fake fill): '+str(len(points)))
    last=None
    for before,after in zip(points,points[1:]):
        if before['value']!=after['value']:
            last={'date':after['date'],'before':before['value'],'after':after['value'],
                  'change_bp':round((after['value']-before['value'])*100,2)}
    return {'series':'ECB_DFR','country':'EA','frequency':'policy_effective_dates',
            'source':'European Central Bank, deposit facility rate (effective-date history)',
            'source_url':'https://data.ecb.europa.eu/data/datasets/FM/'+SERIES,
            'as_of':points[-1]['date'],'points':points,'last_change':last}


def collect(csv_fixture=None, html_fixture=None):
    if csv_fixture is not None:
        return build_observation(parse_csv(csv_fixture.read_text(encoding='utf-8-sig'))),'offline ECB CSV fixture'
    if html_fixture is not None:
        return build_observation(parse_official_table(html_fixture.read_text(encoding='utf-8-sig'))),'offline ECB HTML fixture'
    try:
        return build_observation(parse_csv(fetch(API,'text/csv'))),'ECB SDMX API'
    except Exception as exc:
        print('ECB API request/parse failed, trying official ECB history table:',str(exc)[:180])
        return build_observation(parse_official_table(fetch(OFFICIAL_PAGE,'text/html'))),'ECB official rate-history table'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    m=p.add_mutually_exclusive_group(required=True)
    m.add_argument('--check',action='store_true')
    m.add_argument('--apply',action='store_true')
    p.add_argument('--check-csv',type=Path,help='Offline test fixture; never use with --apply')
    p.add_argument('--check-html',type=Path,help='Offline test fixture; never use with --apply')
    args=p.parse_args()
    if args.apply and (args.check_csv or args.check_html):p.error('Offline fixtures are check-only; cannot write data')
    obj,used=collect(args.check_csv,args.check_html)
    points=obj['points']
    print(f'ECB verified via {used}: {len(points)} effective dates {points[0]["date"]} ~ {obj["as_of"]}, rate={points[-1]["value"]:.2f}%')
    if args.check:
        print('Read-only ECB preflight passed; no files changed')
        return
    OUTPUT.parent.mkdir(parents=True,exist_ok=True)
    if OUTPUT.exists():
        old=json.loads(OUTPUT.read_text(encoding='utf-8'))
        if old.get('series')!='ECB_DFR':raise RuntimeError('Existing ECB file uses unexpected series; preserved')
        if old.get('points')==obj['points']:
            print('No source-observation changes; keeping prior verified ECB JSON');return
        old_points=old.get('points') or []
        if old_points and old_points[-1].get('date','')>obj['as_of']:
            raise RuntimeError('ECB returned older history than existing JSON; preserved')
        new_map={p['date']:p['value'] for p in points}
        old_map={p['date']:p['value'] for p in old_points}

        # Never silently replace previously verified official values.
        conflicts=[
            day for day,value in old_map.items()
            if day in new_map and abs(new_map[day]-value)>1e-8
        ]
        if conflicts:
            raise RuntimeError(
                'ECB historical values disagree with stored official data: '
                + ', '.join(sorted(conflicts)[:10])
            )

        missing=set(old_map)-set(new_map)
        if missing:
            if used!='ECB official rate-history table':
                raise RuntimeError(
                    'ECB API returned incomplete historical dates; existing JSON preserved'
                )

            # The official HTML fallback may omit early effective dates.
            # Retain only previously verified observations; invent nothing.
            for day in missing:
                new_map[day]=old_map[day]

            obj=build_observation(new_map)
            points=obj['points']
            print(
                'ECB fallback: preserved',
                len(missing),
                'previously verified historical dates'
            )

        if old.get('points')==obj['points']:
            print('No source-observation changes; keeping prior verified ECB JSON')
            return
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUTPUT.parent,prefix='.ecb-',suffix='.tmp',delete=False) as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':'));f.write('\n');tmp=Path(f.name)
    tmp.replace(OUTPUT)
    print('Saved official ECB DFR effective-date history:',OUTPUT)

if __name__=='__main__':main()
