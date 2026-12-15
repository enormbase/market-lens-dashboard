#!/usr/bin/env python3
"""Market Lens V4.30.3 — ECB decision collector, standalone verification stage.
--check: read only. --apply: atomically write data/ecb_decision.json after validation.
The official DFR effective-date history is never modified by this script.
"""
from __future__ import annotations
import argparse
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
OUT = HERE / 'data/ecb_decision.json'
POLICY = HERE / 'data/ecb_dfr.json'
BASE = 'https://www.ecb.europa.eu'
INDEX = BASE + '/press/govcdec/mopo/html/index.en.html'
CALENDAR = BASE + '/press/calendars/mgcgc/html/index.en.html'
TZ = ZoneInfo('Europe/Berlin')
SNIPPET = re.compile(r'/press/govcdec/mopo/(20\d{2})/html/index_include\.en\.html')
RELEASE = re.compile(r'ecb\.mp(\d{6})~[a-f0-9]+\.en\.html')
MONTHS = {m:i for i,m in enumerate('January February March April May June July August September October November December'.split(),1)}
NUM = r'(-?\d{1,2}(?:\.\d{1,3})?)'
ENGDATE = r'(\d{1,2} [A-Za-z]+ 20\d{2})'


def fail(message):
    raise RuntimeError(message)


def norm(s):
    return re.sub(r'\s+', ' ', s.replace('\u00a0',' ')).strip()


def official(url):
    p=urlparse(url)
    if p.scheme!='https' or p.netloc!='www.ecb.europa.eu' or p.query or p.fragment:
        fail('Unexpected ECB source URL: '+url)
    return url


def download(url):
    official(url)
    r=subprocess.run(['curl','-fLsS','--compressed','--proto','=https','--proto-redir','=https',
        '--connect-timeout','15','--max-time','45','--retry','2','--retry-delay','2',
        '-A','Mozilla/5.0',url],capture_output=True,timeout=150)
    if r.returncode or not 100 < len(r.stdout) < 5_000_000:
        fail(f'ECB source unavailable (curl={r.returncode}): {url}')
    return r.stdout


class Doc(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True)
        self.snippets=[]; self.hrefs=[]; self.blocks=[]; self.active=None; self.skip=0
        self.feed(raw.decode('utf-8-sig') if isinstance(raw,bytes) else raw)
        self.close()
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','noscript'):
            self.skip+=1
        if self.skip: return
        if a.get('data-snippets'): self.snippets.extend(a['data-snippets'].split(','))
        if tag=='a' and a.get('href'): self.hrefs.append(a['href'])
        if tag in ('p','h1','h2','dt','dd'):
            if self.active: self.finish()
            self.active=(tag,a,[])
        elif tag=='br' and self.active: self.active[2].append(' ')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip: self.skip-=1; return
        if not self.skip and self.active and tag==self.active[0]: self.finish()
    def handle_data(self,data):
        if not self.skip and self.active: self.active[2].append(data)
    def finish(self):
        t,a,parts=self.active
        self.blocks.append((t,a,norm(''.join(parts))))
        self.active=None


def english_day(s):
    d,m,y=norm(s).split()
    return date(int(y),MONTHS[m],int(d)).isoformat()


def iso(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',s): fail('Invalid ISO date')
    return date.fromisoformat(s)


def snippets(raw):
    found={}
    for rel in Doc(raw).snippets:
        url=urljoin(INDEX,rel.strip()); m=SNIPPET.fullmatch(urlparse(url).path)
        if m:
            official(url); year=int(m[1])
            if year in found and found[year]!=url: fail('Ambiguous ECB annual list')
            found[year]=url
    if not found: fail('Official index contains no annual decision snippets')
    return found


def release_links(raw,year,today):
    found={}
    for href in Doc(raw).hrefs:
        p=urlparse(href); m=RELEASE.fullmatch(p.path.rsplit('/',1)[-1])
        if not m: continue
        if p.netloc and (p.netloc!='www.ecb.europa.eu' or p.scheme not in ('','https')): fail('Non-ECB release link')
        if p.query or p.fragment: continue
        s=m[1]; day=date(2000+int(s[:2]),int(s[2:4]),int(s[4:6]))
        if day.year!=year: fail('Decision link outside annual snippet year')
        if day>today: continue
        url=f'{BASE}/press/pr/date/{year}/html/{m[0]}'
        if day.isoformat() in found and found[day.isoformat()]!=url: fail('Ambiguous release date')
        found[day.isoformat()]=url
    return found


def calendar_days(raw):
    days=set(); last=None
    for tag,_,s in Doc(raw).blocks:
        if tag=='dt':
            m=re.fullmatch(r'(\d{1,2})/(\d{1,2})/(20\d{2})',s)
            last=date(int(m[3]),int(m[2]),int(m[1])).isoformat() if m else None
        elif tag=='dd':
            if re.search(r'(?<!non-)monetary policy meeting\b',s,re.I) and re.search(r'\bDay\s*2\b',s,re.I):
                if not last: fail('ECB Day 2 meeting has no date')
                days.add(last)
    if not days: fail('No monetary-policy Day 2 dates on ECB calendar')
    return sorted(days)


def parse_release(raw,day,url):
    doc=Doc(raw); blocks=doc.blocks
    if not any(t=='h1' and s.lower()=='monetary policy decisions' for t,a,s in blocks): fail('Unexpected ECB release title')
    published=[english_day(s) for t,a,s in blocks if t=='p' and 'ecb-publicationDate' in a.get('class','').split()]
    if published!=[day]: fail('Release publication date does not match list')
    paragraphs=[s for t,a,s in blocks if t=='p']
    lead=next((s for s in paragraphs if re.match(r'The Governing Council (?:today )?decided to ',s,re.I)),None)
    if not lead: fail('ECB policy decision sentence missing')
    first=lead.split('. ',1)[0]
    hold=re.search(r'\bkeep\s+the three key ECB interest rates unchanged\b',first,re.I)
    change=re.search(r'\b(raise|lower)\s+the three key ECB interest rates by\s+(\d+(?:\.\d+)?)\s+basis points\b',first,re.I)
    if bool(hold)==bool(change): fail('Unsupported or ambiguous ECB policy action')
    rate_pattern=re.compile(r'interest rates on the deposit facility,\s*the main refinancing operations and the marginal lending facility\s+will\s+(remain unchanged at|be increased to|be decreased to)\s+'+NUM+r'\s*%,\s*'+NUM+r'\s*%\s+and\s+'+NUM+r'\s*%\s+respectively(?:,?\s+with effect from\s+'+ENGDATE+r')?\b',re.I)
    matches=[m for s in paragraphs for m in rate_pattern.finditer(s)]
    if len(matches)!=1: fail('Cannot uniquely parse official ECB DFR and effective date')
    m=matches[0]; wording=m[1].lower(); after=float(m[2]); eff=english_day(m[5]) if m[5] else None
    if hold:
        if wording!='remain unchanged at' or eff: fail('Contradictory ECB hold wording')
        action='hold'; bp=0.0
    else:
        action='hike' if change[1].lower()=='raise' else 'cut'
        bp=float(change[2])*(1 if action=='hike' else -1)
        if wording!=('be increased to' if action=='hike' else 'be decreased to') or not eff or not 0<= (iso(eff)-iso(day)).days<=14 or not 0<abs(bp)<=200:
            fail('Contradictory ECB change or effective date')
    before=round(after-bp/100,6)
    if not all(-5<=v<=20 for v in (before,after)): fail('ECB DFR outside plausible range')
    return {'date':day,'action':action,'change_bp':bp,'before':before,'after':after,'effective_date':eff,'statement_url':url}


def load_history(today):
    j=json.loads(POLICY.read_text(encoding='utf-8')); pts=j.get('points') or []
    if j.get('series')!='ECB_DFR' or j.get('country')!='EA' or j.get('frequency')!='policy_effective_dates' or len(pts)<18 or j.get('as_of')!=pts[-1].get('date'): fail('Invalid DFR JSON identity/history')
    prior=None
    for p in pts:
        day=iso(p['date']); v=p['value']
        if prior and day<=prior or type(v) not in (int,float) or not math.isfinite(v) or not -5<=v<=20: fail('Malformed DFR history')
        prior=day
    active=[p for p in pts if iso(p['date'])<=today]
    changes=[(a,b) for a,b in zip(active,active[1:]) if a['value']!=b['value']]
    if not changes: fail('Missing active DFR change history')
    return pts,active,changes[-1]


def equal(a,b): return abs(float(a)-float(b))<0.001


def verify_change(m, pair):
    a,b=pair
    if m['action']=='hold' or m['effective_date']!=b['date'] or not equal(m['before'],a['value']) or not equal(m['after'],b['value']) or not equal(m['change_bp'],(b['value']-a['value'])*100):
        fail('ECB announcement does not match official DFR change record')


def verify_latest(m,active,last_pair,today):
    if m['action']=='hold':
        at_meeting=[p for p in active if p['date']<=m['date']]
        if not at_meeting or not equal(at_meeting[-1]['value'],m['after']) or not equal(active[-1]['value'],m['after']) or last_pair[1]['date']>m['date']:
            fail('ECB hold does not match effective DFR history')
    else:
        if iso(m['effective_date'])>today: fail('PENDING: announced ECB change is not yet effective; keep previously verified decision')
        verify_change(m,last_pair)
        if not equal(active[-1]['value'],m['after']): fail('New rate not yet confirmed by DFR')


def collect(old,today):
    _,active,pair=load_history(today)
    old_meeting=old.get('latest_confirmed') or {}
    if old and (old.get('series')!='ECB_MEETING' or not old_meeting.get('date')): fail('Existing ECB decision JSON identity mismatch')
    annual=snippets(download(INDEX)); releases={}
    # Include previous year for January and the last effective change's year (plus preceding year).
    years={today.year,today.year-1,iso(pair[1]['date']).year,iso(pair[1]['date']).year-1}
    for year in sorted(years & annual.keys(),reverse=True):
        releases.update(release_links(download(annual[year]),year,today))
    if not releases: fail('No official ECB decision links found')
    latest_day=max(releases)
    if old_meeting.get('date','')>latest_day: fail('Official list older than saved decision')
    days=calendar_days(download(CALENDAR))
    if any(latest_day<d<today.isoformat() for d in days): fail('Scheduled meeting passed but newer official decision missing')
    old_next=old.get('next_meeting')
    if old_next and latest_day<old_next<today.isoformat(): fail('Previously confirmed meeting date passed without newer release')
    upcoming=[d for d in days if d>latest_day and d>=today.isoformat()]
    if not upcoming: fail('No upcoming official monetary-policy meeting')
    latest=parse_release(download(releases[latest_day]),latest_day,releases[latest_day])
    old_pending=old.get('pending_meeting')
    if old_pending:
        if latest_day!=old_pending['date'] or any(latest.get(k)!=old_pending.get(k) for k in ('date','action','before','after','change_bp','effective_date','statement_url')):
            fail('Stored pending ECB announcement conflicts with current official release; manual review required')
    # V4.30.7.4a: preserve the official effective-date history; do not invent a new point.
    waiting=latest['action']!='hold' and not equal(active[-1]['value'],latest['after'])
    if not waiting:
        verify_latest(latest,active,pair,today)
    # The last change must be backed by the official statement for its precise effective date.
    eff=iso(pair[1]['date']); candidates=[d for d in releases if 0<=(eff-iso(d)).days<=14]
    if not candidates: fail('No official release matching latest effective DFR date')
    matched=[]
    for d in sorted(candidates,reverse=True):
        m=latest.copy() if d==latest_day else parse_release(download(releases[d]),d,releases[d])
        if m['action']!='hold' and m['effective_date']==eff.isoformat():
            verify_change(m,pair); matched.append(m)
    if len(matched)!=1: fail('Last ECB change announcement cannot be uniquely verified')
    last=matched[0]
    if waiting:
        effective=iso(latest['effective_date'])
        prior_days=sorted(d for d in releases if d<latest_day)
        if (old.get('country')!='EA' or not old_meeting or not prior_days or prior_days[-1]!=old_meeting['date']
            or latest_day<=old_meeting['date'] or active[-1]['date']>=latest['effective_date']
            or not equal(active[-1]['value'],latest['before'])
            or not equal(old_meeting['after'],latest['before'])
            or today>effective+timedelta(days=7)):
            fail('ECB mismatch is not a validated normal publication delay')
        prior=parse_release(download(releases[prior_days[-1]]),prior_days[-1],releases[prior_days[-1]])
        fields=('date','action','before','after','change_bp','effective_date','statement_url')
        if any(prior.get(k)!=old_meeting.get(k) for k in fields) or any(last.get(k)!=(old.get('last_change_decision') or {}).get(k) for k in fields):
            fail('ECB prior official evidence does not match saved verified state')
        verify_latest(prior,active,pair,today)
        p=dict(latest,series_as_of=active[-1]['date'])
        if old_pending and p['series_as_of']<old_pending['series_as_of']:fail('ECB pending observation regressed')
        print('PENDING: official ECB announcement verified; effective DFR not yet recorded')
        return dict(old,pending_meeting=p,next_meeting=upcoming[0])
    if old_meeting.get('date')==latest_day:
        for field in ('action','effective_date','statement_url'):
            if old_meeting.get(field)!=latest.get(field): fail('Saved ECB decision conflicts with official release: '+field)
        for field in ('before','after','change_bp'):
            if not equal(old_meeting[field],latest[field]): fail('Saved ECB decision rates conflict')
        if old_meeting.get('first_verified_at_utc'): latest['first_verified_at_utc']=old_meeting['first_verified_at_utc']
    elif old_meeting:
        latest['first_verified_at_utc']=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    return {'series':'ECB_MEETING','country':'EA','source':'European Central Bank official monetary policy decisions, calendar and DFR effective-date cross-check','latest_confirmed':latest,'last_change_decision':last,'next_meeting':upcoming[0],'calendar_url':CALENDAR}


def main():
    p=argparse.ArgumentParser(description=__doc__); mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true'); mode.add_argument('--apply',action='store_true'); args=p.parse_args()
    old=json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
    result=collect(old,datetime.now(TZ).date())
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.check:
        print('PASS: ECB official releases, calendar and DFR cross-check; no file written'); return
    output=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if OUT.exists() and OUT.read_text(encoding='utf-8')==output:
        print('No decision change'); return
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=OUT.parent,prefix='.ecb-decision-',suffix='.tmp',delete=False) as f:
        f.write(output); tmp=Path(f.name)
    try: tmp.replace(OUT)
    finally: tmp.unlink(missing_ok=True)
    print('Saved:',OUT)


if __name__=='__main__': main()
