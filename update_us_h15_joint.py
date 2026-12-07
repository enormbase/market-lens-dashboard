#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.2.1 — official FRED H.15 11-tenor synchronized collector.

One unified official download produces five original Treasury JSON files and
one 11-tenor curve. Never invents observations or fills non-observation days.
Pure standard library + curl; no FRED API key required.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
TENORS = {
    '1M': 'DGS1MO', '3M': 'DGS3MO', '6M': 'DGS6MO',
    '1Y': 'DGS1', '2Y': 'DGS2', '3Y': 'DGS3',
    '5Y': 'DGS5', '7Y': 'DGS7', '10Y': 'DGS10',
    '20Y': 'DGS20', '30Y': 'DGS30',
}
EXISTING = {
    '3M': ('us3m.json', 'UST3M'),
    '2Y': ('us2y.json', 'UST2'),
    '5Y': ('us5y.json', 'UST5'),
    '10Y': ('us10y.json', 'UST10'),
    '30Y': ('us30y.json', 'UST30'),
}
FRED_URL = ('https://fred.stlouisfed.org/graph/fredgraph.csv?id=' +
            ','.join(TENORS.values()))
SOURCE = 'Federal Reserve Board H.15 via FRED, Federal Reserve Bank of St. Louis'


def get_csv() -> str:
    """Fetch 11 official FRED series in small batches, with single-series fallback.

    No CSV row is synthesized: missing observations remain blank; downstream
    parse() and common-date curve validation use only real dated observations.
    """
    import time
    if shutil.which('curl') is None:
        raise RuntimeError('curl 실행 파일 없음')

    ids = list(TENORS.values())
    # Many FRED graph exports support only a small number of graph series.
    batches = [ids[i:i + 4] for i in range(0, len(ids), 4)]
    rows_by_date: dict[str, dict[str, str]] = {}

    def fetch_csv(series_ids: list[str]) -> str:
        # Keep the historical window fixed rather than silently losing 2015 data.
        url = ('https://fred.stlouisfed.org/graph/fredgraph.csv?id='
               + ','.join(series_ids) + '&cosd=2015-01-01')
        cmd = ['curl', '-fLsS', '--connect-timeout', '15', '--max-time', '65',
               '--retry', '2', '--retry-delay', '2',
               '-H', 'Cache-Control: no-cache', url]
        p = subprocess.run(cmd, capture_output=True, timeout=210, check=False)
        if p.returncode != 0:
            msg = p.stderr.decode(errors='replace').strip().replace('\n', ' ')
            raise RuntimeError(f'FRED CSV curl {p.returncode}: {msg[:220]}')
        try:
            result = p.stdout.decode('utf-8-sig', errors='strict')
        except UnicodeError as exc:
            raise RuntimeError('FRED CSV 문자 인코딩 오류') from exc
        if len(result) < 100 or '<html' in result[:500].lower():
            raise RuntimeError('FRED CSV 응답이 비어 있거나 HTML 오류 페이지입니다')
        return result

    def parse_batch(text: str, requested: list[str]) -> dict[str, dict[str, str]]:
        reader = csv.DictReader(io.StringIO(text))
        header = reader.fieldnames or []
        date_key = 'observation_date' if 'observation_date' in header else ('DATE' if 'DATE' in header else None)
        if not date_key or not set(requested).issubset(set(header)):
            raise ValueError(f'FRED CSV 컬럼 불일치: requested={requested}, received={header}')
        parsed: dict[str, dict[str, str]] = {}
        for row in reader:
            day = (row.get(date_key) or '').strip()
            try:
                dt.date.fromisoformat(day)
            except ValueError:
                continue
            parsed[day] = {sid: (row.get(sid) or '').strip() for sid in requested}
        if not parsed:
            raise ValueError('FRED CSV 관측 행 없음')
        return parsed

    def store(rows: dict[str, dict[str, str]]) -> None:
        for day, cells in rows.items():
            target = rows_by_date.setdefault(day, {})
            target.update(cells)

    for batch in batches:
        try:
            store(parse_batch(fetch_csv(batch), batch))
            print(f'FRED 묶음 수집 성공: {", ".join(batch)}')
        except (RuntimeError, ValueError) as err:
            print(f'FRED 묶음 요청 실패 ({", ".join(batch)}): {err}; 개별 시계열 재시도')
            # No partial batch is accepted; each constituent must succeed.
            for sid in batch:
                try:
                    store(parse_batch(fetch_csv([sid]), [sid]))
                    print(f'  FRED 개별 수집 성공: {sid}')
                except (RuntimeError, ValueError) as single_err:
                    raise RuntimeError(
                        f'FRED 공식 자료 {sid}도 수집 실패: {single_err}. 기존 JSON 보존'
                    ) from single_err
                time.sleep(0.4)
        time.sleep(0.5)

    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['observation_date', *ids])
    for day in sorted(rows_by_date):
        record = rows_by_date[day]
        writer.writerow([day, *(record.get(sid, '') for sid in ids)])
    return out.getvalue()


def parse(text: str, today: dt.date) -> dict[str, dict[str, float]]:
    reader = csv.DictReader(io.StringIO(text))
    expected = {'observation_date', *TENORS.values()}
    if not reader.fieldnames or not expected.issubset(set(reader.fieldnames)):
        raise ValueError(f'FRED H.15 통합 CSV 열 구조 불일치: {reader.fieldnames}')
    series = {tenor: {} for tenor in TENORS}
    # Preserve all official historical points from 2015 onward; do not
    # gradually delete 2015 points as calendar years advance.
    start = dt.date(2015, 1, 1)
    for row in reader:
        try:
            day = dt.date.fromisoformat((row.get('observation_date') or '').strip())
        except ValueError:
            continue
        if day < start or day > today:
            continue
        for tenor, fred_id in TENORS.items():
            raw = (row.get(fred_id) or '').strip()
            if not raw or raw == '.':
                continue
            try:
                value = float(raw)
            except ValueError:
                continue
            if math.isfinite(value) and 0 <= value <= 30:
                series[tenor][day.isoformat()] = round(value, 5)

    for tenor, obs in series.items():
        if len(obs) < 1000:
            raise ValueError(f'{tenor}: 공식 관측치 부족 ({len(obs)}건)')
        recent = dt.date.fromisoformat(max(obs))
        if (today - recent).days > 10:
            raise ValueError(f'{tenor}: 통합 CSV 마지막 관측일이 10일 초과 지연 ({recent})')

    # A curve is meaningful only for dates observed for every tenor.
    common = set.intersection(*(set(series[t]) for t in TENORS))
    if len(common) < 1000:
        raise ValueError(f'11개 만기 공통 실제 관측일 부족: {len(common)}건')
    if (today - dt.date.fromisoformat(max(common))).days > 10:
        raise ValueError('11개 만기 공통 최신 관측일이 10일 초과 지연')
    return series


def build_outputs(series: dict[str, dict[str, float]], now: dt.datetime) -> dict[str, dict]:
    output = {}
    for tenor, (filename, series_id) in EXISTING.items():
        points = [{'date': d, 'value': v} for d, v in sorted(series[tenor].items())]
        output[filename] = {
            'series': series_id,
            'source': SOURCE,
            'source_url': 'https://fred.stlouisfed.org/series/' + TENORS[tenor],
            'updated_utc': now.isoformat(timespec='seconds'),
            'as_of': points[-1]['date'],
            'points': points,
        }
    common = sorted(set.intersection(*(set(s) for s in series.values())))
    output['curve_us.json'] = {
        'series': 'US_CURVE', 'country': 'US',
        'source': 'Federal Reserve Board H.15 via FRED',
        'source_url': 'https://fred.stlouisfed.org/graph/?id=' + ','.join(TENORS.values()),
        'tenors': list(TENORS),
        'as_of': common[-1],
        'snapshots': [
            {'date': d, 'rates': {t: series[t][d] for t in TENORS}}
            for d in common
        ],
    }
    return output


def previous_bytes_and_guard(outputs: dict[str, dict]) -> dict[str, bytes | None]:
    originals = {}
    for filename, new in outputs.items():
        path = DATA / filename
        raw = path.read_bytes() if path.exists() else None
        originals[filename] = raw
        if raw is None:
            continue
        old = json.loads(raw.decode('utf-8'))
        old_day = old.get('as_of')
        if not isinstance(old_day, str):
            raise ValueError(f'{filename}: 기존 JSON as_of 형식 확인 필요')
        if old_day > new['as_of']:
            raise ValueError(f'{filename}: 새 다운로드 {new["as_of"]}가 기존 {old_day}보다 오래됨. 기존 JSON 보존')
        key = 'snapshots' if filename == 'curve_us.json' else 'points'
        old_rows = old.get(key)
        if isinstance(old_rows, list) and old_rows:
            # Do not silently lose any previously recorded observation day.
            old_days = {p['date'] for p in old_rows if isinstance(p, dict) and 'date' in p}
            new_days = {p['date'] for p in new[key]}
            if not old_days.issubset(new_days):
                missing = sorted(old_days - new_days)
                raise ValueError(f'{filename}: 과거 실제 관측일 {len(missing)}개 누락, 첫 누락 {missing[0]}. 기존 보존')
    return originals


def validate_local() -> None:
    files = {}
    for tenor, (filename, sid) in EXISTING.items():
        o = json.loads((DATA / filename).read_text(encoding='utf-8'))
        if o.get('series') != sid or not o.get('points'):
            raise ValueError(f'{filename}: 형식 불일치')
        if o.get('as_of') != o['points'][-1]['date']:
            raise ValueError(f'{filename}: as_of와 마지막 관측일 불일치')
        files[tenor] = {p['date']: p['value'] for p in o['points']}
    o = json.loads((DATA / 'curve_us.json').read_text(encoding='utf-8'))
    snaps = o.get('snapshots')
    if o.get('series') != 'US_CURVE' or o.get('tenors') != list(TENORS) or not snaps:
        raise ValueError('curve_us.json: 구조 불일치')
    if o.get('as_of') != snaps[-1]['date']:
        raise ValueError('curve_us.json: 날짜 불일치')
    for snap in snaps:
        d = snap['date']
        for tenor in files:
            if d not in files[tenor] or abs(files[tenor][d]-snap['rates'][tenor]) > 1e-6:
                raise ValueError(f'개별 금리와 곡선 불일치: {tenor} / {d}')
    print('검증 OK: 미국 개별 국채 5개와 11개 만기 곡선의 실제 공통 관측일 일치')
    print('미국 곡선 최신 관측일:', o['as_of'])


def save_changes(outputs: dict[str, dict], originals: dict[str, bytes | None]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    changed = {}
    temp_paths = []
    try:
        for filename, doc in outputs.items():
            old_raw = originals[filename]
            if old_raw is not None:
                old = json.loads(old_raw.decode('utf-8'))
                key = 'snapshots' if filename == 'curve_us.json' else 'points'
                if old.get(key) == doc[key]:
                    print('변경 없음:', filename, doc['as_of'])
                    continue
            payload = (json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
            with tempfile.NamedTemporaryFile(dir=DATA, prefix='.h15-', suffix='.tmp', delete=False) as f:
                f.write(payload)
                path = Path(f.name)
            temp_paths.append(path)
            changed[filename] = path
        completed = []
        try:
            for filename, tmp in changed.items():
                os.replace(tmp, DATA / filename)
                completed.append(filename)
                print('갱신 완료:', filename, outputs[filename]['as_of'])
        except OSError:
            # Restore all files if a local disk-write fails partway through.
            for name in reversed(completed):
                old = originals[name]
                if old is None:
                    (DATA / name).unlink(missing_ok=True)
                else:
                    (DATA / name).write_bytes(old)
            raise
    finally:
        for path in temp_paths:
            path.unlink(missing_ok=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='FRED 통합 CSV 검사만 실행, 파일 불변')
    mode.add_argument('--apply', action='store_true', help='검증된 원천 자료로 6개 JSON 업데이트')
    mode.add_argument('--validate-local', action='store_true', help='현 JSON 교차검사, 네트워크 없음')
    args = p.parse_args()
    try:
        if args.validate_local:
            validate_local()
            return 0
        now = dt.datetime.now(dt.timezone.utc)
        print('FRED H.15 공식 11개 만기 통합 CSV 조회 중...')
        series = parse(get_csv(), now.date())
        outputs = build_outputs(series, now)
        old = previous_bytes_and_guard(outputs)
        for name, doc in outputs.items():
            print('  검증:', name, doc['as_of'], len(doc['snapshots'] if name == 'curve_us.json' else doc['points']), '행')
        print('원천 11개 만기 최신 공통 관측일:', outputs['curve_us.json']['as_of'])
        if args.check:
            print('사전검사 통과: 어떤 프로젝트 파일도 수정하지 않았습니다.')
        else:
            save_changes(outputs, old)
            validate_local()
            print('성공: 미국 국채 5개·수익률곡선 1개 동기화 완료')
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print('오류:', exc, '\n원본 JSON을 보존합니다.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
