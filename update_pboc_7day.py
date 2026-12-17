#!/usr/bin/env python3
"""V4.31: verify frozen historical 7-day observations; incrementally check official new notices. No rate stitching after reform. Python 3.9+ and curl."""
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ROOT = 'https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/'


def norm(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s))


def ident(s):
    m = re.search(r'公开市场业务交易公告\[?(20\d{2})\]?第(\d+)号', norm(s))
    return (int(m[1]), int(m[2])) if m else None


def trusted(url):
    p = urlsplit(url)
    return (p.scheme == 'https' and p.netloc == 'www.pbc.gov.cn' and not p.query and not p.fragment
            and url.startswith(ROOT) and bool(re.fullmatch(r'(?:index\.html|17081-\d+\.html|\d+/index\.html)',url[len(ROOT):])))


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.parts=[]; self.hidden=0; self.links=[]; self.anchor=None
        self.tables=[]; self.stack=[]
        self.feed(html); self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style'): self.hidden+=1
        if self.hidden: return
        if tag=='a': self.anchor=[dict(attrs).get('href',''),[]]
        if tag=='table': self.stack.append({'start':len(self.parts),'rows':[], 'row':None, 'cell':None})
        if self.stack:
            t=self.stack[-1]
            if tag=='tr': t['row']=[]; t['cell']=None
            if tag in ('td','th') and t['row'] is not None: t['cell']=[]

    def handle_data(self, s):
        if self.hidden: return
        self.parts.append(s)
        if self.anchor is not None: self.anchor[1].append(s)
        if self.stack and self.stack[-1]['cell'] is not None: self.stack[-1]['cell'].append(s)

    def handle_endtag(self, tag):
        if tag in ('script','style'): self.hidden=max(0,self.hidden-1); return
        if self.hidden: return
        if tag=='a' and self.anchor is not None:
            self.links.append((''.join(self.anchor[1]), self.anchor[0])); self.anchor=None
        if not self.stack: return
        t=self.stack[-1]
        if tag in ('td','th') and t['cell'] is not None:
            t['row'].append(norm(''.join(t['cell']))); t['cell']=None
        if tag=='tr' and t['row'] is not None:
            t['rows'].append(t['row']); t['row']=None; t['cell']=None
        if tag=='table':
            self.tables.append(t); self.stack.pop()

    @property
    def body(self): return norm(''.join(self.parts))


def decode(raw):
    for enc in ('utf-8','gb18030'):
        try: s=raw.decode(enc)
        except UnicodeDecodeError: continue
        if '公开市场' in s or '中国人民银行' in s: return s
    raise ValueError('Chinese official content not recognized')


def fetch(url):
    if not trusted(url): raise ValueError('untrusted URL '+url)
    for i in range(3):
        p=subprocess.run(['curl','-fsS','--compressed','--connect-timeout','20','--max-time','60','-A','Mozilla/5.0','-w','\n%{http_code}',url],capture_output=True)
        raw,_,status=p.stdout.rpartition(b'\n')
        time.sleep(1.5)
        if p.returncode==0 and status==b'200' and len(raw)>500:
            decode(raw); return raw
        if i<2: time.sleep(10*(i+1))
    raise RuntimeError(f'curl={p.returncode} HTTP={status!r} {p.stderr.decode(errors="replace")[:120]}')


def list_links(doc, url):
    out={}
    for title,href in doc.links:
        key=ident(title)
        if not key: continue
        link=urljoin(url,href)
        if not trusted(link) or not re.fullmatch(r'\d+/index\.html',link[len(ROOT):]):
            raise ValueError('invalid detail URL: '+link)
        if link in out and out[link]!=key: raise ValueError('conflicting link identities')
        out[link]=key
    if not out: raise ValueError('no numbered announcements')
    return list(out.items())


REFORM = dt.date(2026, 11, 2)


def archive_date(url):
    uid=url[len(ROOT):].split('/')[0]
    if len(uid)>=14 and uid.startswith('20'):
        return dt.datetime.strptime(uid[:8], '%Y%m%d').date()
    return None


def signed_date(pub, body):
    # The official signature may use Chinese numerals; independently match
    # the publication date instead of using the URL creation timestamp.
    digits='〇一二三四五六七八九'
    def cn(n):
        return digits[n] if n<10 else ('十' if n<20 else digits[n//10]+'十')+(digits[n%10] if n%10 else '')
    y=''.join(digits[int(c)] for c in str(pub.year))
    sig=y+'年'+cn(pub.month)+'月'+cn(pub.day)+'日'
    return ('中国人民银行公开市场业务操作室'+sig) in body.replace('○','〇').replace('零','〇')


def article(doc, url, expected=None):
    b=doc.body
    # Publication timestamp anchors article content, excluding navigation/footer.
    m=re.search(r'文章来源[:：].{0,100}?(20\d{2}-\d{2}-\d{2})(?:\d{2}:\d{2}:\d{2})?', b)
    if not m: raise ValueError('publication date not recognized')
    pub=dt.date.fromisoformat(m[1]); now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    if pub>now: raise ValueError('future publication')
    keys=set(ident(x) for x in re.findall(r'公开市场业务交易公告\[?20\d{2}\]?第\d+号',b))
    keys.discard(None)
    if len(keys)!=1: raise ValueError('ambiguous announcement identity')
    key=next(iter(keys))
    if key[0]!=pub.year or (expected and tuple(expected)!=key): raise ValueError('identity mismatch')
    body=b[m.end():].split('法律声明',1)[0]
    url_day=archive_date(url)
    if url_day and url_day!=pub:
        # Archived pages can share a later migration date in their URL.
        # Require a matching frozen-list identity AND independent body evidence.
        full=f'{pub.year}年{pub.month}月{pub.day}日'
        if not expected or url_day<pub or not (full in body or signed_date(pub,body)):
            raise ValueError('URL/publication date mismatch without corroboration')
    return pub,key,body


SECTION=re.compile(r'(?:买断式|质押式)?(?:\d+天期?|隔夜期?)?(?:逆回购|正回购)操作情况|央行票据发行情况|中期借贷便利(?:操作情况)?')
RATE_HEADERS={'操作利率','中标利率'}
Q_HEADERS={'中标量','交易量','操作量'}


def parse_detail(doc,url,expected=None):
    pub,key,body=article(doc,url,expected)
    base={'source_url':url,'announcement':f'{key[0]}-{key[1]}','publication_date':pub.isoformat()}
    url_day=archive_date(url)
    if url_day and url_day!=pub: base['url_archive_date']=url_day.isoformat()
    # Determine section per table and per row, not simply from any occurrence of 7天 in the article.
    candidates=[]; zeros=[]; uncertain=[]; non7=False
    for t in doc.tables:
        preceding=norm(''.join(doc.parts[:t['start']]))[-400:]
        sections=list(SECTION.finditer(preceding))
        section=sections[-1].group() if sections else ''
        header=None
        for cells in t['rows']:
            if not cells: continue
            heading=SECTION.search(''.join(cells))
            if heading and len(cells)<=2:
                section=heading.group(); header=None; continue
            if '期限' in cells and (RATE_HEADERS.intersection(cells) or Q_HEADERS.intersection(cells)):
                header=cells; continue
            if header and '逆回购' in section and '买断式' not in section and len(header)==len(cells):
                tenor=cells[header.index('期限')]
                if re.fullmatch(r'(?:隔夜(?:期)?|(?:14|28|63|91)天(?:期)?)',tenor): non7=True
            if not any(re.fullmatch(r'7天(?:期)?',x) for x in cells): continue
            if '逆回购' not in section or '买断式' in section or '隔夜' in section:
                if not section: uncertain.append('7-day row without instrument section')
                continue
            if not header or len(header)!=len(cells) or not re.fullmatch(r'7天(?:期)?',cells[header.index('期限')]):
                uncertain.append('7-day reverse-repo row/header mismatch'); continue
            rh=[i for i,h in enumerate(header) if h in RATE_HEADERS]
            qh=[i for i,h in enumerate(header) if h in Q_HEADERS]
            qty=[]
            for i in qh:
                q=re.fullmatch(r'([\d,]+(?:\.\d+)?)亿元',cells[i]);
                if q: qty.append(float(q[1].replace(',','')))
            if qty and all(q==0 for q in qty):
                if rh and any(re.fullmatch(r'\d+(?:\.\d+)?%',cells[i]) for i in rh):
                    uncertain.append('zero volume but explicit rate; review semantics')
                else: zeros.append(True)
                continue
            if len(rh)!=1 or not qty or len(set(qty))!=1 or qty[0]<=0:
                uncertain.append('unrecognized rate/quantity header or amount'); continue
            rate=re.fullmatch(r'(\d+(?:\.\d+)?)%',cells[rh[0]])
            if not rate or not 0<float(rate[1])<15:
                uncertain.append('invalid rate'); continue
            candidates.append((float(rate[1]),qty[0],header[rh[0]]))
    if uncertain or (candidates and zeros) or len(set(candidates))>1:
        return dict(base,status='review',reason='; '.join(uncertain) or 'conflicting rows')
    if candidates:
        if pub>=REFORM:
            return dict(base,status='review',reason='post-reform 7-day rate; separate semantics required')
        # Require explicit operation-date evidence matching publication date. Older notices use month/day.
        full=f'{pub.year}年{pub.month}月{pub.day}日'
        short=f'{pub.month}月{pub.day}日'
        date_match=re.search(rf'(?:{full}|[（(]{short}[）)])[^。]{{0,130}}?开展[^。]{{0,100}}?逆回购操作',body)
        if not date_match and signed_date(pub,body):
            # Historic notices omit the year or use a same-day reference after
            # a dated opening sentence. Require matching official signature.
            short_match=re.search(rf'(?<![\d年]){short}[^。]{{0,130}}?开展[^。]{{0,100}}?逆回购操作',body)
            opening_same_day=body.startswith('打印本页关闭窗口'+full)
            dated_combined=opening_same_day and bool(re.search(r'人民银行开展[^。]{0,150}逆回购操作|今日开展[^。]{0,100}逆回购操作',body))
            date_match=short_match or dated_combined
        if not date_match:
            return dict(base,status='review',reason='operation date not confirmed')
        value,volume,rate_kind=candidates[0]
        return dict(base,status='observation',date=pub.isoformat(),value=value,volume_100m_cny=volume,rate_kind=rate_kind)
    if zeros or re.search(r'7天期?逆回购操作量为零',body):
        return dict(base,status='no_rate_zero_volume',reason='zero volume; no observed rate')
    # A literal no-reverse-repo statement, not a reference to maturities.
    if not uncertain and re.search(r'无逆回购操作',body) and not re.search(r'(?:开展|进行)[^。]{0,100}逆回购操作',body.replace('无逆回购操作','')):
        return dict(base,status='no_operation',reason='explicit no reverse repo operation')
    if not uncertain and '现券买断交易' in body and '现券买断招标情况' in body and not re.search(r'逆回购操作情况|开展[^。]{0,100}逆回购操作',body):
        return dict(base,status='other_instrument',reason='outright bond purchase; not reverse repo')
    # Explicit non-operation is not a missing observation. Require no positive operation clause.
    neg=r'(?:不开展|未开展|暂停|不进行|未进行)[^。]{0,35}(?:公开市场|逆回购)操作|(?:公开市场|逆回购)操作(?:量)?为零'
    if re.search(neg,body) and not re.search(r'(?:开展|进行)[^。]{0,100}逆回购操作',re.sub(neg,'',body)):
        return dict(base,status='no_operation',reason='explicit no-operation notice')
    # Post-reform multi-price operations: published amount is not a rate.
    if pub>=REFORM and not uncertain and not candidates:
        multi=re.search(r'固定数量、利率招标、多重价位中标方式开展了([\d,]+(?:\.\d+)?)亿元7天期?逆回购操作',body)
        if multi and non7 and float(multi[1].replace(',',''))>0 and not re.search(r'7天期?逆回购操作情况|(?:7天期?逆回购[^。]{0,60}(?:利率|%))',body):
            return dict(base,status='post_reform_volume_only',reason='multi-price operation; no target rate disclosed',volume_100m_cny=float(multi[1].replace(',','')))
    if re.search(r'7天期?逆回购|逆回购操作情况|开展[^。]{0,100}逆回购操作',body):
        # Notices with reverse repo but no confirmed target row require review, except
        # a verified table of clearly non-7-day tenors with no target mention.
        if non7 and not re.search(r'(?<!\d)7天(?:期)?|七天|(?<!\d)7日期|七日期',body):
            return dict(base,status='other_tenor',reason='only non-target tenor recognized')
        return dict(base,status='review',reason='reverse-repo wording without confirmed 7-day row')
    if re.search(r'(?:不开展|未开展|暂停|不进行|未进行)[^。]{0,35}(?:公开市场|逆回购)操作|(?:公开市场|逆回购)操作(?:量)?为零',body):
        return dict(base,status='no_operation',reason='explicit no-operation notice')
    if re.search(r'正回购操作情况|央行票据发行情况|发行[^。]{0,100}央行票据|中期借贷便利|买断式逆回购',body):
        return dict(base,status='other_instrument',reason='non-target instrument')
    if '逆回购交易情况' in body:
        for t in doc.tables:
            rows=t['rows']
            if rows and rows[0]==['招标数量','期限品种','中标加权平均利率(%)'] and len(rows)>1 and all(len(r)==3 and re.fullmatch(r'(?:14|28|63|91)天',r[1]) for r in rows[1:]):
                return dict(base,status='other_tenor',reason='legacy table contains only non-target tenors')
    return dict(base,status='review',reason='unrecognized notice; inspect raw HTML')


def self_test():
    def fixture(date, prose, rows, section='逆回购操作情况',year=None):
        y=year or date[:4]
        html=f'<h1>公开市场业务交易公告 [{y}]第1号</h1><div>文章来源： {date} 09:20:30 打印本页</div><p>{prose}</p><p>{section}</p><table>'
        html+=''.join('<tr>'+''.join(f'<td>{c}</td>' for c in r)+'</tr>' for r in rows)+'</table>'
        return Document(html)
    u=ROOT+'1234567/index.html'; old=[['期限','交易量','中标利率'],['7 天','1100 亿元','2.25%'],['28天','2900亿元','2.60%']]
    def check(doc,status,**fields):
        r=parse_detail(doc,u); assert r['status']==status,r
        assert all(r[k]==v for k,v in fields.items()),r
    check(fixture('2016-01-21','人民银行于本周四（1月21日）以利率招标方式开展了逆回购操作。',old),'observation',value=2.25,volume_100m_cny=1100)
    check(fixture('2017-08-30','人民银行于2017年8月30日以利率招标方式开展了1300亿元逆回购操作。',[['期限','交易量','中标利率'],['7天','800亿元','2.45%'],['14天','500亿元','2.60%']]),'observation',value=2.45)
    check(fixture('2026-10-30','2026年10月30日中国人民银行以固定利率、数量招标方式开展了150亿元7天期逆回购操作。',[['期限','操作 利率','投标量','中标量'],['7天','1. 40 %','150亿元','150亿元']], '7天期逆回购操作情况'),'observation',value=1.4)
    check(fixture('2026-10-22','2026年10月22日7天期逆回购操作量为零。',[['期限','投标量','中标量'],['7天','0亿元','0亿元']],'7天期逆回购操作情况'),'no_rate_zero_volume')
    check(fixture('2026-11-02','2026年11月2日中国人民银行开展了5410亿元隔夜期逆回购操作。',[['期限','操作利率','投标量','中标量'],['隔夜','1.25%','5410亿元','5410亿元']],'隔夜逆回购操作情况'),'other_tenor')
    check(fixture('2016-01-21','人民银行于本周四（1月21日）开展了正回购操作。',old,'正回购操作情况'),'other_instrument')
    check(fixture('2016-01-21','人民银行开展了逆回购操作。',old),'review')
    check(fixture('2016-01-21','人民银行未开展公开市场操作。',[],''),'no_operation')
    check(fixture('2016-01-21','人民银行于本周四（1月21日）开展了逆回购操作。',[['期限','交易量','中标利率'],['7天','100亿元','0%']]),'review')
    check(fixture('2016-01-21','人民银行于本周四（1月21日）开展了逆回购操作。',old+[['7天','1100亿元','2.5%']]),'review')
    check(fixture('2016-01-21','人民银行进行了其他业务。',[],''),'review')
    assert not trusted('https://evil.example/'+ROOT); assert not trusted(ROOT+'123/index.html?x=1')
    check(fixture('2019-04-08','2019年4月8日不开展逆回购操作。',[],''),'no_operation')
    check(fixture('2019-03-22','2019年3月22日不开展逆回购操作。',[],''),'no_operation')
    check(fixture('2019-03-11','2019年3月11日不开展逆回购操作。',[],''),'no_operation')
    migrated=ROOT+'2025111413260272089/index.html'
    d=fixture('2025-11-13','2025年11月13日中国人民银行开展了1900亿元7天期逆回购操作。',[['期限','操作利率','中标量'],['7天','1.40%','1900亿元']])
    assert parse_detail(d,migrated,[2025,1])['date']=='2025-11-13'
    for bad in (None,[2025,2]):
        try: parse_detail(d,migrated,bad)
        except ValueError: pass
        else: raise AssertionError('archive date accepted without matching identity')
    d2=fixture('2025-11-13','中国人民银行开展了1900亿元7天期逆回购操作。',[['期限','操作利率','中标量'],['7天','1.40%','1900亿元']])
    try: parse_detail(d2,migrated,[2025,1])
    except ValueError: pass
    else: raise AssertionError('archive date accepted without body corroboration')
    check(fixture('2026-12-07','2026年12月7日中国人民银行开展了3045亿元隔夜逆回购操作。',[['期限','操作利率','中标量'],['隔夜','1.25%','3045亿元']],'隔夜逆回购操作情况'),'other_tenor')
    check(fixture('2026-11-13','2026年11月13日中国人民银行开展了3000亿元7天期逆回购操作。',[['期限','中标利率','中标量'],['7天','1.40%','3000亿元']]),'review')
    check(fixture('2018-11-05','2018年11月5日人民银行开展MLF操作4035亿元,无逆回购操作。',[['期限','操作量','操作利率'],['1年','4035亿元','3.30%']],'MLF操作情况'),'no_operation')
    check(fixture('2024-08-29','2024年8月29日人民银行进行了公开市场业务现券买断交易。',[['券种','买入价格(元)','买入量(亿元)'],['国债','100','4000']],'现券买断招标情况'),'other_instrument')
    print('PASS: original 20 fixture checks plus 2 new classification checks; synthetic fixtures only; no network')


ARCHIVE_POINTS_HASH = 'a7981edbb1e3bf0ffea0210b263df06f35e9208696e2f3b48472855809fa4a04'
ARCHIVE_VOLUME_HASH = '61081133a97a13e03a96de6bc528ba350149f6e76220188c011d2e016a56ff71'
ARCHIVE_EVIDENCE_HASH = 'f05e812044634b9157d35cb701771f864438e907381723be5903557d9ff2391a'
ARCHIVE_HEAD = {'source_url': 'https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/2026121608502130845/index.html', 'announcement': '2026-244', 'publication_date': '2026-12-16', 'status': 'other_tenor', 'reason': 'only non-target tenor recognized', 'sha256': '851673c325ac4a13fa344b825bc1895c8bef48def9810baae2547a128936402d'}
ARCHIVE_COUNTS = {'other_tenor': 123, 'other_instrument': 65, 'post_reform_volume_only': 1, 'observation': 2137, 'no_rate_zero_volume': 23, 'no_operation': 510}

DATA_PATH=Path(__file__).resolve().parent/'data/pboc_7day.json'
ALLOWED={'other_tenor','other_instrument','post_reform_volume_only','no_rate_zero_volume','no_operation'}

def digest(rows):
    return hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def identity(s):
    if not isinstance(s,str) or not re.fullmatch(r'20\d{2}-[1-9]\d*',s):raise ValueError('invalid notice ID')
    return tuple(map(int,s.split('-')))

def day(s):
    d=dt.date.fromisoformat(s)
    if d.isoformat()!=s:raise ValueError('invalid date')
    return d

def positive(v,limit):
    return type(v) in (int,float) and 0<v<limit

def proof(row):
    if not isinstance(row,dict) or not trusted(row['source_url']) or not re.fullmatch(r'\d+/index\.html',row['source_url'][len(ROOT):]):raise ValueError('invalid official notice URL')
    if not re.fullmatch(r'[0-9a-f]{64}',row['sha256']):raise ValueError('invalid source digest')
    return identity(row['announcement'])

def validate(data,today=None):
    today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    expected={'schema':1,'series':'PBOC','country':'CN','instrument':'PBOC_7day_reverse_repo_historical_rate','source':ROOT,'unit':'percent_per_annum','scope_start':'2015-01-01','start_date':'2015-01-22','as_of':'2026-10-30','reform_date':str(REFORM),'archive_notice_count':2859,'archive_status_counts':ARCHIVE_COUNTS,'archive_latest_notice_date':ARCHIVE_HEAD['publication_date'],'archive_head_announcement':ARCHIVE_HEAD['announcement'],'archive_head_source_url':ARCHIVE_HEAD['source_url'],'evidence_sha256':ARCHIVE_EVIDENCE_HASH,'archive_points_sha256':ARCHIVE_POINTS_HASH,'archive_volume_sha256':ARCHIVE_VOLUME_HASH}
    if any(data.get(k)!=v for k,v in expected.items()) or type(data.get('schema')) is not int:raise ValueError('historical identity or archive metadata mismatch')
    rows=data['points']
    if len(rows)!=2137 or digest(rows)!=ARCHIVE_POINTS_HASH:raise ValueError('frozen historical observations changed')
    prev=dt.date.min; seen=set()
    for r in rows:
        d=day(r['date']); k=proof(r)
        if not prev<d<REFORM or d>today or k[0]!=d.year or k in seen or not positive(r['value'],15) or not positive(r['volume_100m_cny'],1e7) or r['rate_kind'] not in RATE_HEADERS:raise ValueError('historical row invalid')
        seen.add(k);prev=d
    if rows[0]['date']!=data['start_date'] or rows[-1]['date']!=data['as_of'] or rows[-1]['source_url']!=data['latest_source_url']:raise ValueError('archive endpoints invalid')
    h=data['latest_checked_notice']; hk=proof(h); hd=day(h['publication_date']); ak=identity(ARCHIVE_HEAD['announcement'])
    if hk<ak or hk[0]!=hd.year or not day(ARCHIVE_HEAD['publication_date'])<=hd<=today or h['status'] not in ALLOWED or 'value' in h or 'rate' in h:raise ValueError('notice watermark invalid')
    if hk==ak and h!=ARCHIVE_HEAD:raise ValueError('archive watermark changed')
    vols=data['post_reform_volume_only'];prev=dt.date.min;pk=(0,0)
    if not vols or digest(vols[:1])!=ARCHIVE_VOLUME_HASH:raise ValueError('archive volume observation changed')
    for r in vols:
        d=day(r['publication_date']); k=proof(r)
        if not REFORM<=d<=hd or d<prev or not pk<k<=hk or k[0]!=d.year or not positive(r['volume_100m_cny'],1e7) or 'value' in r or 'rate' in r:raise ValueError('post-reform volume-only record invalid')
        if k==hk and (h['status']!='post_reform_volume_only' or any(h[f]!=r[f] for f in ('publication_date','volume_100m_cny','announcement','source_url','sha256'))):raise ValueError('latest volume watermark mismatch')
        prev=d;pk=k
    if h['status']=='post_reform_volume_only' and pk!=hk:raise ValueError('latest volume-only notice absent')
    return data

def preserve(old,new):
    if old['points']!=new['points']:raise ValueError('historical observations changed')
    if new['post_reform_volume_only'][:len(old['post_reform_volume_only'])]!=old['post_reform_volume_only']:raise ValueError('previous volume-only records lost or changed')
    a,b=old['latest_checked_notice'],new['latest_checked_notice']
    if identity(b['announcement'])<identity(a['announcement']) or b['publication_date']<a['publication_date'] or (a['announcement']==b['announcement'] and a!=b):raise ValueError('notice watermark regressed or changed')

def list_page(page,fetcher):
    u=ROOT+('index.html' if page==1 else f'17081-{page}.html')
    doc=Document(decode(fetcher(u))); links=list_links(doc,u)
    foot=re.search(r'总记录数[:：](\d+).*?当前页[:：](\d+)/(\d+)',doc.body)
    if not foot or int(foot[2])!=page:raise ValueError('list page mismatch')
    total,n=int(foot[1]),int(foot[3]); count=min(20,total-20*(page-1))
    if count<=0 or len(links)!=count or n!=(total+19)//20:raise ValueError('listing count mismatch')
    return links,(total,n)

def collect(old,fetcher=fetch,today=None):
    import copy
    today=today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    validate(old,today); out=copy.deepcopy(old); anchor=old['latest_checked_notice']; ak=identity(anchor['announcement']); new=[]; seen=set();prev=None
    first,snapshot=list_page(1,fetcher);found=False
    for page in range(1,min(snapshot[1],10)+1):
        links,snap=(first,snapshot) if page==1 else list_page(page,fetcher)
        if snap!=snapshot:raise ValueError('listing changed while reading; retry')
        for u,k in links:
            if u in seen or (prev and not ((prev[0]==k[0] and prev[1]==k[1]+1) or (prev[0]==k[0]+1 and prev[1]==1))):raise ValueError('notice list duplicate or sequence gap')
            seen.add(u);prev=k
            if k==ak:
                if u!=anchor['source_url']:raise ValueError('stored anchor URL changed; manual review')
                found=True;break
            if k<ak:raise ValueError('stored anchor missing')
            new.append((u,k))
        if found:break
    if not found:raise ValueError('stored anchor not reached within ten pages; manual catch-up')
    # Re-read anchor to confirm an accessible and identifiable source even on no-change days.
    ar=parse_detail(Document(decode(fetcher(anchor['source_url']))),anchor['source_url'],ak)
    if any(ar.get(k)!=anchor.get(k) for k in ('announcement','publication_date','status','volume_100m_cny')):raise ValueError('anchor content changed; manual review')
    lastdate=day(anchor['publication_date'])
    for u,k in reversed(new):
        raw=fetcher(u); row=parse_detail(Document(decode(raw)),u,k); row['sha256']=hashlib.sha256(raw).hexdigest(); d=day(row['publication_date'])
        if row['status'] not in ALLOWED or not REFORM<=d<=today or d<lastdate:raise ValueError('new notice needs manual review: '+str(row))
        if row['status']=='post_reform_volume_only':out['post_reform_volume_only'].append({f:row[f] for f in ('publication_date','volume_100m_cny','announcement','source_url','sha256')})
        out['latest_checked_notice']=row;lastdate=d
    if list_page(1,fetcher)!=(first,snapshot):raise ValueError('listing changed before verification completed; retry')
    if (today-lastdate).days>7:raise ValueError('official notice head older than seven days; reconfirm source')
    validate(out,today);preserve(old,out)
    print(f'PASS PBOC 7-day historical points {len(out["points"])}; new notices {len(new)}; latest official notice {lastdate}; rate observation remains {out["as_of"]}')
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__); mode=ap.add_mutually_exclusive_group(required=True)
    for flag in ('--check','--apply','--self-test'):mode.add_argument(flag,action='store_true')
    args=ap.parse_args()
    if args.self_test:self_test();return 0
    old=json.loads(DATA_PATH.read_text(encoding='utf-8'));new=collect(old)
    if args.apply and new!=old:
        import os,tempfile
        fd,p=tempfile.mkstemp(dir=DATA_PATH.parent,prefix='.pboc7day-',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(json.dumps(new,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
            os.chmod(p,DATA_PATH.stat().st_mode & 0o777);os.replace(p,DATA_PATH)
        finally:
            if os.path.exists(p):os.unlink(p)
    print('Stored data unchanged' if new==old else 'Updated verified notice metadata only' if args.apply else 'CHECK only; no writes')
    return 0

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('PBOC 7-day verification failed:',e,file=sys.stderr);sys.exit(1)
