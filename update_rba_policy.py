#!/usr/bin/env python3
"""Market Lens V4.24.1 | RBA Cash Rate TARGET effective-date history.

Official source only: https://www.rba.gov.au/statistics/cash-rate/
Store ONLY RBA-published effective dates (including hold meetings): no invented
calendar-day observations. Unchanged policy rate persists between effective dates.
On download, parse, or validation errors do NOT overwrite an existing snapshot.
"""
from __future__ import annotations
import argparse
import csv
import io
import datetime as dt
import html
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data' / 'rba_policy.json'
URL = 'https://www.rba.gov.au/statistics/cash-rate/'
DATE = re.compile(r'^\s*(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\s*$')
NUMBER = re.compile(r'^\s*([+−-]?\d+(?:\.\d+)?)\s*%?\s*$')
MONTHS = {month: i for i, month in enumerate(('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'), 1)}

class Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.row = None
        self.cell = None
        self.cell_tag = None
        self.depth = 0
    def handle_starttag(self, tag, attrs):
        if tag == 'tr' and self.row is None:
            self.row = []
        elif self.row is not None and tag in ('td', 'th') and self.cell is None:
            self.cell = []
            self.cell_tag = tag
            self.depth = 0
        elif self.cell is not None and tag in ('td', 'th'):
            self.depth += 1
    def handle_endtag(self, tag):
        if self.row is None:
            return
        if self.cell is not None and tag == self.cell_tag:
            if self.depth:
                self.depth -= 1
                return
            self.row.append(' '.join(''.join(self.cell).split()))
            self.cell = None
            self.cell_tag = None
        elif tag == 'tr':
            if len(self.row) >= 3:
                self.rows.append(self.row)
            self.row = None
    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def decode_date(s):
    m = DATE.fullmatch(s)
    if not m:
        return None
    mon = MONTHS.get(m.group(2)[:3].title())
    if mon is None:
        return None
    try:
        return dt.date(int(m.group(3)), mon, int(m.group(1)))
    except ValueError:
        raise ValueError('RBA invalid effective date: '+s)


def parse_html(body: str, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    if '<html' not in body.lower() or 'cash rate target' not in html.unescape(body).lower():
        raise ValueError('Not the official RBA Cash Rate Target HTML page')
    parser = Rows()
    parser.feed(body)
    observed = {}
    for cells in parser.rows:
        effective = decode_date(cells[0])
        if not effective:
            continue
        # Target table must have exactly the 2 numeric columns after the date;
        # reject unrelated dates and values rather than guessing a column.
        change = NUMBER.fullmatch(cells[1].replace('−','-'))
        level = NUMBER.fullmatch(cells[2].replace('−','-'))
        if not change or not level:
            continue
        change = float(change.group(1)); level = float(level.group(1))
        if not math.isfinite(level) or not (0 <= level <= 20) or abs(change) > 5:
            raise ValueError('RBA suspicious policy rate value at '+str(effective))
        if effective > today:
            raise ValueError('Future RBA effective date in published table: '+str(effective))
        day = effective.isoformat()
        if day in observed and observed[day] != (level, change):
            raise ValueError('Conflicting official rates on '+day)
        observed[day] = (level, change)
    # Range starts before our 10Y window. Collect from 2015 onward only;
    # keeps daily chart stable and avoids pretending rate changes are trades.
    events = [(day, *observed[day]) for day in sorted(observed) if day >= '2015-01-01']
    if len(events) < 20:
        raise ValueError('RBA history too short; parser or source layout may have changed: '+str(len(events)))
    first, last = dt.date.fromisoformat(events[0][0]), dt.date.fromisoformat(events[-1][0])
    observed_stamp = re.search(r'ML_RBA_OBS_ASOF=(\d{4}-\d{2}-\d{2})', body)
    if observed_stamp:
        observed_asof = dt.date.fromisoformat(observed_stamp.group(1))
        if observed_asof < last or (today - observed_asof).days > 35 or observed_asof > today:
            raise ValueError('RBA F1 daily source is stale or inconsistent: '+str(observed_asof))
    if (last - first).days < 3650 or (not observed_stamp and (today - last).days > 185):
        raise ValueError('RBA 10Y coverage / last decision freshness validation failed: '+str(first)+' to '+str(last))
    for prior, current in zip(events, events[1:]):
        if abs((current[1] - prior[1]) - current[2]) > .011:
            raise ValueError('RBA published policy change does not match successive target: '+current[0])
    points = [{'date': date, 'value': round(value, 4)} for date, value, _ in events]
    change = next(({'date': curr[0], 'before': prev[1], 'after': curr[1],
                    'change_bp': round((curr[1]-prev[1])*100, 2)}
                  for prev, curr in zip(events, events[1:]) if abs(curr[1]-prev[1]) > 1e-9), None)
    # Actual last change, not the first in historical chronology.
    for prev, curr in zip(events, events[1:]):
        if abs(curr[1] - prev[1]) > 1e-9:
            change = {'date':curr[0], 'before':prev[1], 'after':curr[1],
                      'change_bp':round((curr[1]-prev[1])*100,2)}
    source_name = 'Reserve Bank of Australia, F1 Cash Rate Target (effective changes)' if observed_stamp else 'Reserve Bank of Australia, Cash Rate Target (published effective dates)'
    return {'series':'RBA_POLICY','country':'AU',
            'source':source_name,
            'source_url':'https://www.rba.gov.au/statistics/tables/' if observed_stamp else URL,
            'data_delivery':('DBnomics RBA-series mirror' if 'ML_RBA_VIA=DBNOMICS' in body else 'RBA direct'),
            'observation_as_of':observed_stamp.group(1) if observed_stamp else None,
            'frequency':'policy_effective_dates',
            'as_of':points[-1]['date'],'points':points,'last_change':change}


def read_url(url, *, mime='text/html', limit=5_000_000):
    """Best-effort HTTPS retrieval. Never ignore TLS errors or change the provider."""
    req = Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (compatible; MarketLensDashboard/4.24.1; data-research)',
        'Accept': mime,
    })
    try:
        with urlopen(req, timeout=25) as response:
            if response.status != 200:
                raise RuntimeError('HTTP status '+str(response.status))
            raw = response.read(limit + 1)
    except Exception as e:
        cmd = ['curl','-fLsS','--connect-timeout','12','--max-time','40',
               '--retry','1','-A','Mozilla/5.0 (compatible; MarketLensDashboard/4.24.1)',url]
        try:
            raw = subprocess.run(cmd, check=True, capture_output=True, timeout=95).stdout
        except Exception as e2:
            raise RuntimeError(f'HTTPS download blocked or failed ({url}): urllib {type(e).__name__}; curl {type(e2).__name__}') from e2
    if len(raw) > limit:
        raise ValueError('Too large source file ('+url+')')
    return raw.decode('utf-8-sig')


def parse_rba_f1_csv(body):
    """Official RBA F1 daily CSV: find series by *identifier*, never by guessed column."""
    raw = list(csv.reader(io.StringIO(body)))
    series_idx = None
    for row in raw[:30]:
        if 'FIRMMCRTD' in row:
            series_idx = row.index('FIRMMCRTD')
            break
    if series_idx is None:
        raise ValueError('Official RBA F1 series FIRMMCRTD missing from CSV header')
    daily=[]
    for row in raw:
        if len(row)<=series_idx:
            continue
        date_s=row[0].strip()
        d=None
        for fmt in ('%d-%b-%Y','%d/%m/%Y','%Y-%m-%d','%d %b %Y','%d-%m-%Y'):
            try: d=dt.datetime.strptime(date_s,fmt).date(); break
            except ValueError: pass
        if d is None: continue
        val_s=row[series_idx].strip().replace(',','')
        if not val_s or val_s.upper() in ('NA','N/A','-'): continue
        try: value=float(val_s)
        except ValueError: continue
        daily.append((d,value))
    return daily


def parse_dbnomics_response(body):
    obj=json.loads(body)
    series=obj.get('series',{})
    docs=series.get('docs',[]) if isinstance(series,dict) else []
    if not docs: raise ValueError('DBnomics RBA/F1/FIRMMCRTD series missing')
    doc=docs[0]
    if doc.get('series_code') not in (None,'FIRMMCRTD') or doc.get('dataset_code') not in (None,'F1') or doc.get('provider_code') not in (None,'RBA'):
        raise ValueError('DBnomics returned unexpected RBA series')
    periods=doc.get('period',[])
    values=doc.get('value',[])
    if len(periods)<2500 or len(periods)!=len(values):
        raise ValueError('DBnomics RBA daily observations missing or incomplete')
    daily=[]
    for day,v in zip(periods,values):
        try:
            date=dt.date.fromisoformat(str(day))
            value=float(v)
        except (TypeError,ValueError): continue
        daily.append((date,value))
    return daily


def daily_to_effective_html(daily, via):
    """Keep only *observed* rate-change days; no invented daily observations."""
    if not daily: raise ValueError('Empty RBA daily observations')
    today=dt.datetime.now(dt.timezone.utc).date()
    records={}
    for date,value in daily:
        if not math.isfinite(value) or value<0 or value>20 or date>today:
            raise ValueError('Bad RBA F1 target observation: '+str(date))
        if date in records and records[date]!=value:
            raise ValueError('Conflicting RBA F1 daily observation: '+str(date))
        records[date]=value
    daily=sorted(records.items())
    last_obs=daily[-1][0]
    if (today-last_obs).days>35:
        raise ValueError(f'RBA F1 upstream mirror too stale: last daily value {last_obs} (today {today})')
    if daily[0][0]>dt.date(2015,1,10):
        raise ValueError('RBA F1 cannot cover 2015 history')
    # Protect against serving a stale or wrong RBA series at the 2026-11 pivot.
    # Future updates continue to be accepted automatically.
    if today>=dt.date(2026,12,7):
        old=[v for d,v in daily if d==dt.date(2026,11,4)]
        if old and abs(old[0]-4.85)>0.001:
            raise ValueError('RBA F1 historical cross-check mismatched 4 Nov 2026')
        if not old and daily[-1][0]>=dt.date(2026,11,4):
            raise ValueError('RBA F1 daily source missing 4 Nov 2026 cross-check')
    events=[]
    previous=None
    for date,value in daily:
        if previous is None:
            # This is an actual RBA observation used as the historical anchor.
            events.append((date,0.0,value))
        elif abs(value-previous)>1e-8:
            events.append((date,round(value-previous,4),value))
        previous=value
    if len([1 for date,_,_ in events if date>=dt.date(2015,1,1)])<20:
        raise ValueError('Too few RBA target changes; F1 source likely malformed')
    rows=''.join('<tr><td>'+d.strftime('%-d %b %Y')+'</td><td>'+f'{change:+.4f}'+'</td><td>'+f'{value:.4f}'+'</td></tr>'
                 for d,change,value in events)
    # This is only an internal transport for the existing strict table parser.
    # The observed anchor predates 2015 and is filtered out; no hold meetings invented.
    return ('<html><body><h1>Cash Rate Target</h1><!-- ML_RBA_OBS_ASOF='+last_obs.isoformat()+
            ' ML_RBA_VIA='+via+' --> <table>'+rows+'</table></body></html>')


def download():
    failures=[]
    # 1. Original official effective-date table (all decisions, including holds).
    try:
        body=read_url(URL)
        parse_html(body)  # validate before choosing any source
        print('Source: RBA official effective-date webpage')
        return body
    except Exception as e:
        failures.append('RBA webpage: '+str(e))
    # 2. Official RBA F1 CSV — *target* FIRMMCRTD, NOT the overnight AONIA cash rate.
    csv_url='https://www.rba.gov.au/statistics/tables/csv/f1-data.csv'
    try:
        body=daily_to_effective_html(parse_rba_f1_csv(read_url(csv_url,mime='text/csv')),'RBA_CSV')
        parse_html(body)
        print('Source: RBA official daily F1 table (policy target change dates)')
        return body
    except Exception as e:
        failures.append('RBA CSV: '+str(e))
    # 3. RBA-published F1 series mirrored by DBnomics (not a new statistical source).
    api='https://api.db.nomics.world/v22/series/RBA/F1/FIRMMCRTD?observations=1'
    try:
        body=daily_to_effective_html(parse_dbnomics_response(read_url(api,mime='application/json',limit=8_000_000)),'DBNOMICS')
        parse_html(body)
        print('Source: RBA official F1 target series via DBnomics mirror (freshness-checked)')
        return body
    except Exception as e:
        failures.append('DBnomics RBA mirror: '+str(e))
    raise RuntimeError('RBA official policy data unavailable; existing JSON preserved. Details:\n  - '+'\n  - '.join(failures))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check-html', type=Path, help='Parse a local HTML fixture without writing data')
    args = ap.parse_args()
    body = args.check_html.read_text(encoding='utf-8') if args.check_html else download()
    obj = parse_html(body)
    print(f"RBA verified: {len(obj['points'])} effective-date rows, "
          f"{obj['points'][0]['date']} to {obj['as_of']}, rate={obj['points'][-1]['value']:.2f}%")
    if args.check_html:
        print('Check-only: no JSON written'); return
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding='utf-8'))
        if old.get('series') == 'RBA_POLICY' and old.get('points') == obj['points']:
            print('No change: keeping verified RBA JSON'); return
        old_points = old.get('points')
        if isinstance(old_points, list) and old_points:
            # Do not silently replace more recent observations with older source data.
            if old_points[-1].get('date','') > obj['as_of']:
                raise ValueError('RBA source older than existing verified JSON: preserve old data')
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUT.parent,
                                     suffix='.tmp',delete=False) as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':'))
        f.write('\n')
        temp = Path(f.name)
    temp.replace(OUT)
    print('Saved official RBA policy effective-date history to',OUT)

if __name__ == '__main__':
    main()
