#!/usr/bin/env python3
"""Market Lens V4.30.4 — official BOJ decisions and publication calendar.
Requires pypdf==6.21.4. --check never writes; --apply atomically writes only
boj_decision.json after all checks. No BIS observations are manufactured.
"""
from __future__ import annotations
import argparse
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from io import BytesIO
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
OUT = HERE / 'data/boj_decision.json'
POLICY = HERE / 'data/boj_policy.json'
BASE = 'https://www.boj.or.jp'
CALENDAR = BASE + '/en/mopo/mpmsche_minu/index.htm'
PAST = BASE + '/en/mopo/mpmsche_minu/past.htm'
JST = ZoneInfo('Asia/Tokyo')
MONTHS = {x.lower(): i for i, x in enumerate(('January','February','March','April','May','June','July','August','September','October','November','December'), 1)}
MONTHS.update({x[:3]: i for x, i in list(MONTHS.items())})
MONTHS['sept'] = 9
MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?'
DATE_TOKEN = re.compile(r'(?:(?P<m>'+MONTH+r')\s+)?(?P<d>\d{1,2})\s*\((?:Mon|Tues?|Wed|Thurs?|Fri|Sat|Sun)\.?\)', re.I)
PATHS = {'statement':r'/en/mopo/mpmdeci/mpr_(20\d{2})/k(\d{6})[a-z]\.pdf',
         'opinions':r'/en/mopo/mpmsche_minu/opinion_(20\d{2})/opi(\d{6})\.pdf',
         'minutes':r'/en/mopo/mpmsche_minu/minu_(20\d{2})/g(\d{6})\.pdf'}

def fail(message):
    raise RuntimeError(message)

def norm(s):
    return re.sub(r'\s+', ' ', s.replace('\u00a0',' ')).strip()

def iso(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s): fail('Invalid ISO date: '+str(s))
    return date.fromisoformat(s)

def rate(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or not -5 <= x <= 20:
        fail('Invalid policy rate: '+str(x))
    return float(x)

def equal(a,b): return abs(a-b)<0.001

def official_pdf(raw,kind,meeting):
    u=urlparse(urljoin(BASE,raw))
    m=re.fullmatch(PATHS[kind],u.path)
    if (u.scheme!='https' or u.netloc!='www.boj.or.jp' or u.query or u.fragment or not m
        or m[1]!=str(meeting.year) or m[2]!=meeting.strftime('%y%m%d')):
        fail(f'Invalid BOJ {kind} URL or meeting date: {raw}')
    return u.geturl()

def download(url,pdf=False):
    p=urlparse(url)
    if p.scheme!='https' or p.netloc!='www.boj.or.jp': fail('Non-BOJ source')
    r=subprocess.run(['curl','-fLsS','--compressed','--proto','=https','--proto-redir','=https',
        '--connect-timeout','12','--max-time','45','--retry','2','--retry-delay','2',
        '-A','Mozilla/5.0',url],capture_output=True,timeout=150)
    if r.returncode or not 300<len(r.stdout)<15_000_000:
        fail(f'BOJ source unavailable: {url} (curl={r.returncode})')
    if pdf and not r.stdout.startswith(b'%PDF-'): fail('Expected official PDF: '+url)
    return r.stdout

class Calendar(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.table=None; self.row=None; self.cell=None; self.caption=None; self.header=None; self.tables=[]
    def handle_starttag(self,tag,attrs):
        if tag=='table': self.table={'caption':'','header':'','rows':[]}
        if self.table is None: return
        if tag=='caption': self.caption=[]
        if tag=='th': self.header=[]
        if tag=='tr': self.row=[]
        if tag=='td' and self.row is not None: self.cell={'text':'','links':[]}
        if tag=='a' and self.cell is not None:
            href=dict(attrs).get('href');
            if href: self.cell['links'].append(href)
        if tag=='br' and self.cell is not None: self.cell['text']+=' '
    def handle_data(self,s):
        if self.caption is not None: self.caption.append(s)
        if self.header is not None: self.header.append(s)
        if self.cell is not None: self.cell['text']+=s
    def handle_endtag(self,tag):
        if self.table is None:return
        if tag=='caption' and self.caption is not None:
            self.table['caption']=norm(''.join(self.caption));self.caption=None
        if tag=='th' and self.header is not None:
            self.table['header']+=' '+norm(''.join(self.header));self.header=None
        if tag=='td' and self.cell is not None:
            self.row.append(self.cell);self.cell=None
        if tag=='tr' and self.row is not None:
            if self.row:self.table['rows'].append(self.row)
            self.row=None
        if tag=='table':self.tables.append(self.table);self.table=None

def dates_in_cell(text,year):
    text=norm(text)
    # Remove file-size labels before looking for explicit cross-year release dates.
    text=re.sub(r'\[PDF[^\]]*\]','',text,flags=re.I)
    explicit=re.findall(r'\b(20\d{2})\b',text)
    if explicit:
        if len(set(explicit))!=1:fail('Ambiguous calendar year: '+text)
        year=int(explicit[0])
    result=[];month=None
    for m in DATE_TOKEN.finditer(text):
        if m['m']: month=MONTHS[m['m'].rstrip('.').lower()]
        if month is None:fail('Missing month: '+text)
        result.append(date(year,month,int(m['d'])))
    return result

def doc_cell(cell,kind,meeting,today):
    dates=dates_in_cell(cell['text'],meeting.year)
    if not dates:
        if cell['links']:fail('BOJ document link without release date')
        return {'meeting_date':str(meeting),'release_date':None,'url':None}
    if len(dates)!=1 or dates[0]<meeting:fail('Invalid BOJ document release date')
    links=cell['links']
    if len(links)>1:fail('Ambiguous BOJ document links')
    url=official_pdf(links[0],kind,meeting) if links else None
    if url and dates[0]>today:fail('BOJ PDF linked ahead of stated release date')
    return {'meeting_date':str(meeting),'release_date':str(dates[0]),'url':url}

def parse_calendar(raw,today,min_year):
    p=Calendar();p.feed(raw.decode('utf-8-sig'));p.close();rows={}
    for t in p.tables:
        y=re.fullmatch(r'Table\s*:\s*(20\d{2})',t['caption'],re.I)
        if not y or 'date of mpm' not in t['header'].lower():continue
        year=int(y[1])
        if year<min_year:continue
        for cells in t['rows']:
            if len(cells)!=4:fail(f'Unexpected BOJ {year} calendar columns')
            ds=dates_in_cell(cells[0]['text'],year)
            if not ds or len(ds)>2 or ds!=sorted(set(ds)) or any(d.year!=year for d in ds):
                fail('Invalid MPM dates: '+cells[0]['text'])
            end=ds[-1]; links=cells[0]['links']
            if len(links)>1:fail('Ambiguous BOJ statement links')
            statement=official_pdf(links[0],'statement',end) if links else None
            if statement and end>today:fail('Future BOJ statement link')
            item={'start_date':str(ds[0]),'date':str(end),'statement_url':statement,
                  'opinions':doc_cell(cells[2],'opinions',end,today),
                  'minutes':doc_cell(cells[3],'minutes',end,today)}
            if str(end) in rows and rows[str(end)]!=item:fail('Conflicting BOJ calendar rows')
            rows[str(end)]=item
    if not rows:fail('No supported BOJ calendar rows')
    return rows

def parse_statement(text,meeting):
    text=norm(text)
    # PDF text layers can split this word (e.g. 'operati ons').
    # Repair only the known keyword; do not loosen decision/target checks.
    text=re.sub(r'\b' + r'\s*'.join('operations') + r'\b', 'operations', text, flags=re.I)
    text=re.sub(r'\b(20\d)\s+(\d)\b',r'\1\2',text)
    m=re.search(r'\b('+MONTH+r')\s+(\d{1,2}),\s*(20\d{2})\s+Bank of Japan\b',text,re.I)
    if not m or date(int(m[3]),MONTHS[m[1].rstrip('.').lower()],int(m[2]))!=meeting:
        fail('BOJ PDF publication date mismatch: '+str(meeting))
    if not re.search(r'(?:Statement on Monetary Policy|Change in the Guideline for Money Market Operations)',text,re.I):
        fail('BOJ PDF title not recognized')
    # Match the explicit overnight call-rate guideline, not the deposit/loan rates or dissent.
    anchor=re.search(r'\bdecided\b.{0,180}?\b(?:following guideline|guideline) for money market operations\b',text,re.I)
    if not anchor:fail('BOJ operative money-market guideline not found')
    body=text[anchor.end():anchor.end()+420]
    targets=re.findall(r'\bThe Bank will encourage the uncollateralized overnight call rate to (?:remain|be) at around\s+(-?\d+(?:\.\d+)?)\s+percent\b',body,re.I)
    if len(targets)!=1:fail('BOJ overnight call target not uniquely identified')
    value=rate(float(targets[0]))
    effective=[]
    for x in re.finditer(r'\b(?:the )?new guideline for money market operations will (?:be effective|take effect) from\s+('+MONTH+r')\s+(\d{1,2}),\s*(20\d{2})\b',text,re.I):
        effective.append(date(int(x[3]),MONTHS[x[1].rstrip('.').lower()],int(x[2])))
    if len(set(effective))>1:fail('Conflicting BOJ guideline effective dates')
    return {'target':value,'effective_date':effective[0] if effective else None}

def read_statement(row):
    from pypdf import PdfReader
    raw=download(row['statement_url'],pdf=True)
    reader=PdfReader(BytesIO(raw))
    if not 1<=len(reader.pages)<=100:fail('Unexpected BOJ PDF page count')
    return parse_statement(reader.pages[0].extract_text() or '',iso(row['date']))

def load_policy(today):
    j=json.loads(POLICY.read_text(encoding='utf-8'))
    if j.get('series')!='BOJ_POLICY' or j.get('country')!='JP' or not isinstance(j.get('points'),list) or len(j['points'])<1000:
        fail('Invalid BIS BOJ policy dataset')
    pts=[(iso(p['date']),rate(p['value'])) for p in j['points']]
    days=[d for d,v in pts]
    if days!=sorted(set(days)) or days[-1]>today or j.get('as_of')!=str(days[-1]):fail('Invalid BIS chronology or as_of')
    return pts

def build(rows,pts,today,read=read_statement,verify_doc=None,old=None):
    ordered=sorted(rows.values(),key=lambda r:r['date'])
    today_s=str(today)
    published=[i for i,r in enumerate(ordered) if r['statement_url'] and r['date']<=today_s]
    if not published:fail('No BOJ statement published')
    i=published[-1]; latest=ordered[i]
    if any(r['date']<today_s and not r['statement_url'] for r in ordered[i+1:]):fail('Scheduled BOJ meeting passed without verified statement link')
    if i+1>=len(ordered):fail('Next official MPM not available')
    cache={}
    def evidence(idx):
        if idx<0 or not ordered[idx]['statement_url']:fail('Missing immediately preceding official statement')
        if idx not in cache:cache[idx]=read(ordered[idx])
        return cache[idx]
    def decision(idx):
        cur,prev=evidence(idx),evidence(idx-1)
        meeting=iso(ordered[idx]['date']);before,after=prev['target'],cur['target']
        bp=round((after-before)*100,4);action='hold' if equal(after,before) else 'hike' if after>before else 'cut'
        eff=cur['effective_date']
        if action=='hold':
            if eff is not None:fail('Same target with new guideline effective date: review required')
        elif eff is None or not meeting<=eff<=meeting+timedelta(days=30):
            fail('New BOJ target not yet effective, or official effective date unavailable')
        return {'date':str(meeting),'action':action,'before':before,'after':after,'change_bp':bp,
                'effective_date':str(eff) if eff else None,'statement_url':ordered[idx]['statement_url'],
                'previous_statement_url':ordered[idx-1]['statement_url']}
    m=decision(i)
    changes=[(a,b) for a,b in zip(pts,pts[1:]) if not equal(a[1],b[1])]
    if not changes:fail('No actual BIS change to verify')
    a,b=changes[-1]
    old=old or {}; previous=old.get('latest_confirmed') or {}; old_pending=old.get('pending_meeting')
    fields=('date','action','before','after','change_bp','effective_date','statement_url','previous_statement_url')
    if old_pending and (m['date']!=old_pending['date'] or any(m.get(k)!=old_pending.get(k) for k in fields)):
        fail('Stored pending BOJ announcement conflicts with current official release; manual review required')
    if pts[-1][0]<iso(m['date']) or not equal(pts[-1][1],m['after']):
        # For an unchanged target, keep the existing stricter hold verification.
        # Never classify a conflicting observation on/after the effective date as delay.
        if m['action']=='hold' or not m['effective_date']:fail('Latest BOJ hold not confirmed by BIS observation')
        if not 0<abs(m['change_bp'])<=200:fail('BOJ pending rate change outside supported range')
        eff=iso(m['effective_date']); last=old.get('last_change_decision') or {}
        if (old.get('series')!='BOJ_MEETING' or old.get('country')!='JP'
            or not previous or m['date']<=previous['date'] or ordered[i-1]['date']!=previous['date']
            or any(decision(i-1).get(k)!=previous.get(k) for k in fields)
            or not equal(m['before'],previous['after']) or not equal(pts[-1][1],m['before'])
            or pts[-1][0]>=eff or pts[-1][0]<iso(previous['date'])
            or (iso(m['date'])-pts[-1][0]).days>14 or today>eff+timedelta(days=7)
            or last.get('first_bis_observation_date')!=str(b[0])
            or not a[0]<iso(last['effective_date'])<=b[0]<=iso(last['effective_date'])+timedelta(days=7)
            or not equal(last['before'],a[1]) or not equal(last['after'],b[1])):
            fail('BOJ mismatch is not a validated normal publication delay')
        p=dict(m,series_as_of=str(pts[-1][0]))
        if old_pending and p['series_as_of']<old_pending['series_as_of']:fail('BOJ pending observation regressed')
        print('PENDING: official BOJ announcement verified; BIS observation not yet recorded')
        return dict(old,pending_meeting=p,next_meeting=ordered[i+1]['date'],next_meeting_start=ordered[i+1]['start_date'])
    if m['action']!='hold' and iso(m['effective_date'])>today:fail('BOJ rate change observed before official effective date')
    # Start from the last actual BIS change; compare the adjacent BOJ statements.
    candidates=[idx for idx in published if b[0]-timedelta(days=37)<=iso(ordered[idx]['date'])<=b[0]]
    matches=[]
    for idx in reversed(candidates):
        cur=evidence(idx)
        if cur['effective_date'] is None:continue
        if not a[0]<cur['effective_date']<=b[0]<=cur['effective_date']+timedelta(days=7):continue
        c=decision(idx)
        if c['action']!='hold' and equal(c['before'],a[1]) and equal(c['after'],b[1]):matches.append(c)
    if len(matches)!=1:fail('Cannot uniquely match latest BIS rate change to official BOJ decision')
    change=matches[0];change['first_bis_observation_date']=str(b[0])
    if change['date']>m['date'] or not equal(change['after'],m['after']):fail('BOJ latest and last-change decisions disagree')
    if m['action']!='hold' and m['date']!=change['date']:fail('Latest BOJ change not matched to BIS')
    if m['action']=='hold' and not b[0]<iso(m['date']):fail('BIS changed on or after claimed hold meeting')
    payload={'series':'BOJ_MEETING','country':'JP',
        'source':'Bank of Japan official MPM calendar and policy statement PDFs; BIS WS_CBPOL D.JP cross-check',
        'latest_confirmed':m,'last_change_decision':change,'next_meeting':ordered[i+1]['date'],
        'next_meeting_start':ordered[i+1]['start_date'],'calendar_url':CALENDAR,'archive_url':PAST}
    for kind in ('opinions','minutes'):
        docs=[r[kind] for r in ordered]
        released=[d for d in docs if d['url'] and d['release_date']<=today_s]
        if not released:fail('No published BOJ '+kind)
        newest=max(released,key=lambda d:(d['release_date'],d['meeting_date']))
        if verify_doc:verify_doc(newest['url'])
        payload['latest_'+kind]=newest
        pending=[d for d in docs if not d['url'] and d['release_date'] and d['meeting_date']>newest['meeting_date']]
        payload['next_'+kind]=min(pending,key=lambda d:d['release_date']) if pending else None
    return payload

def preserve(old,new,now):
    if not old:return
    if old.get('series')!='BOJ_MEETING' or old.get('country')!='JP':fail('Existing BOJ decision identity invalid')
    prev=old['latest_confirmed'];cur=new['latest_confirmed']
    if cur['date']<prev['date']:fail('Official calendar regressed; preserve old JSON')
    for key in ('latest_confirmed','last_change_decision'):
        a,b=old[key],new[key]
        if b['date']<a['date']:fail('BOJ verified decision regressed: '+key)
        if a['date']==b['date']:
            for f in ('action','before','after','change_bp','effective_date','statement_url','previous_statement_url'):
                if a.get(f)!=b.get(f):fail('Previously verified decision conflicts: '+key+'.'+f)
    if prev['date']==cur['date']:
        if 'first_verified_at_utc' in prev:cur['first_verified_at_utc']=prev['first_verified_at_utc']
    else:cur['first_verified_at_utc']=now.isoformat(timespec='seconds').replace('+00:00','Z')
    for key in ('latest_opinions','latest_minutes'):
        a,b=old[key],new[key]
        if b['release_date']<a['release_date'] or b['meeting_date']<a['meeting_date']:fail('Published BOJ document regressed: '+key)

def main():
    p=argparse.ArgumentParser(description=__doc__);mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true');mode.add_argument('--apply',action='store_true');args=p.parse_args()
    today=datetime.now(JST).date();pts=load_policy(today)
    changes=[b[0] for a,b in zip(pts,pts[1:]) if not equal(a[1],b[1])]
    if not changes:fail('BIS actual change history unavailable')
    min_year=min(today.year-1,changes[-1].year-1)
    current=parse_calendar(download(CALENDAR),today,min_year)
    if not any(iso(d).year==today.year for d in current):fail('Current-year official calendar missing')
    past=parse_calendar(download(PAST),today,min_year) if min_year<=today.year-1 else {}
    for day,row in current.items():
        if day in past and past[day]!=row:fail('Current and archive BOJ calendar conflict')
    rows={**past,**current}
    old=json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
    payload=build(rows,pts,today,verify_doc=lambda url:download(url,pdf=True),old=old)
    preserve(old,payload,datetime.now(timezone.utc))
    output=json.dumps(payload,ensure_ascii=False,indent=2)+'\n'
    print(output,end='')
    if args.check:
        print('PASS: BOJ official calendar, statement PDFs, document links and BIS cross-check; no file written');return
    if OUT.exists() and OUT.read_text(encoding='utf-8')==output:
        print('Official BOJ decision unchanged');return
    OUT.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUT.parent,prefix='.boj-decision-',suffix='.tmp',delete=False) as f:
            temp=Path(f.name);f.write(output)
        temp.replace(OUT)
    finally:
        if temp is not None and temp.exists():temp.unlink()
    print('Saved:',OUT)

if __name__=='__main__':main()
