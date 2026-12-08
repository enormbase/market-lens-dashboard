/* Market Lens V4.24.5 — official Deutsche Bundesbank current 10-year Bund yield.
   Existing BUND10 registration is reused; fake demo data never becomes official. */
(()=>{
  'use strict';
  async function loadBund10(){
    try{
      const response=await fetch('data/bund10.json?ts='+Date.now(),{cache:'no-store'});
      if(!response.ok)throw Error('Bundesbank verified JSON HTTP '+response.status);
      const doc=await response.json();
      if(doc.series!=='BUND10'||doc.country!=='DE'||
         doc.series_key!=='BBSSY.D.REN.EUR.A630.000000WT1010.A'||
         doc.unit!=='percent_per_annum'||!Array.isArray(doc.points)||doc.points.length<1200)
        throw Error('Bundesbank source identity or history invalid');
      let last='';
      for(const p of doc.points){
        if(!p||typeof p.date!=='string'||!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(p.date)||
            !Number.isFinite(Date.parse(p.date+'T00:00:00Z'))||
            new Date(p.date+'T00:00:00Z').toISOString().slice(0,10)!==p.date||
            p.date<=last||!Number.isFinite(p.value)||p.value< -15||p.value>25)
          throw Error('Bundesbank observations unordered, missing or invalid');
        last=p.date;
      }
      if(doc.points[0].date>'2018-01-01'||doc.as_of!==last)
        throw Error('Bundesbank as-of or long history mismatch');
      if(typeof BY_ID==='undefined'||!BY_ID.BUND10)throw Error('Existing BUND10 registration not found');
      const d=BY_ID.BUND10;
      // No extra metric registered: D and BY_ID remain the single registry.
      d.region='EA';d.name='독일 국채 10년';
      d.about='독일 연방은행(Bundesbank)의 현재 10년 만기 독일 연방채(Bund) 일별 수익률입니다. 기준채권 교체 시 수익률 변화에 주의하세요. 잔존만기 정확히 10년으로 계산한 모형수익률과 구분됩니다.';
      d.series=doc.points;d.value=doc.points.at(-1).value;
      d.unit='%';d.kind='rate';d.digits=2;d.freq='일';d.real=true;d.govBond=true;
      d.asOf=last;d.compareRequiresOfficial=true;
      if(typeof LIST_CHANGE_OVERRIDES!=='undefined')LIST_CHANGE_OVERRIDES.BUND10='pct';
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
      window.MarketLensHomeOfficial?.refresh?.();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='BUND10')openDetail('BUND10');
      console.info('Bundesbank official 10Y Bund:',last,d.value+'%',doc.points.length);
    }catch(error){
      console.warn('Official German 10Y Bund not connected; retaining clearly labeled demonstration state:',error.message||error);
    }
  }
  loadBund10();
})();
