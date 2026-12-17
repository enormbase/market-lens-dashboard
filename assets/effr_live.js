/* Market Lens V4.15 — NY Fed official EFFR, unsecured overnight federal funds.
   Register only on validated official data; never create a demo EFFR series. */
(function(){
  'use strict';
  async function loadOfficialEFFR(){
    try {
      const response = await window.mlOfficialFetch('data/effr.json?ts='+Date.now(), {cache:'no-store'});
      if(!response.ok) throw Error('EFFR official JSON not yet deployed');
      const payload = await response.json();
      if(payload.series!=='EFFR' || !Array.isArray(payload.points) || payload.points.length<500)
        throw Error('EFFR series metadata/length invalid');
      const dateOK = s => typeof s==='string' && /^\d{4}-\d{2}-\d{2}$/.test(s)
        && !Number.isNaN(Date.parse(s+'T00:00:00Z'));
      const points = payload.points.filter(p => p && dateOK(p.date) &&
        typeof p.value==='number' && Number.isFinite(p.value) && p.value>=0 && p.value<=25)
        .slice().sort((a,b)=>a.date.localeCompare(b.date));
      if(points.length<500 || payload.as_of!==points.at(-1).date ||
         points.some((p,i)=>i>0 && p.date===points[i-1].date))
        throw Error('EFFR observations invalid, duplicate or as_of mismatch');
      if(points.length!==payload.points.length)throw Error('Official observation loss');
      const last=points.at(-1);
      if(!BY_ID.EFFR){
        add('EFFR','미국 EFFR(실효연방기금금리)','금리·채권·신용시장','US',
          last.value,'%',2,'rate',
          '뉴욕연방준비은행이 발표하는 미국 연방기금시장의 무담보 익일물 실효금리입니다. FR 2420 보고 거래의 거래량 가중 중앙값이며, FOMC의 정책금리 목표범위 및 담보부 SOFR와 구분해서 살펴봅니다.','일');
        const created=D.pop();
        const sofrIndex=D.indexOf(BY_ID.SOFR);
        if(sofrIndex<0) D.push(created); else D.splice(sofrIndex+1,0,created);
        BY_ID.EFFR=created;
      }
      const d=BY_ID.EFFR;
      d.series=points;d.value=last.value;d.freq='일';d.real=true;d.asOf=last.date;
      d.compareRequiresOfficial=true;
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
      if(document.getElementById('detail-cover')?.classList.contains('open') && detailId==='EFFR')
        openDetail('EFFR');
      console.info('NY Fed EFFR official observations:',d.asOf,d.value+'%',points.length);
    } catch(err){
      // Do not create a synthetic rate, and leave the previous dashboard intact.
      console.warn('EFFR official series unavailable; no demo quote displayed:',err.message||err);
    }
  }
  loadOfficialEFFR();
})();
