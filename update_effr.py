#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""마켓렌즈 V4.15 뉴욕 연준 EFFR 공식 데이터 수집기.

원천: https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json
배포용 파일: data/effr.json
거래 관측일(effectiveDate)과 발표일은 다를 수 있습니다.
네트워크 실패·검증 오류 발생 시 기존 JSON 파일은 변경하지 않습니다.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'data' / 'effr.json'
BASE_API = 'https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json'
SOURCE_URL = 'https://www.newyorkfed.org/markets/reference-rates/effr'
START_DATE = '2016-03-01'


def download() -> dict:
    curl = shutil.which('curl')
    if not curl:
        raise RuntimeError('curl 실행 파일을 찾지 못했습니다.')
    ny_date = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
    url = BASE_API + '?' + urlencode({'startDate': START_DATE, 'endDate': ny_date})
    print('뉴욕 연은 EFFR 공식 API 다운로드 시작 ...', flush=True)
    args = [curl, '--fail', '--silent', '--show-error', '--location',
            '--connect-timeout', '12', '--max-time', '65', '--retry', '2',
            '--retry-delay', '2', '--header', 'Accept: application/json',
            '--user-agent', 'MarketLens/1.0 (public economic data display)', url]
    proc = subprocess.run(args, capture_output=True, timeout=220, check=False)
    if proc.returncode:
        detail = proc.stderr.decode('utf-8', 'replace').strip()[:350]
        raise RuntimeError('뉴욕 연은 API 요청 실패: ' + detail)
    try:
        payload = json.loads(proc.stdout.decode('utf-8-sig'))
    except (ValueError, UnicodeError) as ex:
        raise ValueError('JSON 응답 해석 실패') from ex
    return payload


def parse_rates(payload: dict, minimum: int = 500) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get('refRates'), list):
        raise ValueError('예상한 refRates 배열이 없습니다.')
    rate_rows = payload['refRates']
    items = {}
    for row in rate_rows:
        if not isinstance(row, dict) or row.get('type') != 'EFFR':
            continue
        date = row.get('effectiveDate')
        rate = row.get('percentRate')
        try:
            datetime.strptime(date, '%Y-%m-%d')
            if isinstance(rate, bool):
                raise ValueError('boolean rate')
            value = float(rate)
        except (TypeError, ValueError):
            raise ValueError(f'유효하지 않은 EFFR 관측값: {str(row)[:120]}') from None
        if not math.isfinite(value) or not 0 <= value <= 25:
            raise ValueError('허용 범위를 벗어난 EFFR 금리: ' + str(value))
        if date in items and items[date] != value:
            raise ValueError('관측일 중복값 불일치: ' + date)
        items[date] = value
    points = [{'date': date, 'value': value} for date, value in sorted(items.items())]
    if len(points) < minimum:
        raise ValueError(f'EFFR 관측치 부족: {len(points)}건 (최소 {minimum}건)')
    if points[0]['date'] < START_DATE:
        raise ValueError('예상 범위를 벗어난 최초 관측일')
    if points[-1]['date'] > datetime.now(ZoneInfo('America/New_York')).date().isoformat():
        raise ValueError('미래 관측일 포함')
    return points


def write_if_changed(points: list[dict]) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    last = points[-1]
    if OUTPUT.exists():
        try:
            prev = json.loads(OUTPUT.read_text(encoding='utf-8'))
            old_points = prev.get('points', [])
            if old_points:
                old_last = old_points[-1]['date']
                if old_last > last['date']:
                    raise ValueError(f'새 데이터가 기존 자료보다 과거임: {last["date"]} < {old_last}')
                if old_points == points:
                    print('기존 EFFR 자료가 최신입니다. 변경 없음.')
                    print(f'최근 거래 관측일 {last["date"]} · {last["value"]:.2f}% · {len(points):,}건')
                    return
        except (json.JSONDecodeError, KeyError, TypeError) as ex:
            raise ValueError('기존 EFFR 파일이 올바르지 않아 덮어쓰지 않습니다.') from ex
    obj = {
        'series': 'EFFR', 'source': 'Federal Reserve Bank of New York',
        'source_url': SOURCE_URL, 'api_url': BASE_API,
        'unit': 'percent', 'date_type': 'unsecured federal funds transaction date (effectiveDate)',
        'frequency': 'US federal funds business day', 'as_of': last['date'],
        'points': points,
    }
    content = json.dumps(obj, ensure_ascii=False, indent=2) + '\n'
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=OUTPUT.parent,
                                         prefix='.effr_', suffix='.tmp', delete=False) as f:
            f.write(content)
            tmp_path = Path(f.name)
        os.replace(tmp_path, OUTPUT)
    finally:
        if tmp_path and tmp_path.exists():
            tmp_path.unlink()
    print(f'성공! EFFR {last["value"]:.2f}% · 거래 관측일 {last["date"]} · {len(points):,}건')
    print('저장 위치: ' + str(OUTPUT))


def main() -> int:
    try:
        write_if_changed(parse_rates(download()))
        return 0
    except Exception as ex:
        print('오류: EFFR 공식 데이터 수집 실패: ' + str(ex), file=sys.stderr)
        print('기존 EFFR 파일은 수정하지 않았습니다.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
