#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""미국 재무부 공식 금리 XML -> data/us10y.json (표준 Python만 사용)
실행: python3 update_us10y.py
출처: https://home.treasury.gov/treasury-daily-interest-rate-xml-feed
"""
import datetime as dt
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'data'/'us10y.json'
BASE='https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml'

def local(tag):
    return tag.rsplit('}', 1)[-1]

def read_year(year):
    url=f'{BASE}?data=daily_treasury_yield_curve&field_tdr_date_value={year}'
    req=urllib.request.Request(url,headers={'User-Agent':'MarketLens-Dashboard/0.1 (Educational prototype)','Accept':'application/atom+xml, application/xml, text/xml'})
    with urllib.request.urlopen(req,timeout=40) as resp:
        payload=resp.read()
    root=ET.fromstring(payload)
    rows=[]
    for e in root.iter():
        if local(e.tag)!='entry':
            continue
        fields={local(node.tag):(node.text or '').strip() for node in e.iter() if local(node.tag) in ('NEW_DATE','BC_10YEAR')}
        date=fields.get('NEW_DATE','')[:10]
        rate=fields.get('BC_10YEAR','')
        if not date or not rate:
            continue
        try:
            dt.date.fromisoformat(date)
            value=float(rate)
        except ValueError:
            continue
        if 0<=value<=30: # unexpected corrupt values shouldn't enter our dashboard
            rows.append({'date':date,'value':value})
    if not rows:
        raise ValueError(f'{year}년 데이터가 비어 있거나 형식이 변경되었습니다.')
    return rows

def main():
    current=dt.date.today().year
    allrows={}
    for year in range(current-5,current+1):
        print(f'{year}년 미국 재무부 공식 금리 가져오는 중...')
        try:
            rows=read_year(year)
            for row in rows:
                allrows[row['date']]=row
            print(f'  -> {len(rows)}건 확인')
        except Exception as exc:
            print(f'  -> 다운로드 실패: {exc}',file=sys.stderr)
            if year==current:
                raise RuntimeError('올해 공식 금리를 확보하지 못해 기존 파일을 덮어쓰지 않습니다.') from exc
    series=sorted(allrows.values(),key=lambda row:row['date'])
    if len(series)<100:
        raise RuntimeError('데이터가 너무 적어 저장하지 않았습니다.')
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    result={
        'series':'UST10',
        'source':'U.S. Department of the Treasury, Daily Treasury Par Yield Curve Rates',
        'source_url':'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve',
        'updated_utc':now,
        'as_of':series[-1]['date'],
        'points':series
    }
    OUT.parent.mkdir(exist_ok=True)
    tmp=OUT.with_name('us10y.json.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    os.replace(tmp,OUT)
    print('')
    print(f'성공! 미국 국채 10년물 {len(series):,}개 관측치 저장')
    print(f'최근 관측일: {series[-1]["date"]}')
    print(f'최근 금리: {series[-1]["value"]:.2f}%')
    print(f'저장 위치: {OUT}')
    print('크롬에서 http://localhost:5500 을 새로고침하세요.')

if __name__=='__main__':
    try: main()
    except Exception as e:
        print('오류:',e,file=sys.stderr)
        print('인터넷 연결을 확인하고 다시 실행해 주세요. 다른 데이터는 변경되지 않습니다.',file=sys.stderr)
        sys.exit(1)
