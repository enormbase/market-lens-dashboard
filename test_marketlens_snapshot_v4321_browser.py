"""Offline UI regression. Source bytes copied from data/, mutations in memory only."""
import json,os,re,shutil,hashlib,base64
from pathlib import Path
from playwright.sync_api import sync_playwright
from test_marketlens_snapshot_fixture import payload,open_page
ROOT=Path(__file__).resolve().parent
HTML=(ROOT/'index.html').read_text()
HTML=re.sub(r'<script src="([^"]+)"></script>',lambda m:'<script>'+(ROOT/m[1]).read_text()+'</script>',HTML)
HTML=re.sub(r'<link[^>]*href="(assets/[^\"]+\.css)"[^>]*>',lambda m:'<style>'+(ROOT/m[1]).read_text()+'</style>',HTML)
IDS={'sofr.json':['SOFR'],'effr.json':['EFFR'],'us10y.json':['UST10'],'bund10.json':['BUND10'],'bok_rate.json':['BOK'],'curve_jp.json':['JGB2','JGB5','JGB10','JGB30'],'curve_kr.json':['KTB2','KTB3','KTB5','KTB10','KTB30'],'pboc_7day.json':['PBOC'],'fed_target.json':['FED'],'rba_policy.json':['RBA'],'lpr_cn.json':['LPR1','LPR5'],'ecb_dfr.json':['ECB'],'boj_policy.json':['BOJ'],'pboc_overnight.json':['PBOC_ON'],'cgb10_chinabond.json':['CGB10'],'cd91.json':['CD91'],'call_kr.json':['CALL_KR'],'tona.json':['TONA'],'estr.json':['ESTR'],'us3m.json':['UST3M'],'us2y.json':['UST2'],'us5y.json':['UST5'],'us30y.json':['UST30']}
ALL=[i for group in IDS.values() for i in group]
assert len(ALL)==31

def run():
    count=0
    def ok(name,v):
        nonlocal count
        assert v,name
        count+=1;print('PASS:',name,flush=True)
    def all_status():return payload(ROOT,{p.name:(True,'success') for p in (ROOT/'data').glob('*.json') if p.name!='refresh_status.json'})
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('MARKETLENS_CHROMIUM') or shutil.which('chromium'),headless=True,args=['--no-sandbox'])
        def start(files,expected,storage=None):
            page=b.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            open_page(page,HTML,files,storage)
            if expected:page.wait_for_function('(ids)=>ids.every(id=>BY_ID[id]?.real)',arg=expected)
            page.wait_for_timeout(400)
            return page,errors
        page,errors=start(all_status(),ALL)
        ok('all 31 official indicators and unique registration',page.evaluate('(ids)=>ids.every(id=>D.filter(d=>d.id===id).length===1&&BY_ID[id].real&&mlCompareEligible(BY_ID[id]))',ALL))
        ok('actual SOFR and EFFR full rows',page.evaluate('(counts)=>BY_ID.SOFR.series.length===counts[0]&&BY_ID.EFFR.series.length===counts[1]',[len(json.loads((ROOT/'data'/n).read_text())['points']) for n in ['sofr.json','effr.json']]))
        ok('green verified SOFR',page.evaluate("mlRefreshBadge(BY_ID.SOFR).includes('ml-checked-good')"))
        ok('normal demo remains explicitly demo',page.evaluate("!BY_ID.KOSPI.real&&mlCompareEligible(BY_ID.KOSPI)&&seriesFor(BY_ID.KOSPI).length>2"))
        ok('normal no browser errors',not errors);page.close()
        files=all_status();bad=['sofr.json','effr.json','us10y.json','bund10.json','bok_rate.json','curve_kr.json','curve_jp.json','fed_target.json','rba_policy.json','lpr_cn.json','ecb_dfr.json','boj_policy.json','pboc_overnight.json','pboc_7day.json','cgb10_chinabond.json','cd91.json','call_kr.json','tona.json','estr.json','us3m.json','us2y.json','us5y.json','us30y.json']
        # Every official source absent: still registered, no sample values anywhere.
        for n in bad:files.pop('data/'+n)
        page,errors=start(files,[])
        page.wait_for_function("mlOfficialSnapshot.failure('sofr.json')&&mlOfficialSnapshot.failure('us30y.json')")
        ok('all missing official sources retain rows but no values or series',page.evaluate('(ids)=>ids.every(id=>BY_ID[id]&&!BY_ID[id].real&&BY_ID[id].value===null&&seriesFor(BY_ID[id]).length===0&&!mlCompareEligible(BY_ID[id])&&valueText(BY_ID[id])==="—")',ALL))
        ok('all missing list rows have explicit unavailable and no demo',page.evaluate('(ids)=>ids.every(id=>{const s=metricRow(BY_ID[id]);return s.includes("공식 자료 확인 필요")&&!s.includes("시연 데이터")&&!s.includes("ml-checked-good")})',ALL))
        ok('home UST10 no numeric quote',page.locator('#overview-cards button[onclick="openDetail(\'UST10\')"] .amount').inner_text().strip()=='—%')
        for id in ALL:
            page.evaluate('(id)=>openDetail(id)',id)
            ok('missing detail no chart or compare '+id,page.locator('#detail-drawer .primary-btn').is_disabled() and page.locator('#detail-plot svg').count()==0 and '공식 자료 확인 필요' in page.locator('#detail-drawer').inner_text())
        ok('missing sources do not block demo comparisons',page.evaluate("closeDetail();setCompare(['KOSPI','SOFR']);compareIds.join(',')==='KOSPI'"))
        ok('all missing no browser errors',not errors);page.close()
        files=all_status()
        for name in ['sofr.json','effr.json']:
            doc=json.loads(files['data/'+name]);doc['points'][10]['value']='INVALID';files['data/'+name]=json.dumps(doc).encode()
        # EFFR also gets a matching digest, so structural validation must still reject it.
        m=json.loads(files['data/refresh_status.json']);m['files']['effr.json']['sha256']=hashlib.sha256(files['data/effr.json']).hexdigest();files['data/refresh_status.json']=json.dumps(m).encode()
        page,errors=start(files,[i for i in ALL if i not in ['SOFR','EFFR']]);page.wait_for_function("mlOfficialSnapshot.failure('sofr.json')&&mlOfficialSnapshot.failure('effr.json')")
        ok('hash mismatch SOFR and matched-hash malformed EFFR both fail closed',page.evaluate("!BY_ID.SOFR.real&&!BY_ID.EFFR.real&&!mlCompareEligible(BY_ID.SOFR)&&!mlCompareEligible(BY_ID.EFFR)&&!mlRefreshBadge(BY_ID.SOFR).includes('good')&&!mlRefreshBadge(BY_ID.EFFR).includes('good')"))
        ok('unrelated valid quote stays green',page.evaluate("BY_ID.BUND10.real&&mlRefreshBadge(BY_ID.BUND10).includes('ml-checked-good')"))
        ok('corruption no browser errors',not errors);page.close()
        files=all_status();m=json.loads(files['data/refresh_status.json']);m['files']['sofr.json']['collector_outcome']='failure';m['files']['ecb_decision.json']['audit_ok']=False;files['data/refresh_status.json']=json.dumps(m).encode()
        page,errors=start(files,ALL)
        ok('collector failure retains actual SOFR and red status',page.evaluate("BY_ID.SOFR.real&&mlRefreshBadge(BY_ID.SOFR).includes('ml-checked-bad')"))
        ok('ECB meeting audit attention does not lose DFR or show green',page.evaluate("BY_ID.ECB.real&&!mlRefreshBadge(BY_ID.ECB).includes('ml-checked-good')"))
        ok('warning path no browser errors',not errors);page.close()
        # Browser rendering uses an explicit in-memory IDB fixture because the
        # sandbox blocks real HTTPS origins. The saved bytes come from a successful
        # simulated first visit; subsequent visits load them through the same LKG code.
        selected=['SOFR','EFFR','UST10','BUND10'];selected_files=['data/sofr.json','data/effr.json','data/us10y.json','data/bund10.json']
        def small():return {k:v for k,v in all_status().items() if k in selected_files or k=='data/refresh_status.json'}
        page,errors=start(small(),selected,{})
        page.wait_for_function('fixtureStorage.size===4')
        stored=page.evaluate("Object.fromEntries([...fixtureStorage].map(([k,v])=>{const a=new Uint8Array(v.bytes);let s='';for(let i=0;i<a.length;i+=16384)s+=String.fromCharCode(...a.subarray(i,i+16384));return [k,{...v,bytes:btoa(s)}]}))")
        ok('first healthy visit saves four audited files',len(stored)==4);page.close()
        files=small();files.pop('data/sofr.json');files['data/effr.json']=b'{broken'
        page,errors=start(files,selected,stored)
        ok('LKG missing and corrupt data preserve exact actual full series',page.evaluate("mlOfficialSnapshot.retained('sofr.json')&&mlOfficialSnapshot.retained('effr.json')&&BY_ID.SOFR.series.length==JSON.parse(new TextDecoder().decode(fixtureStorage.get('sofr.json').bytes)).points.length&&BY_ID.EFFR.series.length==JSON.parse(new TextDecoder().decode(fixtureStorage.get('effr.json').bytes)).points.length"))
        ok('LKG warnings and last healthy date no green',page.evaluate("mlRefreshBadge(BY_ID.SOFR).includes('최신 자료 로드 실패')&&mlRefreshBadge(BY_ID.EFFR).includes('신규 자료 검증 실패')&&mlRefreshBadge(BY_ID.SOFR).includes('마지막 정상 갱신 확인')&&!mlRefreshBadge(BY_ID.SOFR).includes('ml-checked-good')"))
        ok('LKG list uses approved exact notice',page.evaluate("metricRow(BY_ID.SOFR).includes('최신 데이터는 현재 확인 중이며, 기존 공식 데이터와 과거 시계열은 정상적으로 이용할 수 있습니다.')"))
        page.evaluate("openDetail('SOFR')")
        ok('LKG detail chart and compare enabled',page.locator('#detail-drawer .ml-data-issue').count()>0 and page.locator('#detail-plot svg').count()>0 and not page.locator('#detail-drawer .primary-btn').is_disabled())
        page.evaluate("closeDetail();setCompare(['SOFR','EFFR','UST10','BUND10'])")
        ok('LKG four-series comparison retains actual series and notice',page.evaluate("compareIds.length===4&&document.querySelector('#compare-meta').textContent.includes('최신 데이터는 현재 확인 중이며')&&document.querySelector('#compare-chart svg')!==null"))
        ok('LKG no browser errors',not errors);page.close()
        files=small();files.pop('data/refresh_status.json')
        page,errors=start(files,selected,stored)
        ok('LKG manifest outage retains four cached official indicators no green',page.evaluate('(ids)=>ids.every(id=>BY_ID[id].real&&mlCompareEligible(BY_ID[id])&&!mlRefreshBadge(BY_ID[id]).includes("ml-checked-good"))',selected))
        ok('LKG manifest outage home notice',page.locator('#ml-home-official').inner_text().find('최신 데이터는 현재 확인 중이며')>=0)
        ok('LKG manifest outage no errors',not errors);page.close()
        page,errors=start(small(),selected,stored)
        ok('recovery normal actual data and warning automatically cleared on reload',page.evaluate("!mlOfficialSnapshot.retained('sofr.json')&&mlRefreshBadge(BY_ID.SOFR).includes('ml-checked-good')&&!metricRow(BY_ID.SOFR).includes('최신 데이터는 현재 확인 중이며')"))
        ok('recovery no browser errors',not errors);page.close()
        b.close()
    print(f'PASS: {count} V4.32.1 browser checks (offline)')
if __name__=='__main__':run()
