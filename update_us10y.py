#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""미국 재무부 공식 일별 국채금리 3M/2Y/5Y/10Y/30Y 수집.

기존 사용법 호환: python3 update_us10y.py
저장 파일: data/us3m.json, us2y.json, us5y.json, us10y.json, us30y.json
원자료: https://home.treasury.gov/treasury-daily-interest-rate-xml-feed
API 키/외부 라이브러리 불필요 (표준 라이브러리만 사용).
"""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'data'
BASE = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml'
SOURCE_URL = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve'
MATURITIES = {
    'UST3M': ('BC_3MONTH', 'us3m.json', '3개월물'),
    'UST2': ('BC_2YEAR', 'us2y.json', '2년물'),
    'UST5': ('BC_5YEAR', 'us5y.json', '5년물'),
    'UST10': ('BC_10YEAR', 'us10y.json', '10년물'),
    'UST30': ('BC_30YEAR', 'us30y.json', '30년물'),
}


def local(tag):
    return tag.rsplit('}', 1)[-1]


def read_year(year):
    url = f'{BASE}?data=daily_treasury_yield_curve&field_tdr_date_value={year}'
    req = urllib.request.Request(url, headers={
        'User-Agent': 'MarketLens-Dashboard/0.4 (Educational prototype)',
        'Accept': 'application/atom+xml, application/xml, text/xml',
    })
    with urllib.request.urlopen(req, timeout=45) as resp:
        payload = resp.read()
    root = ET.fromstring(payload)
    rows = []
    fields_of_interest = {'NEW_DATE', *(v[0] for v in MATURITIES.values())}
    for entry in root.iter():
        if local(entry.tag) != 'entry':
            continue
        fields = {local(node.tag): (node.text or '').strip()
                  for node in entry.iter() if local(node.tag) in fields_of_interest}
        day = fields.get('NEW_DATE', '')[:10]
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            continue
        rates = {}
        for key, (field, _, _) in MATURITIES.items():
            try:
                value = float(fields.get(field, ''))
            except ValueError:
                continue
            if 0 <= value <= 30:
                rates[key] = value
        if rates:
            rows.append((day, rates))
    if not rows:
        raise ValueError(f'{year}년 공식 금리 XML이 비어 있거나 형식이 바뀌었습니다.')
    return rows


def collect():
    year_now = dt.datetime.now(dt.timezone.utc).year
    # 최초 V1과 마찬가지로 최근 6개 연도의 일별 관측값을 저장.
    combined = {key: {} for key in MATURITIES}
    for year in range(year_now - 5, year_now + 1):
        print(f'{year}년 미국 재무부 3개월·2·5·10·30년물 금리 수집 중...')
        try:
            rows = read_year(year)
        except Exception as exc:
            # 올해 자료가 누락되면 오래된 값을 최신으로 오인할 수 있으므로 실패.
            if year == year_now:
                raise RuntimeError('올해 금리 수집 실패. 기존 파일을 유지합니다.') from exc
            print(f'  -> 과거 연도 수집 실패: {exc}', file=sys.stderr)
            continue
        for day, rates in rows:
            for key, value in rates.items():
                combined[key][day] = value
        print(f'  -> {len(rows)}일 확인')
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    results = {}
    for key, (_, filename, label) in MATURITIES.items():
        points = [{'date': d, 'value': v}
                  for d, v in sorted(combined[key].items())]
        if len(points) < 100:
            raise RuntimeError(f'{label} 데이터 부족({len(points)}건). 파일을 저장하지 않습니다.')
        if points[-1]['date'] < f'{year_now}-01-01':
            raise RuntimeError(f'{label} 올해 자료 누락. 파일을 저장하지 않습니다.')
        results[filename] = {
            'series': key,
            'source': 'U.S. Department of the Treasury, Daily Treasury Par Yield Curve Rates',
            'source_url': SOURCE_URL,
            'updated_utc': now,
            'as_of': points[-1]['date'],
            'points': points,
        }
    return results


def main():
    # 모든 만기의 데이터를 정상 검증한 뒤에만 파일 저장.
    results = collect()
    DATA.mkdir(exist_ok=True)
    for filename, content in results.items():
        path = DATA / filename
        tmp = path.with_suffix(path.suffix + '.tmp')
        tmp.write_text(json.dumps(content, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        os.replace(tmp, path)
        points = content['points']
        print(f'성공! {content["series"]}: {len(points):,}개 / {points[-1]["date"]} / {points[-1]["value"]:.2f}% → {path}')
    print('사이트에서 최신 관측일과 실제 금리값을 확인하세요.')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('오류:', exc, file=sys.stderr)
        sys.exit(1)
