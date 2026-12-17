/* Market Lens V4.24.4 — ECB €STR (EST.B.EU000A2X2A25.WT).
   Only published trade-day observations: no demo or 2019 backfill. */
(() => {
  'use strict';
  async function loadESTR(){
    try{
      const res=await window.mlOfficialFetch('data/estr.json?ts='+Date.now(),{cache:'no-store'});
      if(!res.ok)throw Error('ECB €STR official file unavailable');
      const j=await res.json();
      if(j.series!=='ESTR'||j.country!=='EA'||j.series_key!=='EST.B.EU000A2X2A25.WT'||
          !Array.isArray(j.points)||j.points.length<500)throw Error('Unexpected €STR metadata');
      const points=j.points;
      const validDay=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&
        !Number.isNaN(Date.parse(s+'T00:00:00Z'));
      if(points[0].date!=='2019-10-01'||j.as_of!==points.at(-1).date||
         points.some((p,i)=>!p||!validDay(p.date)||
           !Number.isFinite(p.value)||p.value < -10||p.value>25||
           (i>0&&p.date<=points[i-1].date)))throw Error('Invalid €STR observations');
      const last=points.at(-1);
      if(!BY_ID.ESTR){
        add('ESTR','유로존 €STR(무담보 익일물)','금리·채권·신용시장','EA',
          last.value,'%',3,'rate',
          'ECB가 유로존 은행의 도매 무담보 익일물 차입거래를 바탕으로 공표하는 €STR입니다. 발표는 보통 다음 유럽 영업일이며, 화면 날짜는 실제 거래 기준일입니다. ECB 예금금리(정책금리)와 구분해 확인하세요.','일');
        const created=D.pop();const i=D.indexOf(BY_ID.ECB);
        if(i<0)D.push(created);else D.splice(i+1,0,created);
        BY_ID.ESTR=created;
      }
      const d=BY_ID.ESTR;
      d.series=points;d.value=last.value;d.real=true;d.freq='일';d.asOf=last.date;
      d.digits=3;d.compareRequiresOfficial=true;
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
      if(window.MarketLensHomeOfficial?.refresh)window.MarketLensHomeOfficial.refresh();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='ESTR')openDetail('ESTR');
      console.info('ECB €STR official observations:',d.asOf,d.value+'%',points.length);
    }catch(e){console.warn('ECB €STR not connected; no synthetic fallback:',e.message||e);}
  }
  loadESTR();
})();
