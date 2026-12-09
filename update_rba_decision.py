#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.24.2: independently verify RBA board decision/statement.

Policy target changes and monetary policy board MEETINGS are different datasets.
Never derive meeting 'hold' from unchanged daily cash-rate values.
Official monetary-policy decision INDEX lists every meeting, including holds.
A cash-rate change log does not establish the latest meeting result.
When official sources cannot be checked, retain verified JSON.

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

BASE='https://www.rba.gov.au/monetary-policy/int-rate-decisions/'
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
    # ML-RBA-DEFAULT-CURL-FIRST V4.24.2.4a
    # The RBA may reject custom MarketLens User-Agent headers. Use the default
    # curl request first, matching the manually verified HTTP-200 probe.
    u = urlparse(url)
    if u.scheme != 'https' or u.hostname != 'www.rba.gov.au':
        raise RuntimeError('Refusing non-official RBA download URL')
    cmd = ['curl', '-fLsS', '--connect-timeout', '12', '--max-time', '45',
           '--retry', '1', url]
    reasons = []
    try:
        p = subprocess.run(cmd, check=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=100)
        text = p.stdout.decode('utf-8', 'replace')
        if len(text) > 500 and '<html' in text[:2500].lower() and 'rba' in text.lower():
            return text
        reasons.append('curl returned unexpected/empty HTML')
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
        reasons.append('curl: ' + str(exc)[:200])
    # Secondary attempt using an ordinary browser-identifying request.
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0',
                                'Accept': 'text/html,application/xhtml+xml'})
    try:
        with urlopen(req, timeout=25) as res:
            text = res.read().decode('utf-8', 'replace')
        if len(text) > 500 and '<html' in text[:2500].lower() and 'rba' in text.lower():
            return text
        reasons.append('urllib returned unexpected/empty HTML')
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        reasons.append('urllib: ' + str(exc)[:200])
    raise RuntimeError('RBA official release download failed; old verified decision retained. '
                       + ' / '.join(reasons))


def check_valid(data):
    if data.get('series')!='RBA_DECISION' or data.get('country')!='AU':raise ValueError('RBA decision identifier invalid')
    m=data.get('latest_meeting') or {}
    if m.get('action') not in ('hike','cut','hold'):raise ValueError('RBA action invalid')
    day=dt.date.fromisoformat(m['date']);eff=dt.date.fromisoformat(m['effective_date'])
    if m.get('action')=='hold':
        if eff>day:raise ValueError('RBA hold cannot have future existing-policy effective date')
    elif not (0<=(eff-day).days<=7):
        raise ValueError('RBA policy change date and effective date inconsistent')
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


# Exact schedule boundaries, verified against the RBA Monetary Policy Board calendar.
# Never extrapolate an unverified future meeting date.
NEXT_CONFIRMED = {'2026-11-03':'2026-12-08', '2026-12-08':'2027-02-09'}

class MeetingLinks(HTMLParser):
    """Collect named official statement links from the RBA decisions YEAR listing."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.link=None;self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.link={'url':dict(attrs).get('href',''),'name':[]}
    def handle_data(self,data):
        if self.link is not None:self.link['name'].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.link is not None:
            self.link['name']=' '.join(''.join(self.link['name']).split())
            self.links.append(self.link)
            self.link=None


def latest_official_statement(index_html, year):
    page=MeetingLinks();page.feed(index_html)
    candidates=[]
    for link in page.links:
        d=parse_date(link['name'])
        if not d or d.year!=year:continue
        url=urljoin('https://www.rba.gov.au/monetary-policy/int-rate-decisions/'+str(year)+'/',link['url'])
        u=urlparse(url)
        if u.scheme!='https' or u.hostname!='www.rba.gov.au' or not STATEMENT_RE.fullmatch(u.path):continue
        candidates.append((d,url))
    if not candidates:
        raise RuntimeError('No dated RBA policy decision releases found in official year index; preserve verified JSON')
    date,url=max(candidates)
    now=dt.datetime.now(ZoneInfo('Australia/Sydney')).date()
    if date>now:raise RuntimeError('Official index shows future decision; cannot verify it yet')
    return date.isoformat(),url


def extract_board_action(statement_text):
    # Read only the first policy-decision sentence, not alternative votes or forecasts.
    # Support explicit hold, increase and decrease; never infer a hold from unchanged rates.
    text=' '.join(statement_text.split())
    start=re.search(r'\b(?:the\s+)?Board\s+decided\s+to\b', text, re.I)
    if not start:raise RuntimeError('Statement does not explicitly say Board decided to ...')
    segment=text[start.start():start.start()+320]
    change=re.search(r'\b(?:Board\s+decided\s+to)\s+(increase|raise|lift|reduce|lower|decrease)\s+the\s+cash\s+rate\s+target\s+by\s+(\d+(?:\.\d+)?)\s+basis\s+points?\s+to\s+(\d+(?:\.\d+)?)\s+per\s+cent\b',segment,re.I)
    if change:
        direction=1 if change.group(1).lower() in ('increase','raise','lift') else -1
        return ('hike' if direction>0 else 'cut'),round(direction*float(change.group(2)),4),float(change.group(3))
    hold=re.search(r'\b(?:Board\s+decided\s+to)\s+(?:leave|keep|maintain)\s+the\s+cash\s+rate\s+target\s+(?:unchanged\s+)?at\s+(\d+(?:\.\d+)?)\s+per\s+cent\b',segment,re.I)
    if not hold:
        hold=re.search(r'\b(?:Board\s+decided\s+to)\s+(?:leave|keep)\s+the\s+cash\s+rate\s+target\s+at\s+(\d+(?:\.\d+)?)\s+per\s+cent\s+unchanged\b',segment,re.I)
    if hold:return 'hold',0.0,float(hold.group(1))
    raise RuntimeError('Cannot safely parse explicit RBA decision action, value and bp; preserve verified JSON')


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--check',action='store_true',help='offline JSON validation, no network or writes')
    a.add_argument('--page',type=Path,help='offline official decisions YEAR index HTML fixture')
    a.add_argument('--release',type=Path,help='offline matching official statement HTML fixture')
    args=a.parse_args()
    if bool(args.page)!=bool(args.release):a.error('--page and --release must be used together')
    previous=None
    if OUT.exists():
        previous=json.loads(OUT.read_text(encoding='utf-8'))
        check_valid(previous)
    if args.check:
        if not previous:raise RuntimeError('RBA verified meeting record missing')
        m=check_valid(previous)
        print('검증 OK: RBA 저장된 공식 회의 기록',m['date'],m['action'],str(m['after'])+'%')
        sydney=dt.datetime.now(ZoneInfo('Australia/Sydney')).date().isoformat()
        if previous.get('next_scheduled_decision_date') and sydney>=previous['next_scheduled_decision_date']:
            print('[안내] 다음 회의 예정일 도래: 새 공식 발표 확인 전까지 화면의 최신 결과는 재확인 중')
        return
    policy=read_policy()
    year=dt.datetime.now(ZoneInfo('Australia/Sydney')).year
    index_url=BASE+str(year)+'/'
    page=args.page.read_text(encoding='utf-8') if args.page else download(index_url)
    date,url=latest_official_statement(page,year)
    rel=args.release.read_text(encoding='utf-8') if args.release else download(url)
    published,statement_text=parse_release(rel,url)
    if published!=date:raise RuntimeError('Official decision index and statement dates do not match')
    action,bp,after=extract_board_action(statement_text)
    if not (0<=after<=20 and abs(bp)<=200):raise RuntimeError('RBA release rate/bp outside safe range')
    # The verified policy effective date is the last actual rate change date.
    # For HOLD, retain this earlier date instead of creating a fictitious change.
    points=policy['points'];last=points[-1]
    if abs(after-float(last['value']))>.00001:
        raise RuntimeError('RBA release rate differs from the official policy JSON. Run policy collector first; preserve previous meeting')
    # Find the last REAL policy-rate change, not the last observation.
    changes = [current for prior, current in zip(points, points[1:])
               if abs(float(current['value']) - float(prior['value'])) > 1e-8]
    if not changes:
        raise RuntimeError('No verified policy rate change in available history')
    eff = changes[-1]['date']
    if dt.date.fromisoformat(eff) > dt.date.fromisoformat(date):
        raise RuntimeError('Policy rate change later than decision; preserve JSON')
    before = round(after-bp/100,4)
    if action!='hold':
        diff=(dt.date.fromisoformat(eff)-dt.date.fromisoformat(date)).days
        if not (0<=diff<=7):raise RuntimeError('Latest policy change date inconsistent with decision date')
    else:
        if dt.date.fromisoformat(eff)>dt.date.fromisoformat(date):raise RuntimeError('Hold effective date cannot be later than decision')
        before=after
    latest={'date':date,'effective_date':eff,'action':action,
            'before':before,'after':after,'change_bp':bp,'statement_url':url}
    data={'series':'RBA_DECISION','country':'AU',
          'source':'Reserve Bank of Australia (official Monetary Policy Decisions listing and Board statement)',
          'source_url':index_url,'latest_meeting':latest,
          'next_scheduled_decision_date':NEXT_CONFIRMED.get(date)}
    check_valid(data)
    if previous and date<previous['latest_meeting']['date']:
        raise RuntimeError('Source older than prior verified release; old JSON preserved')
    if previous and date==previous['latest_meeting']['date']:
        m=previous['latest_meeting']
        if any(m[k]!=latest[k] for k in ('action','before','after','change_bp')):
            raise RuntimeError('Same-date official policy outcome disagrees with saved data; manual review required')
        print('새 공식 회의 발표 없음: 기존 검증 발표 유지',date,action)
        return
    if previous==data:
        print('변경 없음: 이미 검증된 RBA 회의 결과 유지',date,action)
        return
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=OUT.with_name(OUT.name+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(OUT)
    print('RBA 공식 회의 검증:',date,action,f'{after:.2f}% ({bp:+g}bp)')
    print('정책금리 마지막 적용일:',eff,'(동결인 경우 회의일과 다를 수 있음)')
    print('출처:',url)


if __name__=='__main__':main()
