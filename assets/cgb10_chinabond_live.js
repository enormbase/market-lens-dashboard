/* Market Lens V4.27 — CCDC ChinaBond government yield curve, 10-year maturity point.
 * Official observations only. This is NOT an individual benchmark bond's yield.
 * Loading failure must not create demo observations or enable comparison.
 */
(() => {
  'use strict';
  const ID='CGB10';
  const SOURCE='https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/showHistory?locale=en_US';
  const iso = day => typeof day==='string' && /^\d{4}-\d{2}-\d{2}$/.test(day) &&
    !Number.isNaN(Date.parse(day+'T00:00:00Z')) &&
    new Date(day+'T00:00:00Z').toISOString().slice(0,10)===day;

  window.openCgb10PendingDetail = function(d){
    document.getElementById('detail-drawer').innerHTML=`
      <div class="drawer-top"><span class="drawer-label">${safe(d.cat)} / 중국</span>
        <button class="drawer-close" onclick="closeDetail()">×</button></div>
      <h1 class="drawer-title">중국 국채 10년</h1>
      <p class="drawer-sub">🇨🇳 중국 · CCDC / ChinaBond 공식 데이터 연동 대기</p>
      <div class="detail-price"><strong>—</strong></div>
      <div class="empty" style="padding:24px 12px">현재 공식 시계열을 불러오지 못했습니다. 가상 금리와 차트는 표시하지 않습니다.</div>
      <div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>${safe(d.about)}</p></div>
      <div class="drawer-section"><h3>공식 출처</h3><p class="source-note">
        <a href="${SOURCE}" target="_blank" rel="noopener noreferrer">ChinaBond 공식 국채 수익률곡선 ↗</a></p></div>
      <div class="drawer-actions"><button class="primary-btn" disabled title="공식 관측치 연결 후 비교 가능">＋ 비교차트에 추가</button>
        <button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
    document.getElementById('detail-cover').classList.add('open');
    document.body.style.overflow='hidden';
  };

  async function loadChinaBond10Y(){
    try{
      const response=await window.mlOfficialFetch('data/cgb10_chinabond.json?ts='+Date.now(),{cache:'no-store'});
      if(!response.ok)throw Error('ChinaBond JSON HTTP '+response.status);
      const doc=await response.json();
      if(doc.series!=='CGB10_CN'||doc.country!=='CN'||
         doc.source_id!=='CCDC_CHINABOND_GOVERNMENT_YIELD_CURVE'||
         doc.unit!=='percent_per_annum'||
         doc.frequency!=='trading_day_observations_only'||
         typeof doc.rate_definition!=='string'||!doc.rate_definition.includes('fitted')||
         doc.source_url!==SOURCE||!Array.isArray(doc.points)||doc.points.length<1900)
        throw Error('ChinaBond 10Y source/schema/history invalid');
      let last='';
      for(const p of doc.points){
        if(!p||!iso(p.date)||p.date<=last||typeof p.value!=='number'||
           !Number.isFinite(p.value)||p.value<=0||p.value>=15)
          throw Error('ChinaBond 10Y point invalid, duplicated or unsorted');
        last=p.date;
      }
      if(doc.start_date!==doc.points[0].date||doc.as_of!==last||last<'2026-11-27')
        throw Error('ChinaBond 10Y chronology metadata invalid');
      if(typeof BY_ID==='undefined'||!BY_ID[ID])throw Error('CGB10 metric registration missing');
      const d=BY_ID[ID];
      d.series=doc.points;
      d.value=doc.points.at(-1).value;
      d.unit='%';d.digits=2;d.kind='rate';d.freq='일';
      d.real=true;d.govBond=true;d.compareRequiresOfficial=true;
      d.asOf=last;
      d.about='중국중앙국채등기결산회사(CCDC·ChinaBond)가 발표하는 중국 국채 수익률곡선에서 잔존만기 10년에 해당하는 수익률입니다. 여러 국채의 시장 정보를 이용해 산출한 만기별 평가금리로, 특정 국채 한 종목의 거래수익률이나 중앙은행 정책금리가 아닙니다.';
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
      window.MarketLensHomeOfficial?.refresh?.();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId===ID)
        openDetail(ID);
      console.info('ChinaBond official government curve 10Y',last,d.value+'%',doc.points.length);
    }catch(error){
      console.warn('ChinaBond official CGB10 unavailable; no demo fallback:',error.message||error);
    }
  }
  loadChinaBond10Y();
})();
