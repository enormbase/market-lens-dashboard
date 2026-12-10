#!/usr/bin/env python3
"""Market Lens V4.30.6: PBOC quarterly report and committee communication metadata.
--check-live: read-only official collection; --apply: atomic JSON update.
No rates, votes, forecasts, or generated summaries are collected. PDF href is
verified as an official article attachment, not downloaded or interpreted.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

BASE = 'https://www.pbc.gov.cn/zhengcehuobisi/125207/'
REPORT_INDEX = BASE + '125227/125957/index.html'
MEETING_INDEX = BASE + '3870933/3870936/index.html'
OUT = Path('data/pboc_documents.json')
QUARTERS = '一二三四'
REPORT_RE = re.compile(r'(20\d{2})年第([一二三四])季度中国货币政策执行报告')
MEETING_RE = re.compile(r'中国人民银行货币政策委员会召开(20\d{2})年第([一二三四])季度例会')
DATE_RE = re.compile(r'(20\d{2})\s*[-./年]\s*(\d{1,2})\s*[-./月]\s*(\d{1,2})日?')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def today_cn():
    return dt.datetime.now(ZoneInfo('Asia/Shanghai')).date()


def compact(s):
    return re.sub(r'\s+', '', s or '')


def official(url):
    u = urlsplit(url)
    return (u.scheme == 'https' and u.netloc == 'www.pbc.gov.cn' and not u.query
            and not u.fragment and not re.search(r'[\\\s\x00-\x1f]', url)
            and not any(x in ('.', '..') for x in u.path.split('/')))


def day(m):
    return dt.date(*(int(v) for v in m.groups())).isoformat()


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []
        self.hidden = 0
        self.anchor = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        if tag == 'a' and not self.hidden:
            self.anchor = (dict(attrs).get('href', ''), len(self.parts))

    def handle_data(self, text):
        if not self.hidden and text.strip():
            self.parts.append(text.strip())

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        if tag == 'a' and self.anchor is not None:
            href, start = self.anchor
            self.links.append((compact(''.join(self.parts[start:])), href, len(self.parts)))
            self.anchor = None

    @property
    def body(self):
        return ' '.join(self.parts)


def fetch(url):
    require(official(url), 'untrusted source: ' + url)
    p = subprocess.run(['curl', '-fLsS', '--compressed', '--retry', '2', '--retry-delay', '1',
                        '--connect-timeout', '10', '--max-time', '35', '--proto', '=https',
                        '--proto-redir', '=https', '-A', 'Mozilla/5.0',
                        '-w', '\n__ML_URL__%{url_effective}', url], capture_output=True, timeout=125)
    require(p.returncode == 0, f'PBOC HTTP failure {url}: {p.stderr.decode(errors="replace")[:180]}')
    raw, sep, final = p.stdout.rpartition(b'\n__ML_URL__')
    require(sep and official(final.decode('ascii')) and len(raw) > 500, 'invalid official HTTP response')
    for enc in ('utf-8-sig', 'gb18030'):
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        if '中国人民银行' in text or '货币政策' in text:
            return Page(text)
    raise ValueError('official Chinese HTML not recognized: ' + url)


def period_key(row):
    return row['year'] * 4 + row['quarter'] - 1


def listing(page, index, pattern, now):
    found = {}
    prefix = index.rsplit('/', 1)[0] + '/'
    for title, href, end in page.links:
        m = pattern.fullmatch(title)
        if not m or int(m[1]) < now.year - 1:
            continue  # Older archive URL formats are irrelevant to the latest four quarters.
        link = urljoin(index, href)
        require(official(link) and link.startswith(prefix) and link.endswith('/index.html') and link != index,
                'unexpected article URL: ' + link)
        # Official listing prints publication date immediately after the anchor.
        tail = ' '.join(page.parts[end:end+5])
        dm = DATE_RE.match(tail.lstrip())
        require(dm is not None, 'listing publication date missing: ' + title)
        published = day(dm)
        require(published <= now.isoformat(), 'future publication date: ' + published)
        row = dict(year=int(m[1]), quarter=QUARTERS.index(m[2])+1, title_zh=title,
                   publication_date=published, article_url=link)
        key = period_key(row)
        require(key not in found or found[key] == row, 'conflicting duplicate quarter: ' + title)
        found[key] = row
    keys = sorted(found, reverse=True)
    require(len(keys) >= 4 and keys[:4] == list(range(keys[0], keys[0]-4, -1)),
            'incomplete latest four-quarter listing')
    rows = [found[k] for k in keys]
    require(all(a['publication_date'] >= b['publication_date'] for a,b in zip(rows, rows[1:])),
            'quarter order/publication dates conflict')
    # A stale mirror or truncated listing must not silently look current.
    require((now-dt.date.fromisoformat(rows[0]['publication_date'])).days <= 180,
            'latest publication older than 180 days; investigate source')
    return rows


def quarter_bounds(row):
    y,q = row['year'],row['quarter']
    start = dt.date(y, q*3-2, 1)
    next_start = dt.date(y+1,1,1) if q==4 else dt.date(y,q*3+1,1)
    return start, next_start-dt.timedelta(days=1)


def article(row, page, kind):
    body = page.body
    text = compact(body)
    require(row['title_zh'] in text, 'article title differs from listing')
    # Use explicit publication timestamp; URL digits may be migration timestamps.
    pub = re.search(r'文章来源\s*[:：][^\d]{0,120}'+DATE_RE.pattern+r'\s+\d{1,2}:\d{2}', body)
    if not pub:
        # Whitespace between date and time is optional in HTML text nodes.
        pub = re.search(r'文章来源[:：][^\d]{0,120}(20\d{2})-(\d{1,2})-(\d{1,2})\d{1,2}:\d{2}', text)
    require(pub is not None and day(pub) == row['publication_date'], 'article/list publication date mismatch')
    result = dict(row)
    start,end = quarter_bounds(row)
    published = dt.date.fromisoformat(row['publication_date'])
    if kind == 'report':
        require(end <= published <= end+dt.timedelta(days=180), 'report quarter/publication mismatch')
        require('内容摘要' in text, 'report summary heading missing')
        links = {urljoin(row['article_url'], href) for title,href,_ in page.links
                 if title.removesuffix('.pdf').removesuffix('.PDF') == row['title_zh'] and title.lower().endswith('.pdf')}
        require(len(links) == 1, 'unique named report PDF attachment missing')
        link = next(iter(links))
        require(official(link) and urlsplit(link).path.lower().endswith('.pdf'), 'untrusted report PDF URL')
        result['pdf_url'] = link
    else:
        # Meeting date can fall just after its nominal quarter (including January).
        prefix = f'中国人民银行货币政策委员会{row["year"]}年第{QUARTERS[row["quarter"]-1]}季度'
        m = re.search(re.escape(prefix)+r'[（(]总第(\d+)次[）)]例会于(?:(20\d{2})年)?(\d{1,2})月(\d{1,2})日召开', text)
        require(m is not None, 'actual committee meeting date not found in opening sentence')
        candidates = []
        for y in ([int(m[2])] if m[2] else [row['year'],row['year']+1]):
            try: d = dt.date(y,int(m[3]),int(m[4]))
            except ValueError: continue
            if start <= d <= end+dt.timedelta(days=45) and d <= published <= d+dt.timedelta(days=45):
                candidates.append(d)
        require(len(candidates) == 1, 'ambiguous committee meeting date')
        result.update(meeting_date=candidates[0].isoformat(), meeting_number=int(m[1]))
    return result


def collect(now):
    result = dict(schema=1, series='PBOC_DOCUMENTS', country='CN',
                  report_index_url=REPORT_INDEX, meeting_index_url=MEETING_INDEX)
    for kind,index,pattern in [('report',REPORT_INDEX,REPORT_RE),('meeting',MEETING_INDEX,MEETING_RE)]:
        rows = listing(fetch(index), index, pattern, now)
        # Verify newest AND previous detail to catch false sorting/mismatched pages.
        verified = [article(r,fetch(r['article_url']),kind) for r in rows[:2]]
        require(verified[0]['publication_date'] >= verified[1]['publication_date'], 'detail dates out of order')
        if kind == 'meeting':
            require(verified[0]['meeting_number'] > verified[1]['meeting_number'] and
                    verified[0]['meeting_date'] > verified[1]['meeting_date'], 'committee chronology invalid')
        result['latest_'+kind] = verified[0]
        print(f'공식 {kind}: {verified[0]["year"]} Q{verified[0]["quarter"]} / {verified[0]["publication_date"]}',flush=True)
    return result


def protect(old,new):
    require(old.get('schema')==1 and old.get('series')=='PBOC_DOCUMENTS' and old.get('country')=='CN', 'existing JSON identity mismatch')
    for kind in ('report','meeting'):
        a,b = old['latest_'+kind],new['latest_'+kind]
        require(period_key(b)>=period_key(a) and b['publication_date']>=a['publication_date'], 'refusing to replace newer stored '+kind)
        if period_key(a)==period_key(b):
            for k in ('publication_date','meeting_date','meeting_number'):
                require(a.get(k)==b.get(k), 'same-quarter metadata changed; manual review: '+kind+' '+k)


def write_atomic(path, data):
    text = json.dumps(data,ensure_ascii=False,indent=2)+'\n'
    if path.exists() and path.read_text(encoding='utf-8')==text:
        print('변경 없음:',path); return
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,delete=False) as f:
            tmp=Path(f.name); f.write(text)
        tmp.replace(path)
    finally:
        if tmp and tmp.exists(): tmp.unlink()
    print('공식 정책자료 저장:',path)


def self_test():
    now=dt.date(2026,12,11)
    def mk(kind):
        index=REPORT_INDEX if kind=='report' else MEETING_INDEX
        pattern=REPORT_RE if kind=='report' else MEETING_RE
        titles=[]; html=''
        for y,q,d in [(2026,3,'2026-11-11' if kind=='report' else '2026-09-24'),(2026,2,'2026-08-12' if kind=='report' else '2026-07-08'),(2026,1,'2026-05-11' if kind=='report' else '2026-03-31'),(2025,4,'2026-02-10' if kind=='report' else '2025-12-24')]:
            t=f'{y}年第{QUARTERS[q-1]}季度中国货币政策执行报告' if kind=='report' else f'中国人民银行货币政策委员会召开{y}年第{QUARTERS[q-1]}季度例会'
            titles.append(t); html+=f'<li><a href="./{y}{q}/index.html">{t}</a><span>{d}</span></li>'
        return index,pattern,html,titles
    idx,pat,html,t=mk('report'); rows=listing(Page(html),idx,pat,now)
    r=article(rows[0],Page(f'<h2>{t[0]}</h2>文章来源： 2026-11-11 18:00:16 <p>内容摘要</p><a href="a.pdf">{t[0]}.pdf</a>'),'report')
    assert r['pdf_url'].endswith('/a.pdf') and r['publication_date']=='2026-11-11'
    idx,pat,html,t=mk('meeting'); rows=listing(Page(html),idx,pat,now)
    m=article(rows[0],Page(f'<h2>{t[0]}</h2>文章来源： 2026-09-24 17:19:21 中国人民银行货币政策委员会2026年第三季度（总第114次）例会于9月19日召开。'),'meeting')
    assert m['meeting_date']=='2026-09-19' and m['meeting_number']==114
    m2=article(rows[1],Page(f'<h2>{t[1]}</h2>文章来源： 2026-07-08 18:50:49 中国人民银行货币政策委员会2026年第二季度（总第113次）例会于7月4日召开。'),'meeting')
    assert m2['meeting_date']=='2026-07-04'
    for action in [lambda: listing(Page(html.split('</li>')[0]),idx,pat,now),lambda: article(rows[0],Page(f'{t[0]} 文章来源：2026-09-25 17:19:21'),'meeting'),lambda: protect(dict(schema=1,series='PBOC_DOCUMENTS',country='CN',latest_report=r,latest_meeting=m),dict(latest_report=r,latest_meeting=m2))]:
        try: action()
        except ValueError: pass
        else: raise AssertionError('expected rejection')
    assert not official('https://www.pbc.gov.cn.evil.example/a.pdf')
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)/'docs.json'; write_atomic(p,r); write_atomic(p,r); assert json.loads(p.read_text())==r
    print('PASS: fixture tests (quarter/date/PDF/meeting/rollback/atomic write)')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--check-live',action='store_true');g.add_argument('--apply',action='store_true');g.add_argument('--self-test',action='store_true')
    a=p.parse_args()
    if a.self_test: self_test();return
    result=collect(today_cn())
    if OUT.exists(): protect(json.loads(OUT.read_text(encoding='utf-8')),result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if a.apply: write_atomic(OUT,result)
    else: print('PASS: official source check; no project file written.')

if __name__=='__main__':
    try: main()
    except Exception as e:
        print('FAIL: PBOC policy document check; previous JSON retained:',e,file=sys.stderr)
        sys.exit(1)
