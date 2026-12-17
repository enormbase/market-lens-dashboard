#!/usr/bin/env python3
"""Offline Chromium UI checks. Stored official JSON, synthetic workflow outcome only."""
import argparse,json,os,re,shutil
from datetime import datetime,timezone,timedelta
from pathlib import Path

def run(root,screenshots=None):
    from playwright.sync_api import sync_playwright
    html=(root/'index.html').read_text()
    html=re.sub(r'<script src="([^"]+)"></script>',lambda m:'<script>'+(root/m[1]).read_text()+'</script>',html)
    html=re.sub(r'<link[^>]*href="(assets/[^\"]+\.css)"[^>]*>',lambda m:'<style>'+(root/m[1]).read_text()+'</style>',html)
    data={str(f.relative_to(root)):json.loads(f.read_text()) for f in (root/'data').glob('*.json')}
    now=datetime.now(timezone(timedelta(hours=9)))
    count=0
    def ok(name,v):
        nonlocal count
        assert v,name
        count+=1;print('PASS:',name,flush=True)
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('MARKETLENS_CHROMIUM') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
        def start(case):
            payload=dict(data);payload['data/refresh_status.json']={'schema':1,'checked_at_kst':now.isoformat(),'date_kst':now.date().isoformat(),'files':{'pboc_7day.json':{'audit_ok':True,'collector_outcome':'failure' if case=='failure' else 'success'},'pboc_overnight.json':{'audit_ok':True,'collector_outcome':'success'}}}
            if case=='missing':payload.pop('data/pboc_7day.json')
            if case=='malformed':payload['data/pboc_7day.json']={**data['data/pboc_7day.json'],'as_of':'2026-12-17'}
            init='<script>const mlFixture='+json.dumps(payload,ensure_ascii=True).replace('</','<\\/')+r''';window.fetch=async function(u){const k=String(u).split('?')[0].replace(/^\.\//,'');return {ok:k in mlFixture,json:async()=>structuredClone(mlFixture[k])};};</script>'''
            page=b.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.route('**/*',lambda route:route.abort());page.set_content(html.replace('<head>','<head>'+init,1),wait_until='load');page.wait_for_function('BY_ID.PBOC_ON.real&&BY_ID.UST10.real');page.wait_for_timeout(200)
            return page,errors
        page,errors=start('success');ev=page.evaluate
        ok('one shared registry entry, real 2137 points',ev("D.filter(x=>x.id==='PBOC').length===1&&BY_ID.PBOC.real&&BY_ID.PBOC.series.length===2137&&BY_ID.PBOC.value===1.4&&mlCompareEligible(BY_ID.PBOC)"))
        ok('overnight and 7-day have disjoint actual dates',ev("BY_ID.PBOC.asOf==='2026-10-30'&&BY_ID.PBOC_ON.series[0].date==='2026-11-02'&&BY_ID.PBOC_ON.value===1.25"))
        ev("goSector(4);setRegion('CN')")
        row=page.locator('#catalog-list button[onclick="openDetail(\'PBOC\')"]');on=page.locator('#catalog-list button[onclick="openDetail(\'PBOC_ON\')"]')
        ok('historic rate and role distinct in integrated list', '1.40' in row.inner_text() and '과거 주요 정책금리' in row.inner_text() and '2026.11.02' in row.inner_text())
        ok('current overnight role distinct', '현행 주요 정책금리' in on.inner_text() and '중앙은행 기준금리 역할' in on.inner_text())
        ok('historical observation date and green check separate', '데이터 기준일 10월 30일' in row.inner_text() and row.locator('.ml-checked-good').count()==1)
        if screenshots:page.locator('#catalog-list').screenshot(path=str(screenshots/'china_catalog.png'))
        row.click();drawer=page.locator('#detail-drawer')
        ok('historical dedicated detail with volume and dates',all(t in drawer.inner_text() for t in ['1.40','2026-10-30','2026-11-13','3,000억 위안','2,137개','복수금리 낙찰 방식']))
        ok('historical detail chart rendered',page.locator('#detail-plot svg').count()==1)
        ev("setDetailPeriod('10Y')")
        ok('10Y detail actual observations, no fabricated future',ev("getAligned(['PBOC'],3653).at(-1).date==='2026-10-30'&&getAligned(['PBOC'],3653).filter(r=>Number.isFinite(r.vals[0])).length>1800"))
        ok('detail zoom controls exist',page.locator('#detail-drawer button').filter(has_text='전체').count()>0 or page.locator('#detail-drawer [data-action="restore"]').count()>0 or '구간 확대' in drawer.inner_text())
        if screenshots:drawer.screenshot(path=str(screenshots/'china_7day_detail.png'))
        ev("openDetail('PBOC_ON')")
        ok('overnight detail explanation and historic shortcut',all(t in drawer.inner_text() for t in ['현행 주요 정책금리','중앙은행이 자금의 가격','7일물 역레포 과거 이력 보기']))
        ev("closeDetail();setCompare(['PBOC','PBOC_ON','BOK','FED']);setPeriod('ALL')")
        ok('four-way compare includes both distinct PBOC series',ev("compareIds.length===4&&compareIds.includes('PBOC')&&compareIds.includes('PBOC_ON')") and page.locator('#compare-chart [data-chart-series="PBOC"]').count()==1)
        ok('compare entire period has all 2137 historical points, exact gaps',ev("getAligned(['PBOC','PBOC_ON'],36500).filter(r=>Number.isFinite(r.vals[0])).length===2137&&getAligned(['PBOC','PBOC_ON'],36500).every(r=>!(Number.isFinite(r.vals[0])&&Number.isFinite(r.vals[1])))"))
        ok('compare historical warning explicit', '2026.10.30까지의 과거 금리' in page.locator('#compare-note').inner_text())
        if screenshots:page.locator('.compare-panel').screenshot(path=str(screenshots/'china_compare.png'))
        ev("mlSetCompareLayout('split');setMode('pct')")
        ok('split percent works without stitching',ev("mlCompareLayout==='split'&&mode==='pct'&&compareIds.length===4"))
        page.set_viewport_size({'width':390,'height':844});ev("goSector(4);setRegion('CN')")
        ok('mobile catalog not horizontally overflowing',ev('document.documentElement.scrollWidth<=window.innerWidth+2'))
        ok('success path no browser errors',not errors);page.close()
        for case in ('failure','missing','malformed'):
            page,errors=start(case);ev=page.evaluate;ev("goSector(4);setRegion('CN')");row=page.locator('#catalog-list button[onclick="openDetail(\'PBOC\')"]')
            if case=='failure':ok('collector failure preserves prior actual rate and red badge',ev('BY_ID.PBOC.real&&BY_ID.PBOC.value===1.4') and row.locator('.ml-checked-bad').count()==1)
            else:
                ok(case+' data excludes comparison and never generates mock rates',ev('!BY_ID.PBOC.real&&!mlCompareEligible(BY_ID.PBOC)&&seriesFor(BY_ID.PBOC).length===0') and '시연 데이터' not in row.inner_text() and '1.45' not in row.inner_text())
                row.click();ok(case+' detail pending without synthetic chart',page.locator('#detail-plot svg').count()==0 and page.locator('#detail-drawer .primary-btn').is_disabled())
            ok(case+' no browser errors',not errors);page.close()
        b.close()
    print(f'PASS: {count} PBOC browser checks (offline)')
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path(__file__).resolve().parent);a.add_argument('--screenshots',type=Path);args=a.parse_args()
    if args.screenshots:args.screenshots.mkdir(parents=True,exist_ok=True)
    run(args.root,args.screenshots)
