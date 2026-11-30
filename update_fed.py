#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""마켓렌즈 V4.3 Fed 목표범위 수집 (curl 분리 요청 안정화 버전).

연방준비제도(Fed) 공식 시계열: DFEDTARL / DFEDTARU (FRED 공개 CSV 배포)
두 시계열을 각각 다운로드한 뒤 동일 관측일에 한해서 결합합니다.
기존 data/fed_target.json 스키마를 유지하며 실패 시 파일을 덮어쓰지 않습니다.
macOS/Ubuntu의 curl과 Python 표준 라이브러리만 사용합니다.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / 'data' / 'fed_target.json'
START_DATE = '2020-01-01'
SOURCE_URL = 'https://fred.stlouisfed.org/graph/?id=DFEDTARL,DFEDTARU'
SERIES_IDS = ('DFEDTARL', 'DFEDTARU')


def fetch_series(series_id: str) -> dict[str, float]:
    if series_id not in SERIES_IDS:
        raise ValueError('지원하지 않는 FRED 시계열 ID: ' + series_id)
    curl = shutil.which('curl')
    if not curl:
        raise RuntimeError('curl 실행 파일을 찾지 못했습니다. macOS 터미널에서 curl --version을 확인하세요.')
    url = f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}'
    print(f'  {series_id} CSV 다운로드 중...', flush=True)
    cmd = [
        curl, '--fail', '--silent', '--show-error', '--location',
        '--connect-timeout', '10', '--max-time', '35',
        '--retry', '2', '--retry-delay', '2',
        '--header', 'Accept: text/csv', url,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, check=False, timeout=125)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f'{series_id} 다운로드 제한시간 초과') from exc
    if result.returncode != 0:
        detail = result.stderr.decode('utf-8', errors='replace').strip()
        raise RuntimeError(f'{series_id} CSV 다운로드 실패 (curl 코드 {result.returncode}): {detail}')
    if not result.stdout or len(result.stdout) > 5_000_000:
        raise ValueError(f'{series_id} CSV 크기 이상: {len(result.stdout)} bytes')
    payload = result.stdout.decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(payload))
    headers = {k.strip().upper(): k for k in (reader.fieldnames or []) if k}
    date_col = headers.get('DATE') or headers.get('OBSERVATION_DATE')
    value_col = headers.get(series_id)
    if not date_col or not value_col:
        raise ValueError(f'{series_id} CSV 헤더 오류: {reader.fieldnames!r}')
    observations: dict[str, float] = {}
    for row in reader:
        date_text = (row.get(date_col) or '').strip()
        val_text = (row.get(value_col) or '').strip()
        try:
            day = dt.date.fromisoformat(date_text)
            value = float(val_text)
        except (ValueError, TypeError):
            continue  # FRED의 결측 표기 '.' 등을 건너뜁니다.
        if day.isoformat() < START_DATE:
            continue
        if not (0 <= value <= 25):
            raise ValueError(f'{series_id} 금리 범위 이상: {day}, {value}')
        observations[day.isoformat()] = value
    if len(observations) < 60:
        raise ValueError(f'{series_id} 유효 관측치 부족: {len(observations)}건')
    print(f'  {series_id}: 유효 관측치 {len(observations):,}건', flush=True)
    return observations


def collect_points() -> list[dict]:
    lower = fetch_series('DFEDTARL')
    upper = fetch_series('DFEDTARU')
    common_dates = sorted(set(lower) & set(upper))
    if len(common_dates) < 60:
        raise ValueError('하한·상한의 공통 관측일이 너무 적습니다.')
    points = []
    for day in common_dates:
        low, high = lower[day], upper[day]
        if low > high or high-low > 1.0:
            raise ValueError(f'Fed 목표범위의 하한·상한 불일치: {day} {low}~{high}%')
        points.append({'date': day, 'lower': low, 'upper': high})
    today = dt.datetime.now(dt.timezone.utc).date()
    latest = dt.date.fromisoformat(points[-1]['date'])
    if (today - latest).days > 15:
        raise ValueError(f'Fed 데이터가 15일 넘게 오래되었습니다: {latest}')
    if latest > today + dt.timedelta(days=2):
        raise ValueError(f'미래 관측일이 포함되어 있습니다: {latest}')
    return points


def last_policy_change(points: list[dict]) -> dict | None:
    for i in range(len(points)-1, 0, -1):
        current, previous = points[i], points[i-1]
        if (current['lower'], current['upper']) != (previous['lower'], previous['upper']):
            return {
                'date': current['date'],
                'lower_bp': round((current['lower'] - previous['lower'])*100, 4),
                'upper_bp': round((current['upper'] - previous['upper'])*100, 4),
                'previous_lower': previous['lower'],
                'previous_upper': previous['upper'],
            }
    return None


def main() -> None:
    print('Fed 정책금리 목표범위 공식 데이터 수집 시작 (curl 개별 다운로드)')
    points = collect_points()
    latest = points[-1]
    change = last_policy_change(points)
    content = {
        'series': 'FED',
        'source': 'Board of Governors of the Federal Reserve System via FRED',
        'source_url': SOURCE_URL,
        'series_ids': list(SERIES_IDS),
        'updated_utc': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
        'as_of': latest['date'],
        'lower': latest['lower'],
        'upper': latest['upper'],
        'last_change': change,
        'points': points,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT.with_suffix('.json.tmp')
    try:
        tmp.write_text(json.dumps(content, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        os.replace(tmp, OUTPUT)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"성공! Fed 목표범위 {latest['lower']:.2f}~{latest['upper']:.2f}% · 관측일 {latest['date']} · {len(points):,}건")
    if change:
        print(f"최근 정책금리 변경 {change['date']} · 하한 {change['lower_bp']:+g}bp / 상한 {change['upper_bp']:+g}bp")
    print('저장 위치:', OUTPUT)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('오류: Fed 목표범위 수집 실패:', exc, file=sys.stderr)
        sys.exit(1)
