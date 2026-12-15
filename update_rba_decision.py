#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.30.5: independently verify RBA board decision/statement.

Policy target changes and monetary policy board MEETINGS are different datasets.
Never derive meeting 'hold' from unchanged daily cash-rate values.
Official monetary-policy decision INDEX lists every meeting, including holds.
A cash-rate change log does not establish the latest meeting result.
When official sources cannot be checked, retain verified JSON.

Usage: python3 update_rba_decision.py
       python3 update_rba_decision.py --check          # offline JSON check
       python3 update_rba_decision.py --check-live  # network validation, no writes
       python3 update_rba_decision.py --apply       # explicit write (default remains compatible)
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


CALENDAR='https://www.rba.gov.au/schedules-events/board-meeting-schedules.html'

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


def official_statements(index_html, year, today):
    page=MeetingLinks();page.feed(index_html)
    candidates={}
    for link in page.links:
        d=parse_date(link['name'])
        if not d or d.year!=year:continue
        url=urljoin(BASE+str(year)+'/',link['url'])
        u=urlparse(url)
        if u.scheme!='https' or u.netloc!='www.rba.gov.au' or not STATEMENT_RE.fullmatch(u.path) or u.query or u.fragment:continue
        if u.path.split('/')[2]!=str(year) or not u.path.split('/')[-1].startswith('mr-'+str(year)[-2:]+'-'):
            raise RuntimeError('RBA statement URL year mismatch')
        if d>today:raise RuntimeError('RBA index contains future decision')
        if d in candidates and candidates[d]!=url:raise RuntimeError('Conflicting RBA statement links for '+str(d))
        candidates[d]=url
    return candidates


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


class ScheduleTables(HTMLParser):
    """Only tables with official year captions and a monetary-policy header."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables=[]; self.table=None; self.row=None; self.cell=None; self.caption=False
    def handle_starttag(self,tag,attrs):
        if tag=='table':
            if self.table is not None:raise ValueError('Nested schedule table')
            self.table={'caption':[], 'rows':[]}
        elif self.table is not None:
            if tag=='caption':self.caption=True
            elif tag=='tr':self.row=[]
            elif tag in ('th','td') and self.row is not None:self.cell=[]
    def handle_data(self,text):
        if self.caption and self.table is not None:self.table['caption'].append(text)
        if self.cell is not None:self.cell.append(text)
    def handle_endtag(self,tag):
        if self.table is None:return
        if tag=='caption':self.caption=False
        elif tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            self.table['rows'].append(self.row);self.row=None
        elif tag=='table':
            self.tables.append(self.table);self.table=None;self.row=None;self.cell=None;self.caption=False


def meeting_range(raw,year):
    s=' '.join(raw.split()).replace('–','-').replace('—','-').replace('−','-')
    m=re.fullmatch(r'(\d{1,2})(?:\s+([A-Za-z]+))?\s*-\s*(\d{1,2})\s+([A-Za-z]+)',s)
    if m:
        d1,m1,d2,m2=m.groups(); e=MONTHS.get(m2.lower()); b=MONTHS.get((m1 or m2).lower())
        if not b or not e:raise ValueError('Unknown RBA meeting month: '+raw)
        start=dt.date(year-(b>e),b,int(d1));end=dt.date(year,e,int(d2))
    else:
        m=re.fullmatch(r'(\d{1,2})\s+([A-Za-z]+)',s)
        if not m or m[2].lower() not in MONTHS:raise ValueError('Unknown RBA meeting format: '+raw)
        start=end=dt.date(year,MONTHS[m[2].lower()],int(m[1]))
    if not 0<=(end-start).days<=7:raise ValueError('Invalid RBA meeting duration: '+raw)
    return start,end


def parse_calendar(page):
    parser=ScheduleTables();parser.feed(page)
    result={};years=set()
    for table in parser.tables:
        cap=' '.join(''.join(table['caption']).split())
        match=re.fullmatch(r'Board meeting schedule (20\d{2})',cap,re.I)
        if not match:continue
        year=int(match[1]); col=None; months=set(); count=0
        if year in years:raise ValueError('Duplicate RBA calendar year')
        years.add(year)
        for cells in table['rows']:
            if cells and cells[0].lower()=='month':
                cols=[i for i,c in enumerate(cells) if c.lower()=='monetary policy board']
                if len(cols)!=1:raise ValueError('RBA Monetary Policy Board header changed')
                col=cols[0];continue
            if not cells or cells[0].lower() not in MONTHS:continue
            if col is None:raise ValueError('RBA calendar missing header')
            month=MONTHS[cells[0].lower()]
            if month in months:raise ValueError('Duplicate RBA calendar month')
            months.add(month)
            if len(cells)==1:continue # official colspan row: no meeting
            if len(cells)<=col:raise ValueError('Missing RBA monetary-policy column')
            if not cells[col].strip() or cells[col].strip() in ('-','–','—'):continue
            start,end=meeting_range(cells[col],year)
            if end.month!=month or end in result:raise ValueError('RBA meeting month mismatch or duplicate')
            result[end]=start;count+=1
        if len(months)!=12 or count<1:raise ValueError('Incomplete RBA yearly schedule '+str(year))
    if not result:raise ValueError('No official monetary-policy calendar found')
    return result


def close(a,b):return abs(a-b)<.00001


def policy_history(policy,today):
    if policy.get('series')!='RBA_POLICY' or policy.get('country')!='AU' or policy.get('frequency')!='policy_effective_dates':raise ValueError('RBA policy identity invalid')
    rows=[]
    for p in policy['points']:
        day=dt.date.fromisoformat(p['date']);v=p['value']
        if not isinstance(v,(float,int)) or isinstance(v,bool) or not math.isfinite(v) or not 0<=v<=20 or day>today or (rows and day<=rows[-1][0]):raise ValueError('Invalid RBA policy history')
        rows.append((day,float(v)))
    if len(rows)<2 or str(rows[-1][0])!=policy.get('as_of'):raise ValueError('RBA policy as_of inconsistent')
    changes=[(b[0],a[1],b[1]) for a,b in zip(rows,rows[1:]) if not close(a[1],b[1])]
    if not changes:raise ValueError('RBA policy change history missing')
    return rows,changes[-1]


def build(policy,previous,today,get=download,now=None):
    rows,(effective,old_rate,new_rate)=policy_history(policy,today)
    schedule=parse_calendar(get(CALENDAR))
    if not any(d.year==today.year for d in schedule):raise RuntimeError('RBA calendar missing current year')
    index_cache={}; evidence={}
    def index(year):
        if year not in index_cache:index_cache[year]=official_statements(get(BASE+str(year)+'/'),year,today)
        return index_cache[year]
    # The year index can be empty/unavailable before its first scheduled meeting.
    # In that interval, previous-year statements remain the historical baseline.
    current_due=any(d.year==today.year and d<=today for d in schedule)
    try:current_page=get(BASE+str(today.year)+'/')
    except (RuntimeError,OSError) as exc:
        if current_due:raise
        print('RBA current-year index unavailable before first scheduled meeting:',type(exc).__name__)
        current={}
    else:
        current=official_statements(current_page,today.year,today)
    index_cache[today.year]=current
    if current:latest_day=max(current);latest_url=current[latest_day]
    else:
        if current_due:raise RuntimeError('Scheduled RBA meeting reached but no current-year decision found')
        prior=index(today.year-1)
        if not prior:raise RuntimeError('Prior-year RBA decision index empty')
        latest_day=max(prior);latest_url=prior[latest_day]
    due=[d for d in schedule if d<=today]
    if due and latest_day<max(due):raise RuntimeError('Scheduled RBA meeting reached; official decision not verified yet')
    def read(day,url):
        if day not in evidence:
            published,text=parse_release(get(url),url)
            if published!=str(day):raise RuntimeError('RBA index/release date mismatch')
            action,bp,after=extract_board_action(text)
            if not 0<=after<=20 or abs(bp)>200:raise ValueError('RBA rate/bp invalid')
            evidence[day]=(action,bp,after)
        return evidence[day]
    action,bp,after=read(latest_day,latest_url)
    announcement={'date':str(latest_day),'action':action,'before':round(after-bp/100,8),'after':after,'change_bp':bp,'statement_url':latest_url}
    fields=('date','action','before','after','change_bp','statement_url')
    saved_pending=(previous or {}).get('pending_meeting')
    if saved_pending and any(saved_pending.get(k)!=announcement[k] for k in fields):raise RuntimeError('RBA pending evidence changed or regressed; manual review required')
    if previous and latest_day<dt.date.fromisoformat(check_valid(previous)['date']):raise RuntimeError('RBA source older than saved decision')
    expected_bp=round((new_rate-old_rate)*100,4)
    expected_action='hike' if expected_bp>0 else 'cut'
    candidates={}
    for year in {effective.year,(effective-dt.timedelta(days=7)).year}:
        for day,url in index(year).items():
            if day<=latest_day and 0<=(effective-day).days<=7:candidates[day]=url
    matched=[]
    for day,url in sorted(candidates.items()):
        a,b,c=read(day,url)
        if a==expected_action and close(b,expected_bp) and close(c,new_rate) and close(c-b/100,old_rate):matched.append((day,url))
    if len(matched)!=1:raise RuntimeError('Cannot uniquely verify last RBA rate-change decision against effective history')
    change_day,change_url=matched[0]
    change={'date':str(change_day),'effective_date':str(effective),'action':expected_action,'before':old_rate,'after':new_rate,'change_bp':expected_bp,'statement_url':change_url}
    if not close(after,rows[-1][1]):
        # No inferred effective date: the statement supplies action/bp/target;
        # the official target history independently supplies the actual effective date.
        if not previous or action not in ('hike','cut') or not close(announcement['before'],rows[-1][1]) or not 0<=announcement['before']<=20 or not 0<abs(bp)<=200:
            raise RuntimeError('RBA conflicting statement and policy target')
        old=check_valid(previous)
        prior_change=previous.get('last_change_decision') or {}
        if not (dt.date.fromisoformat(old['date'])<latest_day<=today<=latest_day+dt.timedelta(days=7)
                and rows[-1][0]<=latest_day and close(old['after'],announcement['before'])
                and all(prior_change.get(k)==change[k] for k in change)):
            raise RuntimeError('RBA pending prior evidence or date window invalid; recheck required')
        future=[d for d in schedule if d>latest_day]
        if not future:raise RuntimeError('Next official RBA meeting schedule not available')
        nxt=min(future)
        pending=dict(announcement,effective_date=None,series_as_of=str(rows[-1][0]))
        return dict(previous,pending_meeting=pending,next_scheduled_meeting_start=str(schedule[nxt]),next_scheduled_decision_date=str(nxt))
    if action=='hold':
        if effective>latest_day or change_day>=latest_day or not close(bp,0):raise RuntimeError('RBA hold chronology invalid')
        before=after
    else:
        if latest_day!=change_day or latest_url!=change_url or action!=expected_action or not close(bp,expected_bp):raise RuntimeError('RBA new change not independently verified')
        before=old_rate
    latest={'date':str(latest_day),'effective_date':str(effective),'action':action,'before':before,'after':after,'change_bp':bp,'statement_url':latest_url}
    future=[d for d in schedule if d>latest_day]
    if not future:raise RuntimeError('Next official RBA meeting schedule not available; retain previous data')
    nxt=min(future)
    data={'series':'RBA_DECISION','country':'AU','source':'Reserve Bank of Australia (official Monetary Policy Decisions listing, Board statements and meeting calendar; policy target history cross-check)','source_url':BASE+str(latest_day.year)+'/', 'latest_meeting':latest,'last_change_decision':change,'calendar_url':CALENDAR,'next_scheduled_meeting_start':str(schedule[nxt]),'next_scheduled_decision_date':str(nxt)}
    if previous:
        old=check_valid(previous)
        if latest['date']<old['date']:raise RuntimeError('RBA source older than stored decision')
        if latest['date']==old['date']:
            if any(latest[k]!=old[k] for k in ('date','action','before','after','change_bp','effective_date','statement_url')):raise RuntimeError('Same-date official RBA evidence changed; manual review required')
            if old.get('first_verified_at_utc'):latest['first_verified_at_utc']=old['first_verified_at_utc']
        else:
            now=now or dt.datetime.now(dt.timezone.utc)
            latest['first_verified_at_utc']=now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    check_valid(data)
    check_valid({'series':'RBA_DECISION','country':'AU','latest_meeting':change})
    return data


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true',help='Offline stored JSON validation (legacy)')
    mode.add_argument('--check-live',action='store_true',help='Official live verification, no writes')
    mode.add_argument('--apply',action='store_true',help='Write verified JSON (default)')
    args=p.parse_args()
    previous=json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else None
    if previous:check_valid(previous)
    if args.check:
        if not previous:raise RuntimeError('RBA verified meeting record missing')
        print('PASS stored RBA decision:',check_valid(previous));return
    today=dt.datetime.now(ZoneInfo('Australia/Sydney')).date()
    data=build(read_policy(),previous,today)
    print(json.dumps(data,ensure_ascii=False,indent=2))
    if data.get('pending_meeting'):print('PENDING: official RBA announcement; target effective-date history not yet confirmed')
    if args.check_live:
        print('PASS: RBA official statement and calendar; policy history pending; no file written' if data.get('pending_meeting') else 'PASS: RBA official statements, calendar and policy history; no file written');return
    if previous==data:
        print('Official RBA decision and calendar unchanged');return
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=OUT.with_name(OUT.name+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(OUT)
    print('Saved:',OUT)


if __name__=='__main__':main()
