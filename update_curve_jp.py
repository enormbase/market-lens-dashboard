#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Japan JGB curve (9 tenors) from Ministry of Finance official CSV.

The MoF supplies a historical file and a current-month file; do not invent
missing values. On any failure, keep previous validated JSON unchanged.
"""
from __future__ import annotations
import csv
import datetime as dt
import io
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
OUT=DATA/'curve_jp.json'
TENORS=['1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y','40Y']
BASE='https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/'
URLS=[BASE+'historical/jgbcme_all.csv',BASE+'jgbcme.csv']

def fetch(url):
    if not shutil.which('curl'):raise RuntimeError('curl 설치 필요')
    r=subprocess.run(['curl','-fLsS','--connect-timeout','15','--max-time','75','--retry','2',url],
                     capture_output=True,timeout=210)
    if r.returncode:raise RuntimeError(f'MoF curl {r.returncode}: {r.stderr.decode(errors="replace")[:180]}')
    for enc in ('utf-8-sig','cp932','shift_jis'):
        try:return r.stdout.decode(enc)
        except UnicodeError:continue
    raise ValueError('일본 재무성 CSV 텍스트 인코딩을 읽을 수 없습니다.')

def norm_header(h):
    h=re.sub(r'\s+','',h or '').upper()
    m=re.fullmatch(r'(\d+)(?:Y|YEAR|YEARS|年)',h)
    return str(int(m.group(1)))+'Y' if m else h

def parse_day(s):
    s=(s or '').strip().replace('.','/').replace('-','/')
    if re.fullmatch(r'\d{4}/\d{1,2}/\d{1,2}',s):
        a=list(map(int,s.split('/')))
        try:return dt.date(*a).isoformat()
        except ValueError:return None
    return None

def parse(text):
    rows=list(csv.reader(io.StringIO(text)))
    header_i=-1
    for i,row in enumerate(rows[:20]):
        cols=[norm_header(x) for x in row]
        if all(t in cols for t in TENORS) and any('DATE' in c or c in ('日付','年月日') for c in cols):
            header_i=i;break
    if header_i<0:raise ValueError('일본 재무성 CSV의 날짜/만기 열을 식별하지 못했습니다.')
    hdr=[norm_header(x) for x in rows[header_i]]
    di=next(i for i,v in enumerate(hdr) if 'DATE' in v or v in ('日付','年月日'))
    indices={t:hdr.index(t) for t in TENORS}
    output={}
    for row in rows[header_i+1:]:
        if len(row)<=max(indices.values()):continue
        day=parse_day(row[di])
        if not day:continue
        rates={}
        for t,idx in indices.items():
            raw=row[idx].strip().replace(',','')
            try:
                v=float(raw)
                if not -5<=v<=30:break
                rates[t]=round(v,5)
            except ValueError:break
        if len(rates)==len(TENORS):output[day]={'date':day,'rates':rates}
    return output

def main():
    all_days={};successful=0
    for url in URLS:
        try:
            part=parse(fetch(url));all_days.update(part);successful+=1
            print('일본 재무성 CSV 확인:',url.rsplit('/',1)[-1],len(part),'일')
        except Exception as exc:print('일본 공식 CSV 요청 실패:',url,exc)
    if not successful or len(all_days)<8:raise ValueError('일본 수익률곡선의 검증된 관측치가 부족합니다.')
    today=dt.datetime.now(dt.timezone.utc).date()
    # Keep the original historical window across calendar-year rollover.
    # The deployment audit independently rejects lost official dates.
    cutoff='2015-01-01'
    snapshots=[all_days[d] for d in sorted(all_days) if cutoff<=d<=today.isoformat()]
    latest=snapshots[-1]['date']
    if (today-dt.date.fromisoformat(latest)).days>22:raise ValueError('최신 일본 관측치가 22일 이상 지났습니다.')
    result={'series':'JP_CURVE','country':'JP','source':'Japan Ministry of Finance, JGB Interest Rate',
            'source_url':'https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm',
            'tenors':TENORS,'as_of':latest,'snapshots':snapshots}
    if OUT.exists():
        try:
            if json.loads(OUT.read_text(encoding='utf-8')).get('snapshots')==snapshots:
                print('변경 없음. 기존 일본 자료 유지:',latest);return
        except ValueError:pass
    DATA.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=DATA,encoding='utf-8',delete=False,suffix='.tmp') as f:
        json.dump(result,f,ensure_ascii=False,separators=(',',':'));f.write('\n');temp=Path(f.name)
    temp.replace(OUT)
    print('성공: 일본 9개 만기 수익률곡선 저장',latest,len(snapshots))

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('오류: 일본 공식 수익률곡선 다운로드 실패. 기존 자료 유지:',e)
        raise SystemExit(1)
