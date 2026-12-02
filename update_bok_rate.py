#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens: BOK base rate via official ECOS StatisticSearch 722Y001/D/0101000.

Shared ECOS_API_KEY repository secret; never writes secrets or prints API URLs.
Existing verified JSON is retained if the API fails or returns older/incomplete data.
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
OUTPUT = ROOT / 'data' / 'bok_rate.json'
TABLE = '722Y001'
ITEM = '0101000'
BASE = 'https://ecos.bok.or.kr/api/StatisticSearch'

class CollectionError(RuntimeError):
    pass

def request_json(url: str) -> dict:
    if not shutil.which('curl'):
        raise CollectionError('curl 명령을 찾지 못했습니다.')
    # URL embeds the secret. Never log it or the subprocess arguments.
    cmd = ['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '50',
           '--retry', '2', '--retry-delay', '2', url]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise CollectionError('ECOS 정책금리 다운로드 시간 초과') from exc
    if proc.returncode:
        raise CollectionError(f'ECOS 정책금리 연결 실패 (curl 종료코드 {proc.returncode})')
    try:
        payload = json.loads(proc.stdout.decode('utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise CollectionError('ECOS 정책금리 응답이 JSON이 아닙니다.') from exc
    if not isinstance(payload, dict):
        raise CollectionError('ECOS 정책금리 응답 형식 오류')
    if 'RESULT' in payload:
        r = payload['RESULT']
        raise CollectionError(f'ECOS 오류 {r.get("CODE", "unknown")}: {r.get("MESSAGE", "응답 오류")}')
    return payload

def pull_year(key: str, year: int, today: dt.date) -> dict[str, float]:
    start = dt.date(year, 1, 1)
    end = min(dt.date(year, 12, 31), today)
    if start > end:
        return {}
    data = {}
    page = 1
    total = 1
    while (page - 1) * 600 < total:
        first = (page - 1) * 600 + 1
        last = first + 599
        path = f'{BASE}/{key}/json/kr/{first}/{last}/{TABLE}/D/{start:%Y%m%d}/{end:%Y%m%d}/{ITEM}'
        body = request_json(path)
        result = body.get('StatisticSearch')
        if not isinstance(result, dict):
            raise CollectionError('ECOS StatisticSearch 응답이 없습니다.')
        total = int(result.get('list_total_count') or 0)
        rows = result.get('row') or []
        if not isinstance(rows, list):
            raise CollectionError('ECOS 정책금리 관측치 목록이 올바르지 않습니다.')
        for r in rows:
            if r.get('STAT_CODE') not in (None, TABLE):
                continue
            if r.get('ITEM_CODE1') not in (None, ITEM):
                continue
            date_text = str(r.get('TIME', '')).strip()
            try:
                d = dt.datetime.strptime(date_text, '%Y%m%d').date()
                val = float(str(r['DATA_VALUE']).replace(',', ''))
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
            if start <= d <= end and -1 <= val <= 30 and math.isfinite(val):
                iso = d.isoformat()
                # Duplicated dates with conflicting rates indicate source inconsistency.
                if iso in data and abs(data[iso] - val) > 1e-9:
                    raise CollectionError('동일 날짜의 정책금리 수치가 서로 다릅니다: ' + iso)
                data[iso] = round(val, 5)
        if total < first or not rows:
            break
        page += 1
        if page > 4:
            raise CollectionError('ECOS 연도별 자료가 예상보다 많습니다. 확인 필요')
    return data

def last_changed(points: list[dict]) -> dict | None:
    for i in range(len(points)-1, 0, -1):
        prev, cur = points[i-1], points[i]
        delta = round((cur['value']-prev['value'])*100, 4)
        if abs(delta) > 0.001:
            return {'date': cur['date'], 'before': prev['value'],
                    'after': cur['value'], 'change_bp': delta}
    return None

def collect():
    key = os.environ.get('ECOS_API_KEY', '').strip()
    if not key or key.lower() == 'sample':
        raise CollectionError('GitHub Actions Secrets에 ECOS_API_KEY가 필요합니다.')
    today = dt.datetime.now(ZoneInfo('Asia/Seoul')).date()
    # Enough historical context for the 5Y policy-rate step chart.
    start_year = today.year - 6
    if OUTPUT.exists():
        try:
            old = json.loads(OUTPUT.read_text(encoding='utf-8'))
            if old.get('series') != 'BOK' or not isinstance(old.get('points'), list):
                raise CollectionError('기존 BOK 자료 식별자가 달라 덮어쓰지 않습니다.')
        except (ValueError, UnicodeError) as exc:
            raise CollectionError('기존 BOK 자료 형식을 검증할 수 없어 덮어쓰지 않습니다.') from exc
    else:
        old = None
    values = {}
    for year in range(start_year, today.year+1):
        segment = pull_year(key, year, today)
        print(f'한국은행 ECOS 기준금리 {year}: {len(segment)}개 관측치', flush=True)
        values.update(segment)
    points = [{'date': date, 'value': values[date]} for date in sorted(values)]
    if len(points) < 12:
        raise CollectionError(f'정책금리 공식 관측치 부족({len(points)}건). 자료를 저장하지 않습니다.')
    as_of = points[-1]['date']
    if (today-dt.date.fromisoformat(as_of)).days > 90:
        raise CollectionError('ECOS 정책금리 최근 공식 관측치가 90일 이상 경과했습니다: ' + as_of)
    if old and old.get('as_of') > as_of:
        raise CollectionError('기존 정책금리 자료보다 오래된 응답입니다. 기존 JSON 유지: ' + as_of)
    if old and old.get('points') == points:
        print(f'변경 없음: 정책금리 {as_of} / {points[-1]["value"]:.2f}% · 기존 JSON 유지')
        return
    payload = {
        'series': 'BOK',
        'country': 'KR',
        'source': 'Bank of Korea ECOS, policy base rate (daily), 722Y001 / 0101000',
        'source_url': 'https://ecos.bok.or.kr/',
        'as_of': as_of,
        'points': points,
        'last_change': last_changed(points),
    }
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=OUTPUT.parent,
                                     suffix='.tmp', delete=False) as f:
        json.dump(payload, f, separators=(',', ':'), ensure_ascii=False)
        f.write('\n')
        temp = Path(f.name)
    temp.replace(OUTPUT)
    last = payload['last_change']
    print(f'성공: 한국 기준금리 {as_of} / {points[-1]["value"]:.2f}% / {len(points)}건')
    print('시계열상 마지막 금리 변경:', last if last else '관측 범위 내 변경 없음')

if __name__ == '__main__':
    try:
        collect()
    except (CollectionError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print('한국 기준금리 수집 보류:', exc, file=sys.stderr)
        print('기존 data/bok_rate.json이 있으면 그대로 유지됩니다.', file=sys.stderr)
        sys.exit(1)
