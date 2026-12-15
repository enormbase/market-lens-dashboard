#!/usr/bin/env python3
"""Optional offline Chromium regression suite. Requires Python playwright + Chromium.
No network: inline the shipped scripts/styles, and serve only stored JSON via a fetch stub.
Run from project root: python3 test_marketlens_compare_v43076_browser.py
Optional --root _site checks a locally prepared Pages artifact instead.
"""
import argparse, json, os, re, shutil
from pathlib import Path


def run(root, screenshots=None):
    from playwright.sync_api import sync_playwright
    html=(root/'index.html').read_text(encoding='utf-8')
    files={str(f.relative_to(root)):json.loads(f.read_text(encoding='utf-8')) for f in (root/'data').glob('*.json')}
    init='<script>const mlFixture='+json.dumps(files,ensure_ascii=True).replace('</','<\\/')+r'''; window.fetch=async function(u){const k=String(u).split('?')[0].replace(/^\.\//,'');return {ok:k in mlFixture,json:async()=>structuredClone(mlFixture[k])};};</script>'''
    html=html.replace('<head>','<head>'+init,1)
    html=re.sub(r'<script src="([^"]+)"></script>',lambda m:'<script>'+(root/m[1]).read_text(encoding='utf-8')+'</script>',html)
    html=re.sub(r'<link[^>]*href="(assets/[^\"]+\.css)"[^>]*>',lambda m:'<style>'+(root/m[1]).read_text(encoding='utf-8')+'</style>',html)
    checks=[]; errors=[]
    def ok(name,condition):
        assert condition,name
        checks.append(name);print('PASS:',name,flush=True)
    with sync_playwright() as p:
        exe=os.getenv('MARKETLENS_CHROMIUM') or shutil.which('chromium') or shutil.which('chromium-browser')
        b=p.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox'])
        page=b.new_page(viewport={'width':1440,'height':1000})
        page.route('**/*',lambda r:r.abort())
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on('dialog',lambda d:d.accept())
        page.set_content(html,wait_until='load')
        page.wait_for_function("D.filter(x=>x.real).length>=30")
        page.wait_for_timeout(150)
        ev=page.evaluate
        def state(): return ev('({ids:compareIds.slice(),period,mode,layout:mlCompareLayout})')
        def set_ids(ids): ev('(ids)=>setCompare(ids)',ids)
        def svg(): return page.locator('#compare-chart svg').first
        def axis_count(): return page.locator('#compare-chart [data-axis-position]').count()
        ev("navigate('compare')")
        ok('initial defaults and empty state',state()=={'ids':[],'period':'5Y','mode':'raw','layout':'overlay'} and '0 / 4' in page.locator('#compare-note').inner_text())
        ok('30 official catalog series loaded from stored JSON',ev('D.filter(x=>x.real).length')>=30)
        ok('catalog eligibility includes official rates, excludes analyses',ev("mlCompareEligible(BY_ID.UST10)&&!mlCompareEligible({id:'curve_us',name:'수익률곡선'})"))
        mixed=['KOSPI','USDKRW','UST10','GOLD']
        for i in range(1,5):
            set_ids(mixed[:i]);ok(f'{i} series and independent axis layout',axis_count()==i and page.locator('#compare-chips .chip').count()==i and page.locator('#compare-chart [data-chart-series]').count()==i)
        ok('four axis slots',set(page.locator('#compare-chart [data-axis-position]').evaluate_all('(a)=>a.map(x=>x.dataset.axisPosition)'))=={'inner-left','inner-right','outer-left','outer-right'})
        ok('four visible lines including mixed observation cadence',ev("Array.from(document.querySelectorAll('#compare-chart [data-chart-series]')).every(g=>[...g.querySelectorAll('polyline')].some(l=>l.points.numberOfItems>1))"))
        ok('axis labels within viewport and separated',ev("""(()=>{const svg=document.querySelector('#compare-chart svg');const cols=[...svg.querySelectorAll('[data-axis-position]')].map(g=>g.getBBox()).sort((a,b)=>a.x-b.x);return cols.every((r,i)=>r.x>=0&&r.x+r.width<=svg.viewBox.baseVal.width&&(!i||cols[i-1].x+cols[i-1].width<r.x))})()"""))
        ok('four distinct series colors',ev("new Set(colors).size===4"))
        if screenshots: page.locator('.compare-panel').screenshot(path=str(screenshots/'mixed_axes.png'))
        ev("mlTryAddCompare('SP500')")
        ok('fifth add rejected without replacement',state()['ids']==mixed)
        ev("mlTryAddCompare('KOSPI')")
        ok('duplicate ignored',state()['ids']==mixed)
        ev("setPeriod('3Y');mlSetCompareLayout('split');setMode('pct');removeCompare('GOLD');mlTryAddCompare('GOLD');renderCompare()")
        ok('manual settings preserved on remove/add',state()=={'ids':mixed,'period':'3Y','mode':'pct','layout':'split'})
        ok('four split panels',page.locator('.ml-compare-split-chart').count()==4)
        area=page.locator('.ml-compare-split-chart #hover-area').first
        area.scroll_into_view_if_needed();box=area.bounding_box();page.mouse.move(box['x']+box['width']*.5,box['y']+box['height']*.5)
        ok('split crosshairs synchronized',page.locator('.ml-compare-split-chart #hover-line[opacity="1"]').count()==4)
        tips=page.locator('.ml-compare-split-chart .chart-tooltip').all_text_contents()
        ok('split tooltip dates identical',len(tips)==4 and len({t[:10] for t in tips})==1)
        page.keyboard.press('ArrowRight')
        ok('keyboard observation selection updates four panels',page.locator('.ml-compare-split-chart #hover-line[opacity="1"]').count()==4 and len({t[:10] for t in page.locator('.ml-compare-split-chart .chart-tooltip').all_text_contents()})==1)
        ev("mlSetCompareLayout('overlay')")
        ok('pct overlay includes zero and four end labels', '0%' in svg().locator('text').all_text_contents() and svg().locator('[data-chart-series] rect').count()==4)
        area=page.locator('#compare-chart #hover-area');area.scroll_into_view_if_needed();box=area.bounding_box();y=box['y']+box['height']*.45
        page.mouse.move(box['x']+box['width']*.25,y);page.mouse.down();page.mouse.move(box['x']+box['width']*.6,y,steps=10);page.mouse.up()
        ok('drag zoom active',page.locator('#ml-v4199-toolbar [data-action="restore"]').is_enabled())
        ok('zoom leaves manual period and mode',state()['period']=='3Y' and state()['mode']=='pct')
        rng=page.locator('.mlz-range').inner_text();page.locator('#ml-v4199-toolbar [data-action="forward"]').click()
        ok('pan changes visible range',page.locator('.mlz-range').inner_text()!=rng)
        page.locator('#ml-v4199-toolbar [data-action="restore"]').click()
        ok('restore full range',not page.locator('#ml-v4199-toolbar [data-action="restore"]').is_enabled())
        # Same group, real data, signed/negative baseline and zero axis.
        set_ids(['JGB5','JGB30','ECB','UST10'])
        ok('recommendation starts with 5Y raw overlay',state()['period']=='5Y' and state()['mode']=='raw' and state()['layout']=='overlay')
        ok('four real interest rates share one axis',axis_count()==1)
        ok('raw zero tick exact',svg().locator('[data-axis-tick="0"]').text_content()=='0')
        if screenshots:page.locator('.compare-panel').screenshot(path=str(screenshots/'real_rates.png'))
        ev("setPeriod('10Y')")
        ok('10Y common calendar and short series starts only at actual first date',ev("""(()=>{const rows=getAligned(['SOFR','UST10'],3653);return rows[0].date<'2018-04-02'&&rows.filter(r=>r.date<'2018-04-02').every(r=>r.vals[0]===null)&&rows.some(r=>r.date==='2018-04-02'&&Number.isFinite(r.vals[0]));})()"""))
        ok('signed change and zero baseline math',ev('mlSignedPct(0,-.5)===100&&mlSignedPct(1,0)===null&&mlSignedPct(null,1)===null'))
        set_ids(['KOSPI','USDKRW','UST10','GOLD']);ev("setPeriod('1M')")
        ok('short interval keeps absent demo observations absent',ev("getAligned(['KOSPI','UST10'],31).every(r=>r.vals[0]===null)"))
        set_ids(['KOSPI','USDKRW','UST10','GOLD']);page.locator('#compare-chips .chip').first.hover()
        ok('chip hover highlights its line and dims others',ev("document.querySelector('[data-chart-series=KOSPI]').style.opacity==='1'&&document.querySelector('[data-chart-series=GOLD]').style.opacity==='0.26'"))
        page.mouse.move(5,5)
        page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(250)
        ok('mobile preserves overlay, scroll contained within chart',ev("document.documentElement.scrollWidth<=innerWidth&&document.querySelector('#compare-chart').scrollWidth>document.querySelector('#compare-chart').clientWidth&&mlCompareLayout==='overlay'"))
        ok('mobile scroll hint visible',page.locator('.ml-compare-mobile-note').is_visible())
        if screenshots:page.locator('#compare-chart').screenshot(path=str(screenshots/'mobile_overlay.png'))
        ev("mlSetCompareLayout('split')")
        ok('mobile four split charts without page overflow',page.locator('.ml-compare-split-chart').count()==4 and ev('document.documentElement.scrollWidth<=innerWidth'))
        if screenshots:page.locator('#compare-chart').screenshot(path=str(screenshots/'mobile_split.png'))
        page.set_viewport_size({'width':1440,'height':1000});page.wait_for_timeout(200)
        ev("navigate('sectors');openDetail('UST10')")
        ok('official detail opens',page.locator('#detail-cover').evaluate("e=>e.classList.contains('open')") and '미국 국채' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();openDetail('BOK')")
        ok('BOK detail keeps decision and schedule', '3.25' in page.locator('#detail-drawer').inner_text() and '2027' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();openDetail('RBA')")
        ok('RBA detail keeps decision and schedule', '4.85' in page.locator('#detail-drawer').inner_text() and '2027' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();openDetail('ECB')")
        ok('ECB detail opens', '2.50' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();openDetail('BOJ')")
        ok('BOJ detail opens', '1.25' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();openDetail('FED')")
        ok('Fed detail opens', '4.25' in page.locator('#detail-drawer').inner_text())
        ev("closeDetail();navigate('home')")
        ok('home navigation',page.locator('#home').evaluate("e=>e.classList.contains('active')"))
        ok('no unhandled browser errors',not errors)
        b.close()
    print(f'PASS: {len(checks)} browser checks (stored JSON fixture; no live network)')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--screenshots',type=Path);a=p.parse_args()
    if a.screenshots:a.screenshots.mkdir(parents=True,exist_ok=True)
    run(a.root,a.screenshots)
