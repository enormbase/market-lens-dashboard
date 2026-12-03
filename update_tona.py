#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Japan BOJ official uncollateralized overnight call rate (TONA).

Source: Bank of Japan Time-Series Data Search API, FM01 / STRDCLUCON.
This is the daily average (not the BOJ policy-setting itself).
Failed requests/invalid data never replace the last verified JSON.
Run --self-test to validate the parser without network access.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'data' / 'tona.json'
API = 'https://www.stat-search.boj.or.jp/api/v1/getDataCode'
SOURCE_URL = 'https://www.stat-search.boj.or.jp/index_en.html'
DB = 'FM01'
CODE = 'STRDCLUCON'
START = '201801'


def fetch():
    curl = shutil.which('curl')
    if not curl:
        raise RuntimeError('curl 실행 파일이 필요합니다.')
    now = datetime.now(ZoneInfo('Asia/Tokyo'))
    url = API + '?' + urlencode({
        'format': 'json', 'lang': 'en', 'db': DB, 'code': CODE,
        'startDate': START, 'endDate': now.strftime('%Y%m'),
    })
    cmd = [curl, '--fail', '--silent', '--show-error', '--location',
           '--compressed', '--connect-timeout', '15', '--max-time', '80',
           '--retry', '2', '--retry-delay', '2',
           '--header', 'Accept: application/json',
           '--user-agent', 'MarketLens/1.0 (public BOJ official statistics)', url]
    print('일본은행 TONA 공식 API 자료 수집 시작 ...', flush=True)
    p = subprocess.run(cmd, capture_output=True, timeout=225, check=False)
    if p.returncode:
        raise RuntimeError('BOJ API 요청 실패: ' + p.stderr.decode('utf-8', 'replace')[:350])
    try:
        return json.loads(p.stdout.decode('utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise ValueError('BOJ API 응답이 올바른 JSON이 아닙니다.') from exc


def parse(payload, minimum=500, today=None):
    if not isinstance(payload, dict) or str(payload.get('STATUS')) != '200':
        raise ValueError('BOJ API 요청 실패: ' + str(payload.get('MESSAGE', '응답 구조 오류') if isinstance(payload, dict) else '응답 구조 오류'))
    if payload.get('NEXTPOSITION') not in (None, '', 0):
        raise ValueError('BOJ API 결과가 일부만 제공되었습니다 (NEXTPOSITION).')
    param = payload.get('PARAMETER')
    if isinstance(param, dict):
        if str(param.get('DB', DB)).upper() != DB:
            raise ValueError('BOJ DB 불일치')
    data = payload.get('RESULTSET')
    if not isinstance(data, list):
        raise ValueError('BOJ RESULTSET 형식이 올바르지 않습니다.')
    matches = [x for x in data if isinstance(x, dict) and x.get('SERIES_CODE') == CODE]
    if len(matches) != 1:
        raise ValueError('TONA 대상 시계열 코드가 없거나 중복되었습니다.')
    entry = matches[0]
    freq = str(entry.get('FREQUENCY', '')).upper()
    if freq and freq not in ('DAILY', 'D'):
        raise ValueError('TONA 일별 시계열이 아닙니다: ' + freq)
    block = entry.get('VALUES')
    if not isinstance(block, dict):
        raise ValueError('TONA VALUES가 객체가 아닙니다.')
    dates, values = block.get('SURVEY_DATES'), block.get('VALUES')
    if not isinstance(dates, list) or not isinstance(values, list) or len(dates) != len(values):
        raise ValueError('TONA 관측 날짜와 금리 배열이 일치하지 않습니다.')
    seen = {}
    for raw_date, raw_value in zip(dates, values):
        if raw_value is None or raw_value == '':
            continue  # BOJ may include non-observation dates as null
        try:
            date = datetime.strptime(str(raw_date), '%Y%m%d').date().isoformat()
            if isinstance(raw_value, bool):
                raise ValueError('boolean')
            value = float(raw_value)
        except (ValueError, TypeError) as exc:
            raise ValueError('날짜/금리 데이터 오류: ' + str(raw_date) + '/' + str(raw_value)) from exc
        # Historical TONA can be negative; never silently drop those observations.
        if not math.isfinite(value) or not -5 <= value <= 30:
            raise ValueError('비정상 TONA 금리: ' + str(value))
        if date in seen and seen[date] != value:
            raise ValueError('동일 관측일 금리가 서로 다릅니다: ' + date)
        seen[date] = value
    points = [{'date': d, 'value': v} for d, v in sorted(seen.items())]
    if len(points) < minimum:
        raise ValueError('TONA 관측치 부족: ' + str(len(points)))
    if points[0]['date'] < START[:4] + '-' + START[4:] + '-01':
        raise ValueError('요청 이전 관측일 포함')
    jst_today = today or datetime.now(ZoneInfo('Asia/Tokyo')).date()
    last = datetime.strptime(points[-1]['date'], '%Y-%m-%d').date()
    if last > jst_today:
        raise ValueError('미래 관측일 포함')
    if last < jst_today - timedelta(days=21):
        raise ValueError('최근 21일 내 관측값 없음: ' + last.isoformat())
    return points


def save(points):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    previous = None
    if OUTPUT.exists():
        previous = json.loads(OUTPUT.read_text(encoding='utf-8'))
        prior_points = previous.get('points', [])
        if prior_points and prior_points[-1]['date'] > points[-1]['date']:
            raise ValueError('기존 검증자료보다 오래된 관측치로 덮어쓰지 않습니다.')
        if prior_points and len(points) < len(prior_points) - 10:
            raise ValueError('과거 관측치가 대량 누락되어 기존 자료를 보존합니다.')
        if prior_points == points:
            print('TONA 관측값 변경 없음: 기존 검증 파일 유지')
            return
    doc = {'series': 'TONA', 'db': DB, 'code': CODE, 'unit': '%',
           'source': 'Bank of Japan Time-Series Data Search',
           'source_url': SOURCE_URL, 'as_of': points[-1]['date'], 'points': points}
    name = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', suffix='.tmp',
                                         prefix='.tona_', dir=OUTPUT.parent,
                                         delete=False) as handle:
            name = handle.name
            json.dump(doc, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
        os.replace(name, OUTPUT)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)
    print('성공: TONA ' + points[-1]['date'] + ' / ' + str(points[-1]['value']) +
          '% / 관측치 ' + str(len(points)) + '건 / ' + str(OUTPUT))


def self_test():
    sample_dates = ['20261128', '20261130', '20261201']
    sample = {'STATUS': 200, 'NEXTPOSITION': None, 'PARAMETER': {'DB': DB},
              'RESULTSET': [{'SERIES_CODE': CODE, 'FREQUENCY': 'DAILY',
                             'VALUES': {'SURVEY_DATES': sample_dates,
                                        'VALUES': [-0.1, None, 0.35]}}]}
    from datetime import date
    p = parse(sample, minimum=2, today=date(2026, 12, 3))
    assert len(p) == 2 and p[0]['value'] == -0.1 and p[-1]['date'] == '2026-12-01'
    sample['NEXTPOSITION'] = 2
    try:
        parse(sample, minimum=2, today=date(2026, 12, 3))
    except ValueError:
        pass
    else:
        raise AssertionError('부분 응답 거부 실패')
    print('TONA 파서 자체 시험 통과 (음수·결측·부분 응답 확인)')


if __name__ == '__main__':
    if '--self-test' in sys.argv:
        self_test()
    else:
        try:
            save(parse(fetch()))
        except Exception as exc:
            print('오류: TONA 공식 수집 실패. 기존 파일은 유지됩니다: ' + str(exc), file=sys.stderr)
            sys.exit(1)
