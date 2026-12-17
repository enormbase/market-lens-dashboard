/* Market Lens V4.25 — PBOC overnight reverse-repo policy rate.
 * Only official dated observations, no interpolation or synthetic fallback.
 */
(()=>{
'use strict';
async function loadPBOCOvernight(){
  try{
    const response=await window.mlOfficialFetch('data/pboc_overnight.json?ts='+Date.now(),{cache:'no-store'});
    if(!response.ok)throw Error('PBOC overnight JSON HTTP '+response.status);
    const doc=await response.json();
    if(doc.series!=='PBOC_ON'||doc.country!=='CN'||
       doc.instrument!=='PBOC_overnight_reverse_repo_policy_rate'||
       doc.unit!=='percent_per_annum'||!Array.isArray(doc.points)||doc.points.length<10||
       doc.start_date!=='2026-11-02')throw Error('PBOC official source identity invalid');
    let last='';
    for(const p of doc.points){
      if(!p||typeof p.date!=='string'||!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(p.date)||
         !Number.isFinite(Date.parse(p.date+'T00:00:00Z'))||
         new Date(p.date+'T00:00:00Z').toISOString().slice(0,10)!==p.date||
         p.date<=last||!Number.isFinite(p.value)||p.value<=0||p.value>=15)
           throw Error('Invalid official PBOC observation sequence');
      last=p.date;
    }
    if(doc.points[0].date!=='2026-11-02'||doc.as_of!==last||
       !/^https:\/\/www\.pbc\.gov\.cn\//.test(doc.latest_source_url||''))
       throw Error('PBOC coverage or source URL mismatch');
    if(typeof BY_ID==='undefined'||!BY_ID.PBOC_ON)
       throw Error('PBOC_ON not registered in shared metric catalog');
    const d=BY_ID.PBOC_ON;
    d.series=doc.points;
    d.value=doc.points.at(-1).value;
    d.unit='%';d.digits=2;d.kind='rate';d.freq='일';d.real=true;
    d.asOf=last;d.compareRequiresOfficial=true;
    d.pbocOfficialAnnouncementUrl=doc.latest_source_url;
    d.about="중국 인민은행이 직접 금리를 결정하는 방식으로, 우리가 일반적으로 생각하는 중앙은행의 기준금리 역할을 수행합니다. 중앙은행이 자금의 가격(금리)을 정하고 금융기관의 자금 수요에 따라 유동성을 공급합니다. 2026년 11월 2일부터 기존 7일물 역레포를 대신하여 중국의 주요 정책금리로 활용되고 있습니다.";
    updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
    window.MarketLensHomeOfficial?.refresh?.();
    if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='PBOC_ON')openDetail('PBOC_ON');
    console.info('PBOC 익일물 공식 시계열:',d.asOf,d.value+'%',d.series.length+'건');
  }catch(err){
    console.warn('PBOC 익일물 공식 데이터 미연동 (가짜 관측값으로 대체하지 않음):',err);
    updateOfficialCoverageBanner();renderSectors();renderCompare();
  }
}
loadPBOCOvernight();
})();
