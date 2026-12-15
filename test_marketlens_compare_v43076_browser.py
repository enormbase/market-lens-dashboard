#!/usr/bin/env python3
"""Optional offline Chromium regression suite. Requires Python playwright + Chromium.
No network: inline the shipped scripts/styles, and serve only stored JSON via a fetch stub.
Run from project root: python3 test_marketlens_compare_v43076_browser.py
Optional --root _site checks a locally prepared Pages artifact instead.
"""
import argparse, json, os, re, shutil
from datetime import datetime, timezone, timedelta
from pathlib import Path


def run(root, screenshots=None):
    from playwright.sync_api import sync_playwright
    html=(root/'index.html').read_text(encoding='utf-8')
    files={str(f.relative_to(root)):json.loads(f.read_text(encoding='utf-8')) for f in (root/'data').glob('*.json')}
    # The deployed status manifest is not tracked in the source ZIP. Simulate
    # two outcomes only inside the browser fixture, never in operational JSON.
    now=datetime.now(timezone(timedelta(hours=9)))
    files['data/refresh_status.json']={'schema':1,'checked_at_kst':now.isoformat(),'date_kst':now.date().isoformat(),'files':{'cd91.json':{'audit_ok':True,'collector_outcome':'success'},'call_kr.json':{'audit_ok':True,'collector_outcome':'failure'}}}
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
        ok('compact legend units agree with axes',ev("""[...document.querySelectorAll('#compare-meta [data-highlight-id]')].every(l=>{const a=[...document.querySelectorAll('#compare-chart [data-axis-members]')].find(g=>g.dataset.axisMembers.split(' ').includes(l.dataset.highlightId));return a&&l.querySelector('.ml-axis-link').textContent==='('+a.dataset.axisUnit+')'})"""))
        ok('independent axis ticks and abbreviations match series strokes',ev("""[...document.querySelectorAll('#compare-chart [data-axis-members]')].every(a=>{const s=document.querySelector('[data-chart-series="'+a.dataset.axisMembers+'"] [stroke-width="2.7"]');return s&&[...a.querySelectorAll('[data-axis-tick],[data-axis-heading]')].every(t=>t.getAttribute('fill')===s.getAttribute('stroke'))})"""))
        ok('independent headers contain only exact abbreviations, no bars',ev("""[...document.querySelectorAll('#compare-chart [data-axis-members]')].every(a=>a.querySelector('[data-axis-heading]').textContent===a.dataset.axisMembers&&!a.querySelector('[data-axis-swatch],rect'))"""))
        ok('all raw ticks have small adjacent units matching their axis',ev("""[...document.querySelectorAll('#compare-chart [data-axis-tick]')].every(t=>{const v=t.querySelector('[data-axis-value]'),u=t.querySelector('[data-axis-unit-label]');return v&&u&&u.textContent===t.closest('[data-axis-members]').dataset.axisUnit&&parseFloat(getComputedStyle(u).fontSize)<parseFloat(getComputedStyle(v).fontSize)&&u.getBBox().x>=v.getBBox().x+v.getBBox().width-1})"""))
        if screenshots: page.locator('.compare-panel').screenshot(path=str(screenshots/'mixed_axes.png'))
        set_ids(['KR_CCI','KR_IP','KR_SEMI','JP_CPI'])
        ok('user four-axis screenshot example: readable abbreviations and distinct axes',axis_count()==4 and set(svg().locator('[data-axis-heading]').all_text_contents())=={'KR_CCI','KR_IP','KR_SEMI','JP_CPI'})
        if screenshots:page.locator('.compare-panel').screenshot(path=str(screenshots/'user_four_axes.png'))
        set_ids(mixed)
        ev("mlTryAddCompare('SP500')")
        ok('fifth add rejected without replacement',state()['ids']==mixed)
        ev("mlTryAddCompare('KOSPI')")
        ok('duplicate ignored',state()['ids']==mixed)
        ev("setPeriod('3Y');mlSetCompareLayout('split');setMode('pct');removeCompare('GOLD');mlTryAddCompare('GOLD');renderCompare()")
        ok('manual settings preserved on remove/add',state()=={'ids':mixed,'period':'3Y','mode':'pct','layout':'split'})
        ok('four split panels',page.locator('.ml-compare-split-chart').count()==4)
        ok('split percentage legend uses percent not original units',all('(%)'==t for t in page.locator('#compare-meta .ml-axis-link').all_text_contents()))
        area=page.locator('.ml-compare-split-chart #hover-area').first
        area.scroll_into_view_if_needed();box=area.bounding_box();page.mouse.move(box['x']+box['width']*.5,box['y']+box['height']*.5)
        ok('split crosshairs synchronized',page.locator('.ml-compare-split-chart #hover-line[opacity="1"]').count()==4)
        tips=page.locator('.ml-compare-split-chart .chart-tooltip').all_text_contents()
        ok('split tooltip dates identical',len(tips)==4 and len({t[:10] for t in tips})==1)
        page.keyboard.press('ArrowRight')
        ok('keyboard observation selection updates four panels',page.locator('.ml-compare-split-chart #hover-line[opacity="1"]').count()==4 and len({t[:10] for t in page.locator('.ml-compare-split-chart .chart-tooltip').all_text_contents()})==1)
        ev("mlSetCompareLayout('overlay')")
        ok('pct overlay includes zero and four end labels', '0%' in svg().locator('text').all_text_contents() and svg().locator('[data-chart-series] rect').count()==4)
        ok('pct overlay common axis includes all four swatches',axis_count()==1 and svg().locator('[data-axis-swatch]').count()==4 and all('공통 %' in t for t in page.locator('#compare-meta .ml-axis-link').all_text_contents()))
        ok('pct zero tick uses small percent suffix',svg().locator('[data-axis-tick="0"] [data-axis-unit-label]').text_content()=='%')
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
        ok('raw zero tick exact',svg().locator('[data-axis-tick="0"] [data-axis-value]').text_content()=='0')
        if screenshots:page.locator('.compare-panel').screenshot(path=str(screenshots/'real_rates.png'))
        set_ids(['LPR1','BOJ','UST3M','KQ_PERSONAL'])
        ok('user mixed-rate example retains 3 axes and two percent scales',axis_count()==3 and svg().locator('[data-axis-unit="%"]').count()==2)
        shared=svg().locator('[data-axis-members="LPR1 UST3M"]')
        ok('shared rate axis displays both matching colors',shared.locator('[data-axis-swatch]').count()==2 and shared.locator('text').first.get_attribute('fill')=='#475569')
        ok('same percent unit legend distinguishes independent and common axis',ev("""(()=>{const a=document.querySelector('#compare-meta [data-highlight-id=LPR1] .ml-axis-link').textContent,b=document.querySelector('#compare-meta [data-highlight-id=BOJ] .ml-axis-link').textContent,c=document.querySelector('#compare-meta [data-highlight-id=UST3M] .ml-axis-link').textContent;return a===c&&a!==b&&a.includes('공통 %')&&!b.includes('공통')})()"""))
        if screenshots:page.locator('.compare-panel').screenshot(path=str(screenshots/'user_mixed_rates.png'))
        page.locator('#compare-meta [data-highlight-id=LPR1]').hover()
        ok('legend hover highlights only chosen line and its shared axis',ev("document.querySelector('[data-chart-series=LPR1]').classList.contains('ml-series-active')&&document.querySelector('[data-chart-series=UST3M]').style.opacity==='0.26'&&document.querySelector('[data-axis-members=\"LPR1 UST3M\"]').classList.contains('ml-axis-active')&&document.querySelector('[data-axis-swatch=UST3M]').style.opacity==='0.3'"))
        shared.locator('text').first.hover()
        ok('axis hover highlights all shared members',ev("document.querySelector('[data-chart-series=LPR1]').style.opacity==='1'&&document.querySelector('[data-chart-series=UST3M]').style.opacity==='1'&&document.querySelector('[data-chart-series=BOJ]').style.opacity==='0.26'"))
        page.mouse.move(5,5)
        ok('hover exit restores all series',ev("[...document.querySelectorAll('#compare-chart [data-chart-series]')].every(g=>g.style.opacity==='1')"))
        shared.focus()
        ok('axis keyboard focus highlights group',ev("document.querySelector('[data-chart-series=BOJ]').style.opacity==='0.26'"))
        shared.evaluate('e=>e.blur()')
        ok('keyboard blur restores series',ev("document.querySelector('[data-chart-series=BOJ]').style.opacity==='1'"))
        ok('crosshair cannot intercept drag',svg().locator('#hover-line').evaluate("e=>getComputedStyle(e).pointerEvents")=='none')
        svg().locator('#hover-area').scroll_into_view_if_needed()
        xy=ev("""(()=>{const line=document.querySelector('[data-chart-series=UST3M] polyline');const pts=[...Array.from({length:line.points.numberOfItems},(_,i)=>line.points.getItem(i))];const q=pts.reduce((a,b)=>a.y<b.y?a:b);const t=new DOMPoint(q.x,q.y).matrixTransform(line.getScreenCTM());return [t.x,t.y]})()""")
        page.mouse.move(*xy)
        ok('hover near an actual plotted observation highlights its line and axis',ev("document.querySelector('[data-chart-series=UST3M]').classList.contains('ml-series-active')&&document.querySelector('[data-chart-series=BOJ]').style.opacity==='0.26'"))
        page.mouse.move(5,5)
        set_ids(['JGB5','JGB30','ECB','UST10'])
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
        ev("closeDetail();navigate('sectors');setRegion('all')")
        note='공식 데이터의 공표 시차 및 갱신 주기에 따라 데이터 기준일과 최종 갱신 확인일은 다를 수 있습니다.'
        for i in range(8):
            page.locator('#sector-tabs button').nth(i).click()
            ok(f'sector {i+1}: same date note, no old green dot',page.locator('#sectors .ml-data-date-note').inner_text()==note and page.locator('#sectors .filterbar .green-dot').count()==0 and '미니차트로 흐름 확인' not in page.locator('#sectors .filterbar').inner_text())
        page.locator('#sector-tabs button').nth(4).click()
        ok('official rows retain date and simulated good/failure status', '데이터 기준일' in page.locator('#catalog-list').inner_text() and page.locator('#catalog-list .ml-checked-good').count()==1 and page.locator('#catalog-list .ml-checked-bad').count()==1)
        if screenshots:page.locator('#sectors .filterbar').screenshot(path=str(screenshots/'date_notice.png'))
        page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150)
        ok('mobile date notice wraps without page overflow',page.locator('#sectors .ml-data-date-note').is_visible() and ev('document.documentElement.scrollWidth<=innerWidth'))
        page.set_viewport_size({'width':1440,'height':1000})
        ev("closeDetail();navigate('home')")
        ok('home navigation',page.locator('#home').evaluate("e=>e.classList.contains('active')"))
        ok('no unhandled browser errors',not errors)
        b.close()
    print(f'PASS: {len(checks)} browser checks (stored JSON fixture; no live network)')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--screenshots',type=Path);a=p.parse_args()
    if a.screenshots:a.screenshots.mkdir(parents=True,exist_ok=True)
    run(a.root,a.screenshots)
