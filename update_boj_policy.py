#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Japan daily BOJ policy rate reported by BOJ to BIS (WS_CBPOL, D.JP).

This is the policy-rate series, NOT the TONA traded interbank rate.
Fail closed: on HTTP/parse/validation error, retain last verified JSON.
Official reference: https://data.bis.org/topics/CBPOL/BIS%2CWS_CBPOL%2C1.0/D.JP
Data may have a publication lag; as_of is the LAST REPORTED OBSERVATION DATE.
"""
from __future__ import annotations
import csv
import datetime as dt
import io
import json
import math
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'data' / 'boj_policy.json'
BASES = [
    'https://stats.bis.org/api/v2/data/dataflow/BIS/WS_CBPOL/1.0/D.JP',
    'https://stats.bis.org/api/v1/data/WS_CBPOL/D.JP/all',
]

def download(base, fmt):
    url = base + '?' + urlencode({'startPeriod': '2015-01-01', 'format': fmt})
    args = ['curl','-fLsS','--connect-timeout','15','--max-time','90',
            '--retry','2','--retry-delay','2','-H',
            'Accept: application/vnd.sdmx.data+csv;version=2.0.0, text/csv, */*',url]
    r = subprocess.run(args, capture_output=True, timeout=240)
    if r.returncode:
        raise RuntimeError('BIS API curl error %s: %s' % (r.returncode, r.stderr.decode(errors='replace')[:160]))
    return r.stdout.decode('utf-8-sig')

def parse_csv(body):
    lines = body.splitlines()
    # BIS SDMX CSV must contain TIME_PERIOD + OBS_VALUE columns. Reject XML/HTML/errors.
    start = next((i for i, line in enumerate(lines[:60])
                  if 'TIME_PERIOD' in line.upper() and 'OBS_VALUE' in line.upper()), None)
    if start is None:
        raise ValueError('BIS CSV header TIME_PERIOD/OBS_VALUE not found')
    reader = csv.DictReader(io.StringIO('\n'.join(lines[start:])))
    fields = {str(x).strip().strip('"').upper():x for x in (reader.fieldnames or [])}
    date_col = fields.get('TIME_PERIOD')
    value_col = fields.get('OBS_VALUE')
    area_col = fields.get('REF_AREA')
    freq_col = fields.get('FREQ')
    if not date_col or not value_col:
        raise ValueError('BIS date/value columns missing')
    items = {}
    for r in reader:
        if area_col and str(r.get(area_col) or '').strip().upper() not in ('JP','JAPAN'):
            continue
        if freq_col and str(r.get(freq_col) or '').strip().upper() not in ('D','DAILY'):
            continue
        date = str(r.get(date_col) or '').strip()
        raw = str(r.get(value_col) or '').strip()
        try:
            parsed = dt.date.fromisoformat(date)
            val = float(raw)
        except (ValueError, TypeError):
            continue
        if parsed > dt.datetime.now(dt.timezone.utc).date() or not math.isfinite(val) or not -5 <= val <= 30:
            raise ValueError('BIS policy observation out of range: %s %s' % (date, raw))
        if date in items and abs(items[date] - val) > 1e-9:
            raise ValueError('Conflicting observations at same date: '+date)
        items[date] = val
    points = [{'date':day,'value':round(items[day],6)} for day in sorted(items)]
    if len(points)<200:
        raise ValueError('Too few BIS daily observations: %d' % len(points))
    latest = dt.date.fromisoformat(points[-1]['date'])
    if (dt.datetime.now(dt.timezone.utc).date()-latest).days>45:
        raise ValueError('BIS policy-rate series too old: '+str(latest))
    return points

def main():
    errors = []
    points = None
    for base in BASES:
        for fmt in ('csv', 'csvfile'):
            try:
                points = parse_csv(download(base,fmt))
                print('BIS Japan daily policy-rate observations validated:',base,fmt)
                break
            except Exception as exc:
                errors.append('%s / %s: %s' % (base, fmt, exc))
        if points is not None:
            break
    if points is None:
        raise RuntimeError('BIS policy-rate download failed; preserved old JSON. Details: '+' | '.join(errors)[-800:])
    result = {
      'series':'BOJ_POLICY','country':'JP',
      'source':'Bank for International Settlements (BIS), WS_CBPOL D.JP; Bank of Japan-reported',
      'source_url':'https://data.bis.org/topics/CBPOL/BIS%2CWS_CBPOL%2C1.0/D.JP',
      'as_of':points[-1]['date'],'points':points
    }
    if OUT.exists():
        old=json.loads(OUT.read_text(encoding='utf-8'))
        if old.get('series')=='BOJ_POLICY' and old.get('points')==points:
            print('No change: BOJ policy rate',result['as_of'],points[-1]['value'],'%');return
    OUT.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUT.parent,suffix='.tmp',delete=False) as f:
        json.dump(result,f,ensure_ascii=False,separators=(',',':'))
        f.write('\n')
        temp=Path(f.name)
    temp.replace(OUT)
    print('Success: BOJ policy rate',result['as_of'],points[-1]['value'],'%',len(points),'observations')

if __name__ == '__main__':
    main()
