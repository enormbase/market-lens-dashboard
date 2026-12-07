#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.2: independently verify RBA board decision/statement.

Policy target changes and monetary policy board MEETINGS are different datasets.
Never derive meeting 'hold' from unchanged daily cash-rate values.
Official RBA target table links to the official meeting statement; both must
agree. When the source cannot be fetched (403, etc.), retain verified JSON.

Usage: python3 update_rba_decision.py
       python3 update_rba_decision.py --check          # offline JSON check
       python3 update_rba_decision.py --page FILE --release FILE # parser fixture
"""
import argparse
import datetime as dt
import html
from html.parser import HTMLParser
import json
import math
import re
from pathlib import Path
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

BASE='https://www.rba.gov.au/statistics/cash-rate/'
OUT=Path(__file__).resolve().parent/'data/rba_decision.json'
POLICY=Path(__file__).resolve().parent/'data/rba_policy.json'
DATE_RE=re.compile(r'^\s*(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})\s*$')
MONTHS={m.lower():i for i,m in enumerate(['January','February','March','April','May','June','July','August','September','October','November','December'],1)}
for name, idx in list(MONTHS.items()):MONTHS[name[:3]]=idx
STATEMENT_RE=re.compile(r'^/media-releases/\d{4}/mr-\d{2}-\d{2}\.html$')


def parse_date(text):
    m=DATE_RE.match(' '.join(text.split()))
    if not m:return None
    mo=MONTHS.get(m.group(2).lower())
    if not mo:return None
    try:return dt.date(int(m.group(3)),mo,int(m.group(1)))
    except ValueError:return None


class Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.cells=None;self.cell=None;self.links=[];self.anchor=None
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.cells=[]
        elif tag in ('td','th') and self.cells is not None and self.cell is None:self.cell=[];self.links=[]
        elif tag=='a' and self.cell is not None:
            self.anchor={'href':dict(attrs).get('href',''),'text':[]}
    def handle_data(self,text):
        if self.cell is not None:self.cell.append(text)
        if self.anchor is not None:self.anchor['text'].append(text)
    def handle_endtag(self,tag):
        if tag=='a' and self.anchor is not None:
            a=self.anchor;a['text']=' '.join(''.join(a['text']).split())
            self.links.append(a);self.anchor=None
        elif tag in ('td','th') and self.cell is not None:
            self.cells.append((' '.join(''.join(self.cell).split()),self.links))
            self.cell=None;self.links=[]
        elif tag=='tr' and self.cells is not None:
            if len(self.cells)>=3:self.rows.append(self.cells)
            self.cells=None;self.cell=None;self.anchor=None


class VisibleText(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.bits=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'):self.skip=max(0,self.skip-1)
    def handle_data(self,text):
        if not self.skip:self.bits.append(text)


def parse_table(page):
    p=Rows();p.feed(page)
    latest=None
    for cells in p.rows:
        when=parse_date(cells[0][0])
        if when is None:continue
        try:
            ch=float(cells[1][0].replace('−','-').replace('%','').strip()); rate=float(cells[2][0].replace('%','').strip())
        except ValueError:continue
        if not (math.isfinite(ch) and math.isfinite(rate) and abs(ch)<=5 and 0<=rate<=20):continue
        urls=[urljoin(BASE,l['href']) for cell in cells[3:] for l in cell[1] if l['text'].lower()=='statement']
        urls=[x for x in urls if urlparse(x).hostname=='www.rba.gov.au' and STATEMENT_RE.fullmatch(urlparse(x).path)]
        if not urls:continue
        row={'effective_date':when.isoformat(),'change_pct':ch,'after':rate,'statement_url':urls[0]}
        if latest is None or when>dt.date.fromisoformat(latest['effective_date']):latest=row
    if latest is None:raise RuntimeError('RBA HTML contained no valid target/decision statement row; schema changed?')
    if dt.date.fromisoformat(latest['effective_date'])>dt.datetime.now(ZoneInfo('Australia/Sydney')).date()+dt.timedelta(days=1):
        raise RuntimeError('RBA table contains future effective date')
    return latest


def parse_release(page, expected_url):
    p=VisibleText();p.feed(page)
    content=' '.join(' '.join(p.bits).split())
    if not re.search(r'\bCash Rate Target\b', content, re.I):
        raise RuntimeError('Statement missing cash rate target context')
    m=re.search(r'\bDate\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})\b',content)
    if not m:raise RuntimeError('RBA official release date not found')
    when=parse_date(m.group(1))
    if when is None:raise RuntimeError('RBA official release date invalid')
    return when.isoformat(),content


def download(url):
    req=Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; MarketLens/4.24.2; public indicators)','Accept':'text/html,application/xhtml+xml'})
    try:
        with urlopen(req,timeout=25) as res:return res.read().decode('utf-8','replace')
    except (HTTPError,URLError,TimeoutError,OSError):
        cmd=['curl','-fLsS','--connect-timeout','12','--max-time','45','--retry','1','-A','Mozilla/5.0 (compatible; MarketLens/4.24.2)',url]
        try:return subprocess.run(cmd,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=100).stdout.decode('utf-8','replace')
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            raise RuntimeError('RBA official release download failed (urllib and curl); last verified decision retained') from exc


def check_valid(data):
    if data.get('series')!='RBA_DECISION' or data.get('country')!='AU':raise ValueError('RBA decision identifier invalid')
    m=data.get('latest_meeting') or {}
    if m.get('action') not in ('hike','cut','hold'):raise ValueError('RBA action invalid')
    day=dt.date.fromisoformat(m['date']);eff=dt.date.fromisoformat(m['effective_date'])
    if not (0<=(eff-day).days<=7):raise ValueError('RBA decision date and effective date inconsistent')
    a,b,delta=float(m['before']),float(m['after']),float(m['change_bp'])
    if not (0<=a<=20 and 0<=b<=20 and abs((b-a)*100-delta)<.01):raise ValueError('RBA decision rate delta invalid')
    if (delta>0 and m['action']!='hike') or (delta<0 and m['action']!='cut') or (abs(delta)<1e-8 and m['action']!='hold'):
        raise ValueError('RBA decision action mismatch')
    url=m['statement_url'];q=urlparse(url)
    if q.scheme!='https' or q.hostname!='www.rba.gov.au' or not STATEMENT_RE.fullmatch(q.path):raise ValueError('RBA official statement URL invalid')
    next_date=data.get('next_scheduled_decision_date')
    if next_date is not None and dt.date.fromisoformat(next_date)<=day:raise ValueError('RBA next meeting date invalid')
    return m


def read_policy():
    j=json.loads(POLICY.read_text(encoding='utf-8'))
    if j.get('series')!='RBA_POLICY' or j.get('country')!='AU' or not j.get('points'):raise RuntimeError('RBA official target JSON missing')
    return j


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--check',action='store_true',help='offline check of verified meeting snapshot')
    a.add_argument('--page',type=Path,help='offline official table HTML fixture')
    a.add_argument('--release',type=Path,help='offline statement HTML fixture')
    args=a.parse_args()
    if bool(args.page)!=bool(args.release):a.error('--page and --release must be used together')
    previous=None
    if OUT.exists():
        previous=json.loads(OUT.read_text(encoding='utf-8'));check_valid(previous)
    if args.check:
        if not previous:raise RuntimeError('RBA verified meeting record missing')
        m=check_valid(previous)
        print('RBA official statement snapshot valid:',m['date'],m['action'],str(m['after'])+'%')
        return
    policy=read_policy()
    table=parse_table(args.page.read_text(encoding='utf-8') if args.page else download(BASE))
    url=table['statement_url']
    date,text=parse_release(args.release.read_text(encoding='utf-8') if args.release else download(url),url)
    eff=table['effective_date']
    if not 0<=(dt.date.fromisoformat(eff)-dt.date.fromisoformat(date)).days<=7:
        raise RuntimeError('RBA target effective date and release date do not agree')
    level=round(table['after'],4)
    if abs(level-float(policy['points'][-1]['value']))>.00001:
        raise RuntimeError('RBA meeting target differs from official current target JSON; retain previous verified meeting')
    if dt.date.fromisoformat(eff)>dt.datetime.now(ZoneInfo('Australia/Sydney')).date():
        raise RuntimeError('Official RBA effective date is in future; wait for policy series refresh')
    bp=round(table['change_pct']*100,2)
    after=level;before=round(after-bp/100,4)
    action='hike' if bp>0 else 'cut' if bp<0 else 'hold'
    latest={'date':date,'effective_date':eff,'action':action,'before':before,'after':after,'change_bp':bp,'statement_url':url}
    data={'series':'RBA_DECISION','country':'AU','source':'Reserve Bank of Australia (Cash Rate Target table and official meeting statement)',
          'source_url':BASE,'latest_meeting':latest,
          'next_scheduled_decision_date':(previous.get('next_scheduled_decision_date') if previous and previous['latest_meeting']['date']==date else None)}
    check_valid(data)
    if previous and date<previous['latest_meeting']['date']:raise RuntimeError('Official source appeared older than existing verified meeting; retain previous')
    if previous==data:
        print('No change: keeping verified RBA decision JSON');return
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=OUT.with_name(OUT.name+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(OUT)
    print('RBA verified meeting:',date,action,f'{after:.2f}% ({bp:+g}bp)','source:',url)


if __name__=='__main__':main()
