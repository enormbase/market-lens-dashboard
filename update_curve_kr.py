#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens KR Treasury yield curve collector (ECOS 817Y002).

Two modes:
    python3 update_curve_kr.py --check    # read-only item discovery, sample permitted
    python3 update_curve_kr.py --collect  # requires ECOS_API_KEY environment variable

Never guesses item codes or synthetic yields. Only a complete set of eight
maturities from one ECOS table on matching dates is published.
No changes to any other data or site files.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
DEST = DATA / 'curve_kr.json'
BASE = 'https://ecos.bok.or.kr/api'
TABLE = '817Y002'
TENORS = ['1Y', '2Y', '3Y', '5Y', '10Y', '20Y', '30Y', '50Y']
ALLOWED_YEARS = {int(x[:-1]) for x in TENORS}

class CollectorError(RuntimeError):
    pass

def get_json(path, key):
    if not shutil.which('curl'):
        raise CollectorError('curl이 필요합니다. macOS 기본 터미널에서 확인해 주세요.')
    url = f'{BASE}/{path.format(key=key)}'
    # Do not print the URL: it contains the user's ECOS key.
    cmd = ['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '50', '--retry', '2', url]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise CollectorError('한국은행 ECOS 응답 시간 초과') from exc
    if p.returncode:
        raise CollectorError(f'ECOS 접속 실패: curl 종료코드 {p.returncode}; {p.stderr.decode(errors="replace")[:150]}')
    try:
        body = json.loads(p.stdout.decode('utf-8-sig'))
    except (UnicodeError, ValueError) as exc:
        raise CollectorError('ECOS 응답이 JSON이 아닙니다.') from exc
    if not isinstance(body, dict):
        raise CollectorError('ECOS 응답 형식 오류')
    if 'RESULT' in body:
        code = body['RESULT'].get('CODE', 'unknown')
        msg = body['RESULT'].get('MESSAGE', '')
        raise CollectorError(f'ECOS 오류 {code}: {msg}')
    return body

def fetch_items(key: str, *, sample: bool = False):
    """Discover metadata, avoid treating first-10-row sample as a complete table."""
    page_size = 10 if sample else 100
    rows = []
    for start in range(1, 501, page_size):
        end = start + page_size - 1
        d = get_json(f'StatisticItemList/{{key}}/json/kr/{start}/{end}/{TABLE}', key)
        section = d.get('StatisticItemList')
        if not isinstance(section, dict):
            raise CollectorError('ECOS StatisticItemList 응답에 항목 목록이 없습니다.')
        batch = section.get('row') or []
        if not isinstance(batch, list):
            raise CollectorError('ECOS 항목 데이터 오류')
        rows.extend(batch)
        total = int(section.get('list_total_count') or 0)
        if len(batch) < page_size or (total and end >= total):
            break
        if sample:
            # Demo/sample keys may be restricted to ten rows, even with offsets.
            # It is not safe to assume all eight maturities have been checked.
            break
    if not rows:
        raise CollectorError('ECOS 항목 메타데이터가 비어 있습니다.')
    return rows

def tenor_from_item(item):
    if item.get('CYCLE') != 'D':
        return None
    name = re.sub(r'\s+', '', str(item.get('ITEM_NAME', '')))
    if '물가' in name or '실질' in name:
        return None
    # Do not confuse other products (financial debentures, CD, bonds) with KTB.
    if '국고채' not in name and '국고채권' not in name:
        return None
    matches = re.findall(r'(\d+)년', name)
    if len(matches) != 1:
        return None
    y = int(matches[0])
    if y not in ALLOWED_YEARS:
        return None
    return f'{y}Y'

def build_item_map(rows):
    found = {}
    for r in rows:
        tenor = tenor_from_item(r)
        if not tenor:
            continue
        code = str(r.get('ITEM_CODE') or '').strip()
        if not code:
            continue
        previous = found.get(tenor)
        if previous and previous != code:
            raise CollectorError(f'{tenor}: 서로 다른 ECOS 코드가 검색됨. 이름 확인 필요')
        found[tenor] = code
    return found

def report(items, mapped, sample):
    print(f'한국은행 ECOS {TABLE} — 시장금리(일별) 항목 검사')
    print(f'조회된 세부 항목: {len(items)}개' + (' (sample: 처음 10개만, 전체 검증 아님)' if sample else ''))
    print('검증된 항목코드 (코드를 추측하지 않습니다):')
    for t in TENORS:
        print(f'  {t:>3}  {mapped.get(t) or "미확인"}')
    missing = [t for t in TENORS if t not in mapped]
    if missing:
        print('아직 확인하지 못한 만기:', ', '.join(missing))
    else:
        print('8개 만기의 공식 항목코드가 모두 확인됐습니다.')
    return missing

def parse_observations(rows, code, today):
    results = {}
    for r in rows:
        day = str(r.get('TIME', '')).strip()
        if not re.fullmatch(r'\d{8}', day):
            continue
        if r.get('ITEM_CODE1') and str(r['ITEM_CODE1']) != code:
            continue
        try:
            date = dt.datetime.strptime(day, '%Y%m%d').date()
            v = float(str(r.get('DATA_VALUE', '')).replace(',', '').strip())
        except (ValueError, OverflowError):
            continue
        if date > today or not math.isfinite(v) or v < -5 or v > 30:
            continue
        results[date.isoformat()] = round(v, 5)
    return results

def read_existing():
    if not DEST.exists():
        return {}
    doc = json.loads(DEST.read_text(encoding='utf-8'))
    if doc.get('country') != 'KR' or doc.get('series') != 'KR_CURVE':
        raise CollectorError('기존 한국 수익률곡선 JSON 식별자가 다릅니다. 덮어쓰지 않습니다.')
    stored = {t:{} for t in TENORS}
    for r in doc.get('snapshots', []):
        date = r.get('date')
        try:
            dt.date.fromisoformat(date)
        except (TypeError, ValueError):
            continue
        for t in TENORS:
            val = r.get('rates', {}).get(t)
            if isinstance(val, (float, int)) and math.isfinite(val) and -5 <= val <= 30:
                stored[t][date] = float(val)
    # Independent histories supplement (never replace) validated curve snapshots.
    for tenor, entries in (doc.get('tenor_history') or {}).items():
        if tenor not in stored or not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            date = item.get('date')
            value = item.get('value')
            try:
                if not isinstance(date, str) or dt.date.fromisoformat(date).isoformat() != date:
                    continue
            except ValueError:
                continue
            if (isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value) and -5 <= value <= 30):
                stored[tenor][date] = float(value)
    return stored

def fetch_observations(key, code, from_date, today):
    data = {}
    for year in range(from_date.year, today.year + 1):
        a = max(from_date, dt.date(year, 1, 1)).strftime('%Y%m%d')
        b = min(today, dt.date(year, 12, 31)).strftime('%Y%m%d')
        try:
            d = get_json(f'StatisticSearch/{{key}}/json/kr/1/600/{TABLE}/D/{a}/{b}/{code}', key)
        except CollectorError as exc:
            # A historical tenor may not have existed yet. ECOS INFO-200 is
            # strictly 'no observations'; all other errors still abort safely.
            if str(exc).startswith('ECOS 오류 INFO-200:'):
                print(f'    {year} / {code}: 해당 연도 공식 관측치 없음 (INFO-200)')
                continue
            raise
        payload = d.get('StatisticSearch')
        if not isinstance(payload, dict):
            raise CollectorError('ECOS StatisticSearch 응답을 해석할 수 없습니다.')
        total = int(payload.get('list_total_count') or 0)
        if total > 600:
            raise CollectorError(f'연도 {year} / 항목 {code}: 결과 {total}건으로 600건 한도 초과')
        rows = payload.get('row') or []
        if not isinstance(rows, list):
            raise CollectorError('ECOS 시계열 자료 형식 오류')
        data.update(parse_observations(rows, code, today))
    return data

def build_curve(tenor_series, today):
    common = set.intersection(*(set(tenor_series[t]) for t in TENORS))
    if len(common) < 10:
        raise CollectorError('8개 만기의 공통 관측일이 10일 미만이라 곡선을 만들 수 없습니다.')
    latest = max(common)
    if (today - dt.date.fromisoformat(latest)).days > 15:
        raise CollectorError(f'공통 최신 관측일이 15일 이상 지났습니다: {latest}')
    snapshots = [{'date': date,
                  'rates': {tenor: tenor_series[tenor][date] for tenor in TENORS}}
                 for date in sorted(common)]
    return {
        'series': 'KR_CURVE', 'country': 'KR',
        'source': 'Bank of Korea ECOS, market interest rates (daily), 817Y002',
        'source_url': 'https://ecos.bok.or.kr/',
        'tenors': TENORS, 'as_of': latest, 'snapshots': snapshots,
    }

def collect(key, mapped, today):
    prev = read_existing()
    # Backfill only once. A durable metadata marker distinguishes a completed
    # historical query from sources that legitimately lack 10 years of data.
    # The observation schema (snapshots/rates), tenors and latest guard stay intact.
    previous_doc = json.loads(DEST.read_text(encoding='utf-8')) if DEST.exists() else {}
    history_start = dt.date(today.year - 11, 1, 1)
    history_checked = str(previous_doc.get('history_checked_from') or '').strip()
    tenor_history_checked = str(previous_doc.get('tenor_history_checked_from') or '').strip()
    if not history_checked or not tenor_history_checked:
        # Re-query older observations once; V4.19.2 previously discarded
        # pre-2021 values when intersecting all eight tenors.
        start = history_start
        print(f'한국 국고채 만기별 독립 과거 자료 조회: {start}부터 (ECOS)')
    elif prev:
        last = max(next(iter(prev.values())).keys(), default=None)
        if last:
            start = max(dt.date(today.year - 2, 1, 1),
                        dt.date.fromisoformat(last) - dt.timedelta(days=45))
        else:
            start = dt.date(today.year - 2, 1, 1)
    else:
        start = dt.date(today.year - 2, 1, 1)
    grouped = {}
    for tenor in TENORS:
        current = fetch_observations(key, mapped[tenor], start, today)
        if not current:
            raise CollectorError(f'{tenor}: 공식 일별 관측치가 없습니다. 저장하지 않습니다.')
        result = dict(prev.get(tenor, {}))
        result.update(current)
        grouped[tenor] = result
        print(f'  {tenor}: 이번 조회 {len(current)}건 / 합계 {len(result)}건')
    doc = build_curve(grouped, today)
    # 'checked' indicates the source was queried, not that all 8 maturities
    # contain ten years. Never fabricate unavailable older tenor values.
    doc['history_checked_from'] = history_checked or history_start.isoformat()
    # Each maturity keeps its own real observations; snapshots remain the
    # unchanged intersection of all eight maturities for the yield curve.
    doc['tenor_history'] = {
        t: [{'date': day, 'value': val} for day, val in sorted(grouped[t].items())]
        for t in TENORS
    }
    doc['tenor_history_checked_from'] = tenor_history_checked or history_start.isoformat()
    if DEST.exists():
        old = json.loads(DEST.read_text(encoding='utf-8'))
        if (old.get('snapshots') == doc['snapshots']
                and old.get('history_checked_from') == doc['history_checked_from']
                and old.get('tenor_history') == doc['tenor_history']
                and old.get('tenor_history_checked_from') == doc['tenor_history_checked_from']):
            print('변경 없음: 새 공통 관측치가 없어 기존 JSON 유지')
            return
    DATA.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                     dir=DATA, suffix='.tmp', delete=False) as f:
        json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
        f.write('\n')
        temp = Path(f.name)
    temp.replace(DEST)
    print(f'성공: {DEST} 저장 / 공통 최신 관측일 {doc["as_of"]} / {len(doc["snapshots"])}일')

def main(argv=None):
    ap = argparse.ArgumentParser(description='한국 ECOS 국고채 수익률곡선 8개 만기 공식 수집')
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--check', action='store_true', help='ECOS 항목코드 검사. 기존 파일 수정 없음')
    group.add_argument('--collect', action='store_true', help='검증 후 한국 수익률곡선 JSON 저장')
    args = ap.parse_args(argv)
    raw_key = os.environ.get('ECOS_API_KEY', '').strip()
    if args.collect and (not raw_key or raw_key.lower() == 'sample'):
        raise CollectorError('실제 수집에는 ECOS_API_KEY가 필요합니다. 공식 한국은행 API 인증키를 환경변수로 설정해 주세요.')
    sample = not bool(raw_key)
    key = raw_key if raw_key else 'sample'
    items = fetch_items(key, sample=sample)
    mapped = build_item_map(items)
    missing = report(items, mapped, sample)
    if args.check:
        print('검사 모드 완료: 파일을 변경하지 않았습니다.')
        return 0
    if missing:
        raise CollectorError('8개 만기의 공식 통계코드를 모두 확인하지 못해 수집을 중단합니다.')
    now = dt.datetime.now(ZoneInfo('Asia/Seoul')).date()
    collect(key, mapped, now)
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (CollectorError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print('수집 중단:', exc, file=sys.stderr)
        print('기존 data/curve_kr.json이 있다면 그대로 보존됐습니다.', file=sys.stderr)
        sys.exit(1)
