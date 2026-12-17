/* Market Lens V4.16 | BOJ TONA (uncollateralized O/N call rate, average).
   Official-only: no placeholder or synthetic TONA data. */
(function(){
  'use strict';
  async function loadOfficialTONA(){
    try{
      const resp=await window.mlOfficialFetch('data/tona.json?ts='+Date.now(),{cache:'no-store'});
      if(!resp.ok)throw Error('TONA JSON not deployed');
      const payload=await resp.json();
      if(payload.series!=='TONA'||payload.db!=='FM01'||payload.code!=='STRDCLUCON'||
         !Array.isArray(payload.points)||payload.points.length<500)
        throw Error('TONA metadata or history invalid');
      const dateOK=s=>typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&
        !Number.isNaN(Date.parse(s+'T00:00:00Z'));
      const points=payload.points.filter(p=>p&&dateOK(p.date)&&
        typeof p.value==='number'&&Number.isFinite(p.value)&&p.value>=-5&&p.value<=30)
        .slice().sort((a,b)=>a.date.localeCompare(b.date));
      if(points.length!==payload.points.length||points.length<500||
         payload.as_of!==points.at(-1).date||
         points.some((p,i)=>i>0&&p.date===points[i-1].date))
        throw Error('TONA observation or as_of inconsistency');
      if(points.length!==payload.points.length)throw Error('Official observation loss');
      const last=points.at(-1);
      if(!BY_ID.TONA){
        add('TONA','일본 TONA(무담보 콜금리 익일물)','금리·채권·신용시장','JP',
          last.value,'%',3,'rate',
          '일본은행이 공표하는 무담보 콜시장 익일물 거래금리 평균입니다. 실제 단기자금시장 금리이며 일본은행의 정책금리 결정값과는 구분합니다. 과거 마이너스 금리 구간을 포함합니다.','일');
        const added=D.pop();
        const idx=D.indexOf(BY_ID.BOJ);
        if(idx<0)D.push(added);else D.splice(idx+1,0,added);
        BY_ID.TONA=added;
      }
      const d=BY_ID.TONA;
      d.series=points;d.value=last.value;d.asOf=last.date;
      d.real=true;d.freq='일';d.compareRequiresOfficial=true;
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='TONA')
        openDetail('TONA');
      console.info('BOJ TONA official observations:',last.date,last.value+'%',points.length);
    }catch(err){
      console.warn('BOJ TONA not loaded; no demo quote created:',err.message||err);
    }
  }
  loadOfficialTONA();
})();
