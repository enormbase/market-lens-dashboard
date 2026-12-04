#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens: ECOS 817Y002 / D / 010101000, Korea overnight call rate.

Uses the existing ECOS_API_KEY secret. Never logs secret-bearing URLs.
Preserves an older verified file on any collector failure.
"""
from __future__ import annotations
import datetime as dt
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'data' / 'call_kr.json'
TABLE, ITEM = '817Y002', '010101000'
BASE = 'https://ecos.bok.or.kr/api/StatisticSearch'

class CollectionError(RuntimeError):
    pass

def request_json(url: str) -> dict:
    if not shutil.which('curl'):
        raise CollectionError('curl 실행 파일이 없습니다.')
    # Do not expose URL, because it embeds the user's ECOS key.
    cmd = ['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '50',
           '--retry', '2', '--retry-delay', '2', url]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise CollectionError('ECOS CALL_KR 연결 시간이 초과되었습니다.') from exc
    if proc.returncode:
        raise CollectionError(f'ECOS CALL_KR 연결 실패 (curl 종료코드 {proc.returncode})')
    try:
        payload = json.loads(proc.stdout.decode('utf-8-sig'))
    except (UnicodeError, ValueError) as exc:
        raise CollectionError('ECOS CALL_KR 응답이 올바른 JSON이 아닙니다.') from exc
    if not isinstance(payload, dict):
        raise CollectionError('ECOS CALL_KR 응답 형식 오류')
    if 'RESULT' in payload:
        result = payload['RESULT']
        raise CollectionError(f'ECOS CALL_KR 오류 {result.get("CODE", "unknown")}: '
                              f'{result.get("MESSAGE", "응답 오류")}')
    return payload

def pull_year(key: str, year: int, today: dt.date) -> dict[str, float]:
    start, end = dt.date(year, 1, 1), min(dt.date(year, 12, 31), today)
    if end < start:
        return {}
    result: dict[str, float] = {}
    page, total = 1, 1
    while (page - 1) * 600 < total:
        first = (page - 1) * 600 + 1
        last = first + 599
        url = (f'{BASE}/{key}/json/kr/{first}/{last}/{TABLE}/D/'
               f'{start:%Y%m%d}/{end:%Y%m%d}/{ITEM}')
        payload = request_json(url).get('StatisticSearch')
        if not isinstance(payload, dict):
            raise CollectionError('ECOS CALL_KR 시계열 항목이 누락됐습니다.')
        total = int(payload.get('list_total_count') or 0)
        rows = payload.get('row') or []
        if not isinstance(rows, list):
            raise CollectionError('ECOS CALL_KR 관측치 형식 오류')
        for row in rows:
            if row.get('STAT_CODE') not in (None, TABLE):
                continue
            if row.get('ITEM_CODE1') not in (None, ITEM):
                continue
            try:
                day = dt.datetime.strptime(str(row['TIME']), '%Y%m%d').date()
                value = float(str(row['DATA_VALUE']).replace(',', ''))
            except (ValueError, KeyError, TypeError, OverflowError):
                continue
            if not (start <= day <= end and math.isfinite(value) and -1 <= value <= 50):
                continue
            key_day = day.isoformat()
            if key_day in result and abs(result[key_day] - value) > 1e-8:
                raise CollectionError('동일 CALL_KR 관측일에 상충하는 수치가 있습니다: '+key_day)
            result[key_day] = round(value, 5)
        if not rows or total < first:
            break
        page += 1
        if page > 4:
            raise CollectionError('ECOS CALL_KR 연도별 자료가 예상치보다 많습니다.')
    return result

def collect() -> None:
    secret = os.getenv('ECOS_API_KEY', '').strip()
    if not secret or secret.lower() == 'sample':
        raise CollectionError('GitHub Secrets의 ECOS_API_KEY가 필요합니다.')
    today = dt.datetime.now(ZoneInfo('Asia/Seoul')).date()
    old = None
    if OUTPUT.exists():
        try:
            old = json.loads(OUTPUT.read_text(encoding='utf-8'))
            if old.get('series') != 'CALL_KR' or not isinstance(old.get('points'), list):
                raise CollectionError('기존 CALL_KR JSON의 식별자가 다릅니다. 덮어쓰지 않습니다.')
        except (ValueError, UnicodeError) as exc:
            raise CollectionError('기존 CALL_KR JSON을 검증할 수 없습니다.') from exc

    # V4.19.5: backfill from 2015 (in 2026), and retain all previously
    # verified historical observations instead of downloading them every day.
    # The current and previous calendar years are fetched again for revisions.
    historical_cache: dict[int, dict[str, float]] = {}
    if old:
        for row in old['points']:
            try:
                cached_day = dt.date.fromisoformat(str(row['date']))
                cached_value = float(row['value'])
            except (KeyError, ValueError, TypeError, OverflowError) as exc:
                raise CollectionError('기존 CALL_KR 관측치를 검증할 수 없어 덮어쓰지 않습니다.') from exc
            if not (cached_day <= today and math.isfinite(cached_value) and -1 <= cached_value <= 50):
                raise CollectionError('기존 CALL_KR 관측일 또는 금리가 유효하지 않습니다.')
            day_key = cached_day.isoformat()
            year_cache = historical_cache.setdefault(cached_day.year, {})
            if day_key in year_cache and abs(year_cache[day_key] - cached_value) > 1e-8:
                raise CollectionError('기존 CALL_KR 파일에 상충하는 중복 날짜가 있습니다.')
            year_cache[day_key] = round(cached_value, 5)
    # Never discard a verified historical year merely because the calendar advanced.
    start_year = min([today.year - 11, *historical_cache.keys()])
    values: dict[str, float] = {}
    for year in range(start_year, today.year + 1):
        cached = historical_cache.get(year, {})
        if year < today.year - 1 and len(cached) >= 120:
            subset = cached
            print(f'한국은행 ECOS CALL_KR {year}: 기존 검증된 공식 관측치 {len(subset)}건 보존', flush=True)
        else:
            subset = pull_year(secret, year, today)
            print(f'한국은행 ECOS CALL_KR {year}: API 갱신 {len(subset)}건', flush=True)
        values.update(subset)
    points = [{'date': date, 'value': values[date]} for date in sorted(values)]
    if len(points) < 500:
        raise CollectionError(f'CALL_KR 관측치 {len(points)}건으로 부족하여 저장하지 않습니다.')
    observed = dt.date.fromisoformat(points[-1]['date'])
    if (today-observed).days > 14:
        raise CollectionError('CALL_KR 마지막 공식 관측일이 14일 이상 경과했습니다: '+str(observed))
    if old and old.get('as_of', '') > points[-1]['date']:
        raise CollectionError('기존 CALL_KR JSON이 더 최신입니다. 오래된 값으로 되돌리지 않습니다.')
    if old and old.get('points') == points:
        print(f'변경 없음: CALL_KR {observed} / {points[-1]["value"]:.2f}%')
        return

    output = {
        'series': 'CALL_KR', 'country': 'KR', 'table': TABLE, 'item': ITEM,
        'source': 'Bank of Korea ECOS, Market Interest Rates (daily), overnight call money rate',
        'source_url': 'https://ecos.bok.or.kr/',
        'as_of': points[-1]['date'], 'points': points,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=OUTPUT.parent,
                                     suffix='.tmp', delete=False) as stream:
        json.dump(output, stream, separators=(',', ':'), ensure_ascii=False)
        stream.write('\n')
        tmp = Path(stream.name)
    tmp.replace(OUTPUT)
    print(f'성공: 한국 콜금리(익일물) {observed} / {points[-1]["value"]:.2f}% / {len(points)}건')

if __name__ == '__main__':
    try:
        collect()
    except (CollectionError, OSError, ValueError, subprocess.SubprocessError) as err:
        print('ECOS CALL_KR 수집 보류:', err, file=sys.stderr)
        print('기존 data/call_kr.json이 있으면 변경하지 않았습니다.', file=sys.stderr)
        sys.exit(1)
