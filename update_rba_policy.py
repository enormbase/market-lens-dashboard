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
from zoneinfo import ZoneInfo

def rba_today():
    return dt.datetime.now(ZoneInfo("Australia/Sydney")).date()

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
    today = today or rba_today()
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
        if observed_asof < last or (today - observed_asof).days > 7 or observed_asof > today:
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
    today=rba_today()
    records={}
    for date,value in daily:
        if not math.isfinite(value) or value<0 or value>20 or date>today:
            raise ValueError('Bad RBA F1 target observation: '+str(date))
        if date in records and records[date]!=value:
            raise ValueError('Conflicting RBA F1 daily observation: '+str(date))
        records[date]=value
    daily=sorted(records.items())
    last_obs=daily[-1][0]
    if (today-last_obs).days>7:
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


# ML_V430711: a published policy-event date is not an F1 observation date.
# F1 only supplies actual change dates, never reconstructed hold meetings.
MAX_F1_AGE_DAYS = 7


def validate_history(obj, today):
    if not isinstance(obj, dict) or any(obj.get(k)!=v for k,v in {
        'series':'RBA_POLICY','country':'AU','frequency':'policy_effective_dates'}.items()):
        raise ValueError('RBA history identity mismatch')
    rows=obj.get('points')
    if not isinstance(rows,list) or len(rows)<20:
        raise ValueError('RBA history missing or too short')
    previous=''
    for p in rows:
        d=p['date']; v=p['value']
        if (not isinstance(d,str) or dt.date.fromisoformat(d).isoformat()!=d or
                d<=previous or d>str(today) or type(v) not in (int,float) or
                not math.isfinite(v) or not 0<=v<=20):
            raise ValueError('RBA invalid saved history date/rate')
        previous=d
    if obj.get('as_of')!=previous or (dt.date.fromisoformat(previous)-dt.date.fromisoformat(rows[0]['date'])).days<3650:
        raise ValueError('RBA history chronology/coverage mismatch')
    for key in ('observation_as_of','last_f1_observation_as_of'):
        stamp=obj.get(key)
        if stamp is not None:
            if not isinstance(stamp,str) or str(dt.date.fromisoformat(stamp))!=stamp or stamp>str(today):
                raise ValueError('RBA invalid F1 observation watermark')
            if key=='observation_as_of' and stamp<previous:
                raise ValueError('RBA F1 observation predates event history')
    if obj.get('last_change')!=last_change_of(rows):
        raise ValueError('RBA last change metadata mismatch')
    return rows


def last_change_of(rows):
    last=None
    for a,b in zip(rows,rows[1:]):
        if abs(b['value']-a['value'])>1e-8:
            last={'date':b['date'],'before':a['value'],'after':b['value'],
                  'change_bp':round((b['value']-a['value'])*100,2)}
    return last


def reconcile(old, candidate, today, daily=None):
    """Preserve saved real events; compare source history before any write."""
    newrows=validate_history(candidate,today)
    obs=candidate.get('observation_as_of')
    if obs:
        if daily is None:
            raise ValueError('RBA F1 raw observation evidence missing')
        evidence={str(d):v for d,v in daily}
        if not evidence or max(evidence)!=obs:
            raise ValueError('RBA F1 raw observation date mismatch')
        if (today-dt.date.fromisoformat(obs)).days>MAX_F1_AGE_DAYS:
            raise ValueError('RBA F1 raw observation stale: '+obs)
    if old is None:
        return candidate
    oldrows=validate_history(old,today)
    last=old['as_of']; first=oldrows[0]['date']
    watermark=max(last,old.get('observation_as_of') or last,old.get('last_f1_observation_as_of') or last)
    if newrows[0]['date']>first:
        raise ValueError('RBA source does not cover existing history start')
    # Compare exact historical change dates and levels; a mere current-rate
    # match cannot establish that the intervening history is correct.
    def signature(rows):
        return [(b['date'],a['value'],b['value']) for a,b in zip(rows,rows[1:])
                if first<b['date']<=last and abs(a['value']-b['value'])>1e-8]
    if signature(oldrows)!=signature(newrows):
        raise ValueError('RBA historical change sequence conflicts; preserve saved history')
    at_first=[p['value'] for p in newrows if p['date']<=first]
    if not at_first or abs(at_first[-1]-oldrows[0]['value'])>1e-8:
        raise ValueError('RBA historical initial rate conflicts')
    if any(last<b['date']<=watermark and abs(a['value']-b['value'])>1e-8 for a,b in zip(newrows,newrows[1:])):
        raise ValueError('RBA new change conflicts with earlier verified observation watermark')
    old_by_date={p['date']:p['value'] for p in oldrows}
    new_by_date={p['date']:p['value'] for p in newrows}
    if obs:
        if obs<watermark:
            raise ValueError('RBA F1 raw observation older than verified evidence: '+obs+' < '+watermark)
        # Match actual raw F1 observations to every prior published record
        # for which F1 has an observation; absence is never fabricated.
        for d,v in old_by_date.items():
            if d in evidence and abs(evidence[d]-v)>1e-8:
                raise ValueError('RBA F1 raw rate conflicts on saved record '+d)
        if last not in evidence:
            raise ValueError('RBA F1 missing raw observation on latest saved event '+last)
        # Prevent a sparse or incomplete tail from masquerading as a fresh feed.
        tail=sorted(dt.date.fromisoformat(d) for d in evidence if d>=last)
        if any((b-a).days>7 for a,b in zip(tail,tail[1:])):
            raise ValueError('RBA F1 recent raw observation gap exceeds seven days')
        merged=oldrows+[p for p in newrows if p['date']>last]
        result=dict(old)
        if len(merged)>len(oldrows):
            result.update(source='Reserve Bank of Australia, published effective dates and F1 target changes',
                          source_url=URL, data_delivery='Preserved verified history + '+candidate['data_delivery'])
        result.update(points=merged,as_of=merged[-1]['date'],last_change=last_change_of(merged),
                      observation_as_of=obs,last_f1_observation_as_of=obs,
                      verification_source=candidate['source'],verification_source_url=candidate['source_url'],
                      verification_delivery=candidate['data_delivery'])
        print(f'RBA F1 raw observation {obs}; latest change/record {candidate["as_of"]}; preserved {len(oldrows)} saved rows; appended {len(merged)-len(oldrows)} actual changes')
    else:
        if candidate['as_of']<last or any(d not in new_by_date or abs(new_by_date[d]-v)>1e-8 for d,v in old_by_date.items()):
            raise ValueError('RBA direct table older or missing saved records; preserve history')
        result=dict(candidate)
        prior_f1=old.get('last_f1_observation_as_of') or old.get('observation_as_of')
        if prior_f1:
            result['last_f1_observation_as_of']=prior_f1
    validate_history(result,today)
    return result


def download(old=None, *, f1_only=False):
    failures=[]
    today=rba_today()
    csv_url='https://www.rba.gov.au/statistics/tables/csv/f1-data.csv'
    api='https://api.db.nomics.world/v22/series/RBA/F1/FIRMMCRTD?observations=1'
    for label,url,mime,parser,via in (
        ('RBA official effective-date webpage',URL,'text/html',None,None),
        ('RBA official daily F1 table',csv_url,'text/csv',parse_rba_f1_csv,'RBA_CSV'),
        ('RBA official F1 target series via DBnomics mirror',api,'application/json',parse_dbnomics_response,'DBNOMICS')):
        if f1_only and parser is None:
            continue
        try:
            raw=read_url(url,mime=mime,limit=8_000_000)
            daily=parser(raw) if parser else None
            body=daily_to_effective_html(daily,via) if parser else raw
            candidate=parse_html(body,today=today)
            obj=reconcile(old,candidate,today,daily)
            print('Source:',label)
            print('RBA raw F1 observation as_of:',candidate.get('observation_as_of') or 'not applicable (published event table)')
            return obj
        except Exception as exc:
            reason=label+': '+str(exc)
            failures.append(reason)
            print('Source rejected:',reason,flush=True)
    raise RuntimeError('RBA official policy data unavailable; existing JSON preserved. Details:\n  - '+'\n  - '.join(failures))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--check-html',type=Path,help='Parse a local HTML fixture without writing data')
    mode.add_argument('--check-live',action='store_true',help='Collect and reconcile official data without writing')
    mode.add_argument('--apply',action='store_true',help='Save verified data (default)')
    args=ap.parse_args()
    if args.check_html:
        obj=parse_html(args.check_html.read_text(encoding='utf-8'))
        print(f"RBA verified fixture: {len(obj['points'])} rows / {obj['as_of']}")
        print('Check-only: no JSON written');return
    old=json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else None
    if old is not None:validate_history(old,rba_today())
    obj=download(old)
    print(f"RBA verified: {len(obj['points'])} effective-date rows, {obj['points'][0]['date']} to {obj['as_of']}, rate={obj['points'][-1]['value']:.2f}%")
    print('RBA saved/proposed observation_as_of:',obj.get('observation_as_of'))
    if args.check_live:
        print('PASS: official live reconciliation; no JSON written');return
    if old==obj:
        print('No change: keeping verified RBA JSON');return
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUT.parent,suffix='.tmp',delete=False) as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':'))
        f.write('\n');temp=Path(f.name)
    temp.replace(OUT)
    print('Saved official RBA policy effective-date history to',OUT)

if __name__ == '__main__':
    main()
