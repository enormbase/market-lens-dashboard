#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.5 — Bundesbank current 10-year Federal bond (Bund) yield.

Official series: BBSSY.D.REN.EUR.A630.000000WT1010.A
Source: https://www.bundesbank.de/en/statistics/money-and-capital-markets/interest-rates-and-yields/daily-yields-of-current-federal-securities-772220

--check: online read-only fetch, verification, and comparison with saved JSON.
--apply: same validation, then atomic write only when observations change.
--validate-local: offline file validation.
No synthetic data, no interpolation, no deletion of previously verified dates.
"""
from __future__ import annotations
import argparse
import csv
import io
import json
import math
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

SERIES_KEY = 'BBSSY.D.REN.EUR.A630.000000WT1010.A'
TIME_KEY = 'D.REN.EUR.A630.000000WT1010.A'
URL = ('https://api.statistiken.bundesbank.de/rest/data/BBSSY/' + TIME_KEY
       + '?format=sdmx_csv&startPeriod=2015-01-01')
OUTPUT = Path('data/bund10.json')
MIN_ROWS = 1200

def valid_date(s):
    if not isinstance(s, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', s):
        return False
    try:
        return date.fromisoformat(s).isoformat() == s
    except ValueError:
        return False

def verify(doc):
    if not isinstance(doc, dict) or any((doc.get(k) != v for k, v in {
        'series': 'BUND10', 'country': 'DE', 'series_key': SERIES_KEY,
        'frequency': 'daily_businessweek', 'unit': 'percent_per_annum',
    }.items())):
        raise ValueError('Bundesbank series identity or unit mismatch')
    points = doc.get('points')
    if not isinstance(points, list) or len(points) < MIN_ROWS:
        raise ValueError('Insufficient official historical observations; not saving')
    previous = ''
    for item in points:
        if not isinstance(item, dict) or not valid_date(item.get('date')):
            raise ValueError('Invalid official date')
        day = item['date']
        if day <= previous or day > date.today().isoformat():
            raise ValueError('Duplicate, unordered, or future observation')
        v = item.get('value')
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not -15 <= v <= 25:
            raise ValueError('Invalid or out-of-range Bundesbank yield')
        previous = day
    if points[0]['date'] > '2018-01-01' or doc.get('as_of') != previous:
        raise ValueError('Historical coverage or latest observation mismatch')
    return points

def fetch():
    req = urllib.request.Request(URL, headers={
        'Accept': 'text/csv,application/vnd.sdmx.csv,text/plain;q=0.9,*/*;q=0.5',
        'User-Agent': 'Mozilla/5.0 (compatible; MarketLens/4.24.5)',
    })
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read()
    except Exception as first:
        cmd = ['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '80',
               '--retry', '2', '--retry-delay', '2', URL]
        try:
            raw = subprocess.run(cmd, check=True, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=180).stdout
        except Exception as second:
            raise RuntimeError(f'Official Bundesbank API unavailable (urllib: {first}; curl: {second}); verified JSON retained') from second
    if not raw or len(raw) > 15_000_000:
        raise ValueError('Official API response empty or unexpectedly large')
    return raw.decode('utf-8-sig', errors='strict')

def parse_csv(source):
    if source.lstrip().startswith(('<', '{', '[', '<!DOCTYPE')):
        raise ValueError('Received an HTML/error/JSON page, not Bundesbank SDMX CSV')
    # Bundesbank SDMX-CSV commonly uses semicolons (not commas).
    # Accept either official CSV delimiter without guessing observation values.
    rows = None
    header_index = None
    for delimiter in (';', ','):
        candidate_rows = list(csv.reader(io.StringIO(source), delimiter=delimiter))
        candidate_header = next((i for i, row in enumerate(candidate_rows[:40])
                                 if 'TIME_PERIOD' in row and 'OBS_VALUE' in row), None)
        if candidate_header is not None:
            rows, header_index = candidate_rows, candidate_header
            break
    if rows is None:
        sample = [line[:160] for line in source.splitlines()[:3]]
        raise ValueError('Bundesbank CSV missing TIME_PERIOD/OBS_VALUE columns; response begins: '
                         + repr(sample))
    header = rows[header_index]
    ix_date, ix_value = header.index('TIME_PERIOD'), header.index('OBS_VALUE')
    # An exact key is requested; fail closed if an unexpected series key is returned.
    ix_key = next((header.index(k) for k in ('KEY', 'SERIES_KEY', 'TS_ID') if k in header), None)
    observations = {}
    for row in rows[header_index + 1:]:
        if not row or len(row) <= max(ix_date, ix_value):
            continue
        day = row[ix_date].strip()
        raw = row[ix_value].strip()
        if not valid_date(day):
            continue
        if ix_key is not None and len(row) > ix_key:
            key = row[ix_key].strip()
            if key and SERIES_KEY not in key and TIME_KEY not in key:
                raise ValueError('Unexpected foreign series key in Bundesbank response')
        if raw in ('', '.', '-', 'NaN', 'null'):
            continue  # Officially missing observation; never invent one.
        try:
            val = float(raw)
        except ValueError as exc:
            raise ValueError(f'Non-numeric Bundesbank observation on {day}: {raw!r}') from exc
        if not math.isfinite(val) or not -15 <= val <= 25:
            raise ValueError('Invalid Bundesbank yield from API')
        if day in observations and abs(observations[day] - val) > 1e-10:
            raise ValueError('Contradictory official observations on ' + day)
        observations[day] = val
    points = [{'date': d, 'value': observations[d]} for d in sorted(observations)]
    doc = {
        'series': 'BUND10', 'country': 'DE', 'source': 'Deutsche Bundesbank',
        'series_key': SERIES_KEY, 'frequency': 'daily_businessweek',
        'unit': 'percent_per_annum', 'as_of': points[-1]['date'] if points else None,
        'points': points,
    }
    verify(doc)
    return doc

def load_existing(path):
    if not path.exists():
        return None
    old = json.loads(path.read_text(encoding='utf-8'))
    verify(old)
    return old

def ensure_no_deletion(new, old):
    if not old:
        return
    newer = {p['date']: p['value'] for p in new['points']}
    absent = [p['date'] for p in old['points'] if p['date'] not in newer]
    if absent:
        raise ValueError('Official response omitted previously verified dates (' + ', '.join(absent[:8]) + '); old JSON retained')
    if new['as_of'] < old['as_of']:
        raise ValueError('Official response is older than verified JSON; preserved')

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--validate-local', action='store_true')
    ap.add_argument('--output', type=Path, default=OUTPUT)
    args = ap.parse_args()
    if args.validate_local:
        doc = load_existing(args.output)
        if not doc:
            raise SystemExit('Local verified Bund JSON not found')
        print(f'LOCAL OK: {len(doc["points"])} daily observations, {doc["points"][0]["date"]} ~ {doc["as_of"]}, {doc["points"][-1]["value"]:.3f}%')
        return
    doc = parse_csv(fetch())
    old = load_existing(args.output)
    ensure_no_deletion(doc, old)
    print(f'Bundesbank official {SERIES_KEY}: {len(doc["points"])} observations, {doc["points"][0]["date"]} ~ {doc["as_of"]}, {doc["points"][-1]["value"]:.3f}%')
    if old and old['points'] == doc['points']:
        print('No source-observation changes; prior verified Bund JSON and mtime retained')
        return
    if args.check:
        print('READ-ONLY: validation passed. No JSON changed.')
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=args.output.parent,
                                     prefix='.bund10-', suffix='.tmp', delete=False) as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(',', ':'))
        fh.write('\n')
        tmp = Path(fh.name)
    try:
        tmp.replace(args.output)
    finally:
        tmp.unlink(missing_ok=True)
    print('Saved official Bundesbank observations to', args.output)

if __name__ == '__main__':
    main()
