#!/usr/bin/env python3
"""Market Lens V4.30.7.3 — official BOK policy-setting calendar collector.
--check-live is read-only; --apply atomically writes data/bok_calendar.json.
Official scheduled dates are not actual decisions; failures preserve the previous file.
"""
from __future__ import annotations
import argparse
import calendar
from datetime import date, datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
import html
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import tempfile
import re
import subprocess
from urllib.parse import parse_qs, urljoin, urlparse
from xml.etree import ElementTree as ET

BASE = 'https://www.bok.or.kr'
CALENDAR = BASE + '/eng/main/contents.do?menuNo=400020'
FEEDS = { 'E0000634':'400069', 'E0000627':'400022' }
RSS = [BASE + f'/eng/bbs/{board}/news.rss?menuNo={menu}' for board,menu in FEEDS.items()]
KST = timezone(timedelta(hours=9))
TITLE = re.compile(r"Monetary\s+Policy\s+Board[’']s\s+policy[\s\-–]+setting\s+meeting\s+dates\s+for\s+(20\d{2})",re.I)
MONTHS = {n.lower():i for i,n in enumerate(calendar.month_name) if i}
ABBR = {n.lower():i for i,n in enumerate(calendar.month_abbr) if i}
WEEK = {n.lower():i for i,n in enumerate(calendar.day_name)}
WEEK.update({n.lower():i for i,n in enumerate(calendar.day_abbr)})
MONTH_RX = '|'.join(MONTHS)
ABBR_RX = '|'.join(ABBR)
WEEK_RX = '|'.join(WEEK)

def normal(s):
    return ' '.join(html.unescape(s or '').replace('\u00a0',' ').split())

def official(url):
    p=urlparse(url)
    if p.scheme!='https' or p.netloc!='www.bok.or.kr' or p.fragment or p.params:
        raise ValueError('Nonofficial BOK URL')
    return p

def release_url(raw):
    p=official(raw); q=parse_qs(p.query)
    m=re.fullmatch(r'/eng/bbs/(E0000634|E0000627)/view\.do',p.path)
    if not m or q.get('menuNo')!=[FEEDS[m[1]]] or len(q.get('nttId',[]))!=1 or not re.fullmatch(r'\d{4,15}',q['nttId'][0]):
        raise ValueError('Unexpected BOK schedule release URL')
    return BASE+p.path+'?nttId='+q['nttId'][0]+'&menuNo='+FEEDS[m[1]]

def pdf_url(raw):
    p=official(raw)
    if p.query or not re.fullmatch(r'/fileSrc/eng/[A-Za-z0-9_-]+/\d+/[A-Za-z0-9_-]+\.pdf',p.path,re.I):
        raise ValueError('Unexpected official BOK PDF path')
    return raw

def transport_url(url, original):
    # CDN is allowed only for the exact PDF originally linked by the BOK article.
    # It is not allowed for RSS, HTML, arbitrary paths, or initial user URLs.
    p=urlparse(url)
    if p.netloc=='file-cdn.bok.or.kr':
        origin=urlparse(pdf_url(original))
        if (p.scheme!='https' or p.fragment or p.params or
                p.path!=origin.path[len('/fileSrc'):]):
            raise ValueError('Unexpected BOK CDN PDF redirect')
        return p
    return official(url)

def safe_url(url):
    p=urlparse(url)
    if p.netloc=='file-cdn.bok.or.kr':
        return p.scheme+'://'+p.netloc+p.path  # never log signed query parameters
    return url

def get(url):
    # Initial requests must be to the main BOK host. Validate every redirect.
    official(url)
    original=url
    seen=set()
    marker=b'\n__ML_BOK_HTTP__\n'
    for hop in range(4):
        transport_url(url,original)
        shown=safe_url(url)
        if url in seen: raise RuntimeError('BOK redirect loop: '+shown)
        seen.add(url)
        p=subprocess.run(['curl','-q','-sS','--proto','=https','--compressed','--connect-timeout','10','--max-time','35','--max-filesize','5000000','-A','Mozilla/5.0','--write-out','\n__ML_BOK_HTTP__\n%{http_code}\n%{redirect_url}',url],capture_output=True,timeout=40)
        if p.returncode or marker not in p.stdout:
            raise RuntimeError(f'Official BOK source unavailable: {shown} (curl={p.returncode})')
        body, meta=p.stdout.rsplit(marker,1)
        code, _, redirect=meta.decode('utf-8','replace').partition('\n')
        print(f'BOK HTTP {code}: {len(body)} bytes; {shown}')
        if code in ('301','302','303','307','308') and redirect:
            target=urljoin(url,redirect.strip())
            transport_url(target,original)
            print('BOK validated redirect:',safe_url(target))
            url=target
            continue
        if code!='200' or not 100<len(body)<=5_000_000:
            raise RuntimeError(f'Official BOK source unavailable: {shown} (HTTP={code}; bytes={len(body)})')
        return body
    raise RuntimeError('Too many BOK redirects')

class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__(convert_charrefs=True); self.parts=[]; self.links=[]; self.a=None; self.skip=0
        self.feed(raw.decode('utf-8-sig'))
    def handle_starttag(self,t,attrs):
        if t in ('script','style','noscript'): self.skip+=1
        if t in ('h1','h2','h3','h4','p','td','th','tr','li','div','br'): self.parts.append(' ')
        if t=='a': self.a=[dict(attrs).get('href',''),[]]
    def handle_endtag(self,t):
        if t in ('script','style','noscript') and self.skip: self.skip-=1
        if t in ('h1','h2','h3','h4','p','td','th','tr','li','div'): self.parts.append(' ')
        if t=='a' and self.a is not None:
            self.links.append((self.a[0],normal(''.join(self.a[1])))); self.a=None
    def handle_data(self,s):
        if not self.skip:
            self.parts.append(s)
            if self.a is not None: self.a[1].append(s)
    @property
    def text(self): return normal(''.join(self.parts))

def verify_dates(year, rows):
    days=[]
    for month,day,weekday in rows:
        m=MONTHS.get(month.lower()) or ABBR[month.lower()]
        d=date(year,m,int(day))
        if d.weekday()!=WEEK[weekday.lower()]: raise ValueError(f'Weekday mismatch: {d} {weekday}')
        days.append(d.isoformat())
    if len(days)!=8 or len({d[:7] for d in days})!=8 or days!=sorted(days):
        raise ValueError(f'Unexpected BOK calendar structure: year={year}, rows={days}; manual review required')
    return days

def parse_pdf_text(text,year):
    text=normal(text)
    title=TITLE.search(text)
    if not title or int(title[1])!=year: raise ValueError('PDF title/year mismatch')
    # Exact published English format: January Thursday 14, etc.
    rows=[(m[1],m[3],m[2]) for m in re.finditer(r'\b('+MONTH_RX+r')\s+('+WEEK_RX+r')\s+(\d{1,2})\b',text[title.end():],re.I)]
    return verify_dates(year,rows)

def parse_table(text,year):
    m=re.search(r"Schedule of the MPB.s policy-setting meetings",text,re.I)
    if not m: raise ValueError('BOK official policy-setting calendar heading missing')
    section=text[m.end():]
    m=re.search(r'\b'+str(year)+r'\b(.*?)(?=\b20\d{2}\b|$)',section,re.S)
    if not m: return None
    rows=[(x[1],x[2],x[3]) for x in re.finditer(r'\b('+ABBR_RX+r')\.?\s*(\d{1,2})\s*\(('+WEEK_RX+r')\)',m[1],re.I)]
    return verify_dates(year,rows)

def find_releases(raw, years, today):
    items=ET.fromstring(raw).findall('.//item')
    if not items: raise ValueError('Empty or invalid BOK RSS')
    out=[]
    for item in items:
        t=normal(item.findtext('title')); match=TITLE.fullmatch(t)
        if not match or int(match[1]) not in years: continue
        u=release_url(normal(item.findtext('link')))
        stamp=parsedate_to_datetime(item.findtext('pubDate') or '')
        if stamp.tzinfo is None: raise ValueError('RSS publication timezone missing')
        published=stamp.astimezone(KST).date()
        if published>today: raise ValueError('Future publication date')
        out.append({'year':int(match[1]),'title':t,'release_url':u,'published_on':published.isoformat()})
    return out

def latest_release(candidates,year):
    found=[x for x in candidates if x['year']==year]
    if not found: return None
    recent=max(x['published_on'] for x in found)
    matches={x['release_url']:x for x in found if x['published_on']==recent}
    if len(matches)!=1: raise ValueError(f'Ambiguous same-day BOK calendar release for {year}')
    return next(iter(matches.values()))

def find_pdf(raw,year):
    urls=set()
    for href,label in Page(raw).links:
        if not label.lower().endswith('.pdf'): continue
        match=TITLE.fullmatch(label[:-4].strip())
        if match and int(match[1])==year:
            urls.add(pdf_url(urljoin(BASE,href)))
    if len(urls)!=1: raise ValueError(f'Expected one matching official calendar PDF, found {len(urls)}')
    return next(iter(urls))

def iso_day(value):
    if not isinstance(value,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value):
        raise ValueError('Invalid BOK calendar date')
    return date.fromisoformat(value)


def next_date(records, today):
    future=[(d,r['release_url']) for r in records for d in r['dates'] if d>=today.isoformat()]
    return min(future) if future else (None,None)


def validate_saved(data, today):
    # Standard-library-only schema/consistency validation; not source authentication.
    if not isinstance(data,dict) or type(data.get('schema_version')) is not int or data['schema_version']!=1 or data.get('series')!='BOK_CALENDAR' or data.get('country')!='KR':
        raise ValueError('Invalid BOK calendar identity')
    checked=iso_day(data.get('checked_on'))
    if checked>today: raise ValueError('Future BOK calendar check date')
    records=data.get('calendars')
    if not isinstance(records,list) or not records: raise ValueError('Missing BOK annual calendars')
    years=[]
    for r in records:
        if not isinstance(r,dict): raise ValueError('Invalid BOK calendar record')
        y=r.get('year'); days=r.get('dates')
        if type(y) is not int or not 2000<=y<=checked.year+1: raise ValueError('Invalid BOK calendar year')
        if not isinstance(days,list) or len(days)!=8: raise ValueError('Expected eight regular policy-setting dates')
        ds=[iso_day(d) for d in days]
        if any(d.year!=y or d.weekday()>=5 for d in ds) or days!=sorted(set(days)) or len({d.month for d in ds})!=8:
            raise ValueError('Invalid BOK annual calendar dates/order')
        if r.get('source')=='official HTML policy-setting schedule':
            if r.get('release_url')!=CALENDAR: raise ValueError('Invalid BOK HTML calendar URL')
        elif r.get('source')=='official annual release PDF':
            match=TITLE.fullmatch(normal(r.get('title')))
            if not match or int(match[1])!=y: raise ValueError('Invalid annual release title')
            if release_url(r.get('release_url',''))!=r['release_url']: raise ValueError('Invalid annual release URL')
            pdf_url(r.get('pdf_url',''))
            published=iso_day(r.get('published_on'))
            if published>checked or published.year not in (y-1,y): raise ValueError('Invalid annual publication date')
        else: raise ValueError('Unknown BOK calendar source')
        years.append(y)
    if years!=sorted(set(years)) or checked.year not in years: raise ValueError('Duplicate, unordered or missing current-year schedule')
    if (data.get('next_scheduled_decision_date'),data.get('next_schedule_url'))!=next_date(records,checked):
        raise ValueError('BOK next date does not match verified dates at check time')
    if not isinstance(data.get('source_warnings'),list) or not all(isinstance(x,str) for x in data['source_warnings']):
        raise ValueError('Invalid calendar warning metadata')
    return data


def collect(today,fetch=get,stored=None):
    years=(today.year,today.year+1); found=[]; errors=[]; feed_ok=0
    old={r['year']:r for r in validate_saved(stored,today)['calendars']} if stored is not None else {}
    for url in RSS:
        try:
            result=find_releases(fetch(url),years,today); found+=result; feed_ok+=1
            print('RSS OK:',url,'matching releases:',len(result))
        except Exception as e:
            errors.append(str(e)); print('RSS WARNING:',e)
    # Both feeds are checked, so a partial outage cannot claim a full refresh.
    if feed_ok!=len(RSS): raise RuntimeError('Incomplete official BOK RSS verification; preserving previous calendar')
    table=Page(fetch(CALENDAR)).text; print('Official HTML calendar OK')
    if not re.search(r"Schedule of the MPB.s policy-setting meetings",table,re.I):
        raise ValueError('BOK calendar heading missing')
    records={y:r for y,r in old.items() if y<today.year}
    for year in years:
        tab=parse_table(table,year)
        previous=old.get(year)
        if tab is not None and all(d<today.isoformat() for d in tab):
            note=f'{year}: all eight scheduled meetings have passed; using verified official HTML; archived PDF not fetched'
            errors.append(note); print('ARCHIVE NOTE:',note)
            if previous and previous['dates']!=tab:
                raise ValueError(f'Previously verified calendar and elapsed HTML differ for {year}; review required')
            records[year]=previous or {'year':year,'source':'official HTML policy-setting schedule','release_url':CALENDAR,'dates':tab}
            continue
        candidate=latest_release(found,year)
        # RSS windows are finite; re-fetch the official previously verified release.
        if previous and previous['source']=='official annual release PDF':
            saved={k:previous[k] for k in ('year','title','release_url','published_on')}
            if candidate and candidate['published_on']==saved['published_on'] and candidate['release_url']!=saved['release_url']:
                raise ValueError('Conflicting same-day official BOK calendar releases')
            if not candidate or candidate['published_on']<saved['published_on']:
                candidate=saved
                print('Rechecking previously verified official release:',year,candidate['release_url'])
        if candidate:
            from pypdf import PdfReader
            pdf=find_pdf(fetch(candidate['release_url']),year)
            raw=fetch(pdf)
            if not raw.startswith(b'%PDF-'): raise ValueError('Official PDF signature missing')
            reader=PdfReader(io.BytesIO(raw))
            if not 1<=len(reader.pages)<=4: raise ValueError('Unexpected calendar PDF page count')
            days=parse_pdf_text('\n'.join(p.extract_text() or '' for p in reader.pages),year)
            if tab is not None and days!=tab: raise ValueError(f'Official calendar and PDF disagree for {year}; review required')
            records[year]={**candidate,'pdf_url':pdf,'dates':days,'source':'official annual release PDF'}
            print('Verified PDF:',year,len(days),'dates; published',candidate['published_on'])
        elif tab is not None:
            records[year]={'year':year,'source':'official HTML policy-setting schedule','release_url':CALENDAR,'dates':tab}
            print('Verified HTML:',year,len(tab),'dates')
        elif previous:
            raise RuntimeError(f'Previously verified schedule for {year} cannot be rechecked; retaining file')
        elif year==today.year:
            raise RuntimeError('Current-year official schedule unavailable; retaining file')
        else:
            note=f'{year}: no verified schedule found in current sources (not proof of nonpublication)'
            errors.append(note); print(note)
    ordered=[records[y] for y in sorted(records)]
    next_day,next_url=next_date(ordered,today)
    if not next_day: print('No upcoming verified meeting date; do not invent a schedule')
    return validate_saved({'schema_version':1,'series':'BOK_CALENDAR','country':'KR','checked_on':today.isoformat(),'calendars':ordered,'next_scheduled_decision_date':next_day,'next_schedule_url':next_url,'source_warnings':errors},today)


def load_saved(path,today):
    if not path.exists(): return None
    return validate_saved(json.loads(path.read_text(encoding='utf-8')),today)


def atomic_save(path,result,today):
    validate_saved(result,today)
    content=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    if path.exists() and path.read_bytes()==content:
        print('Unchanged verified calendar:',path); return
    fd,tmp=tempfile.mkstemp(prefix='.bok_calendar-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(content)
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    print('Saved verified BOK calendar:',path)


def selftest():
    # Text below is the observed extraction supplied by user, not fabricated production data.
    observed='''PRESS RELEASE FOR IMMEDIATE RELEASE October 29, 2026
Monetary Policy Board’s policy-setting meeting dates for 2027
Month Meeting January Thursday 14 February Thursday 25 April Friday 9 May Thursday 27
Month Meeting July Thursday 15 August Thursday 26 October Friday 15 November Thursday 25'''
    expected=['2027-01-14','2027-02-25','2027-04-09','2027-05-27','2027-07-15','2027-08-26','2027-10-15','2027-11-25']
    assert parse_pdf_text(observed,2027)==expected
    table='Schedule of the MPB’s policy-setting meetings 2026 Jan. Feb. Apr. May. Jan.15 (Thu) Feb.26 (Thu) Apr.10 (Fri) May.28 (Thu) Jul. Aug. Oct. Nov. Jul.16 (Thu) Aug.27 (Thu) Oct.22 (Thu) Nov.26 (Thu) 2025 Jan.16 (Thu)'
    assert parse_table(table,2026)==['2026-01-15','2026-02-26','2026-04-10','2026-05-28','2026-07-16','2026-08-27','2026-10-22','2026-11-26']
    assert parse_table(table,2027) is None
    rss=b'''<rss><channel><item><title>Monetary Policy Board&amp;#39;s policy-setting meeting dates for 2027</title><link>https://www.bok.or.kr/eng/bbs/E0000634/view.do?nttId=11066076&amp;menuNo=400069</link><pubDate>Thu, 29 Oct 2026 12:00:00 +0900</pubDate></item><item><title>Statistics Release Schedule for 2027</title></item></channel></rss>'''
    matches=find_releases(rss,(2026,2027),date(2026,12,11)); assert len(matches)==1 and latest_release(matches,2027)['year']==2027
    assert latest_release(matches,2026) is None
    attachment=b'''<a href="/fileSrc/eng/62fdd6164da24b79b80ac0579a767f4a/2/4940ab9c94de45a8948fe38c67923ae9.pdf">Monetary Policy Board&#39;s policy-setting meeting dates for 2027.pdf</a>'''
    assert find_pdf(attachment,2027).endswith('4940ab9c94de45a8948fe38c67923ae9.pdf')
    for bad in (observed.replace('Thursday 14','Friday 14'),observed.replace('November Thursday 25',''),observed.replace('for 2027','for 2028')):
        try: parse_pdf_text(bad,2027)
        except ValueError: pass
        else: raise AssertionError('Invalid PDF accepted')
    try: release_url('https://example.org/eng/bbs/E0000634/view.do?nttId=11066076&menuNo=400069')
    except ValueError: pass
    else: raise AssertionError('Nonofficial URL accepted')
    # Exercise actual collection control flow with mocked transport and PDF reader.
    from unittest.mock import patch
    from types import SimpleNamespace
    rss26=rss.replace(b'2027',b'2026').replace(b'11066076',b'10094301').replace(b'29 Oct 2026',b'30 Oct 2025')
    release26=latest_release(find_releases(rss26,(2026,2027),date(2026,12,11)),2026)['release_url']
    release27=matches[0]['release_url']
    attachment26=attachment.replace(b'2027',b'2026').replace(b'4940ab9c94de45a8948fe38c67923ae9',b'archive')
    pdf26=find_pdf(attachment26,2026); pdf27=find_pdf(attachment,2027)
    responses={RSS[0]:rss,RSS[1]:rss26,CALENDAR:table.encode(),release26:attachment26,release27:attachment,pdf27:b'%PDF-test'}
    calls=[]
    def fake_fetch(url):
        calls.append(url)
        if url==pdf26: raise RuntimeError('simulated archived PDF unavailable')
        return responses[url]
    with patch('pypdf.PdfReader',return_value=SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda:observed)])):
        result=collect(date(2026,12,11),fetch=fake_fetch)
        assert result['next_scheduled_decision_date']=='2027-01-14'
        assert len(result['calendars'])==2 and result['source_warnings']
        assert result['calendars'][0]['source']=='official HTML policy-setting schedule'
        assert release26 not in calls and pdf26 not in calls
        assert release27 in calls and pdf27 in calls
        # RSS publication falls out of the 100-item window: re-access the saved official URL.
        empty_feed=b'<rss><channel><item><title>Unrelated release</title></item></channel></rss>'
        def window_passed(url):
            if url in RSS: return empty_feed
            return fake_fetch(url)
        calls.clear()
        again=collect(date(2026,12,12),fetch=window_passed,stored=result)
        assert again['calendars']==result['calendars'] and pdf27 in calls
        # New calendar year: previous year's record is preserved, not overwritten or dropped.
        rollover=collect(date(2027,1,1),fetch=window_passed,stored=result)
        assert rollover['calendars']==result['calendars'] and rollover['next_scheduled_decision_date']=='2027-01-14'
        # Missing future schedule is explicit, not fabricated.
        only_current=collect(date(2026,12,11),fetch=window_passed)
        assert only_current['next_scheduled_decision_date'] is None
        # Failure never commits a partial refresh.
        def missing_feed(url):
            if url==RSS[0]: raise RuntimeError('simulated outage')
            return fake_fetch(url)
        try: collect(date(2026,12,12),fetch=missing_feed,stored=result)
        except RuntimeError: pass
        else: raise AssertionError('Partial RSS outage accepted')
        from copy import deepcopy
        for mutate in (lambda x:x.update(series='wrong'),lambda x:x.update(next_scheduled_decision_date='2027-01-15'),lambda x:x['calendars'][1]['dates'].__setitem__(0,'2027-01-16'),lambda x:x['calendars'][1].update(pdf_url='https://example.org/x.pdf')):
            bad=deepcopy(result);mutate(bad)
            try: validate_saved(bad,date(2026,12,11))
            except ValueError: pass
            else: raise AssertionError('Invalid saved calendar accepted')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bok_calendar.json'
            atomic_save(path,result,date(2026,12,11)); before=path.read_bytes()
            assert load_saved(path,date(2026,12,11))==result
            bad=deepcopy(result);bad['next_scheduled_decision_date']='2027-01-15'
            try: atomic_save(path,bad,date(2026,12,11))
            except ValueError: pass
            else: raise AssertionError('Invalid calendar saved')
            assert path.read_bytes()==before
        print('PASS: RSS expiry, year rollover, missing next schedule, partial outage, saved schema and atomic preservation')
        def fail_future(url):
            if url==pdf27: raise RuntimeError('simulated upcoming PDF unavailable')
            return fake_fetch(url)
        for day,fn in ((date(2026,12,11),fail_future),(date(2026,11,1),fake_fetch)):
            # In November a remaining 2026 date makes archive fallback ineligible.
            try: collect(day,fetch=fn)
            except RuntimeError: pass
            else: raise AssertionError('Unavailable required schedule accepted')
        def blocked_future(url):
            if url==pdf27: raise ValueError('Nonofficial BOK URL')
            return fake_fetch(url)
        try: collect(date(2026,12,11),fetch=blocked_future)
        except ValueError: pass
        else: raise AssertionError('Blocked upcoming redirect was ignored')
    def response(code,body=b'',redirect=''):
        return SimpleNamespace(returncode=0,stdout=body+b'\n__ML_BOK_HTTP__\n'+code.encode()+b'\n'+redirect.encode(),stderr=b'')
    with patch('subprocess.run',side_effect=[response('302',redirect=pdf27),response('200',b'%PDF-'+b'x'*200)]) as transport:
        assert get(pdf26).startswith(b'%PDF-') and transport.call_count==2
    with patch('subprocess.run',return_value=response('302',redirect='https://example.org/file.pdf')) as transport:
        try: get(pdf26)
        except ValueError: assert transport.call_count==1
        else: raise AssertionError('Cross-host redirect accepted')
    with patch('subprocess.run',return_value=response('200',b'')):
        try: get(pdf26)
        except RuntimeError: pass
        else: raise AssertionError('Empty response accepted')
    # Observed CDN hostname/path from the user's live redirect diagnostic.
    # Query values here are artificial fixtures, never real signed URLs.
    cdn='https://file-cdn.bok.or.kr'+urlparse(pdf27).path[len('/fileSrc'):]+'?signature=TEST_ONLY'
    import contextlib
    logs=io.StringIO()
    with contextlib.redirect_stdout(logs), patch('subprocess.run',side_effect=[response('302',redirect=cdn),response('200',b'%PDF-'+b'x'*200)]) as transport:
        assert get(pdf27).startswith(b'%PDF-') and transport.call_count==2
        assert transport.call_args_list[1][0][0][-1]==cdn
    assert 'TEST_ONLY' not in logs.getvalue()
    for initial,target in (
        (pdf27,cdn.replace('https:','http:')),
        (pdf27,cdn.replace('file-cdn.bok.or.kr','file-cdn.bok.or.kr.example.org')),
        (pdf27,cdn.replace('file-cdn.bok.or.kr','file-cdn.bok.or.kr@evil.example')),
        (pdf27,cdn.replace('file-cdn.bok.or.kr','file-cdn.bok.or.kr:444')),
        (pdf27,cdn.replace('4940ab9c94de45a8948fe38c67923ae9','wrong')),
        (RSS[0],cdn), (CALENDAR,cdn), (release27,cdn),
        (pdf27,cdn+'#fragment'),
    ):
        with patch('subprocess.run',return_value=response('302',redirect=target)) as transport:
            try: get(initial)
            except ValueError: assert transport.call_count==1
            else: raise AssertionError('Invalid CDN redirect accepted')
    with patch('subprocess.run') as transport:
        try: get(cdn)
        except ValueError: assert transport.call_count==0
        else: raise AssertionError('Direct CDN start accepted')
    with patch('subprocess.run',side_effect=[response('302',redirect=cdn),response('302',redirect='https://example.org/file.pdf')]) as transport:
        try: get(pdf27)
        except ValueError: assert transport.call_count==2
        else: raise AssertionError('Foreign CDN onward redirect accepted')
    print('PASS: exact official CDN PDF redirect; signed query redacted; nine invalid CDN cases and direct/onward redirect rejected')
    print('PASS: elapsed archive skipped, required PDF failure, upcoming blocked redirect, same-host redirect, foreign redirect rejection, empty response rejection')
    print('PASS: observed text/date fixtures, RSS discovery, attachment identity and rejection tests; no file written')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); mode=p.add_mutually_exclusive_group(required=True)
    for name in ('check-live','apply','self-test'): mode.add_argument('--'+name,action='store_true')
    args=p.parse_args()
    if args.self_test: selftest()
    else:
        today=datetime.now(KST).date()
        path=Path(__file__).resolve().parent/'data/bok_calendar.json'
        saved=load_saved(path,today)
        result=collect(today,stored=saved)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if args.apply: atomic_save(path,result,today)
        else: print('PASS: read-only official BOK calendar collection; no file written')
