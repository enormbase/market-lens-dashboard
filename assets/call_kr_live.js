/* Market Lens — official Korea overnight call money rate, ECOS 817Y002 / D / 010101000.
   The metric is added only after verified official series loads. No synthetic placeholder. */
(function(){
  'use strict';
  async function loadOfficialCALL_KR(){
    try {
      const response = await window.mlOfficialFetch('data/call_kr.json?ts='+Date.now(),{cache:'no-store'});
      if (!response.ok) throw Error('CALL_KR official file is not available yet');
      const payload = await response.json();
      if (payload.series!=='CALL_KR'||payload.table!=='817Y002'||
          payload.item!=='010101000'||!Array.isArray(payload.points)||payload.points.length<500)
        throw Error('CALL_KR official JSON metadata/length does not match');
      const dateOK = s => /^\d{4}-\d{2}-\d{2}$/.test(s||'') && !Number.isNaN(Date.parse(s+'T00:00:00Z'));
      const points = payload.points.filter(p=>p&&dateOK(p.date)&&Number.isFinite(p.value)&&p.value>=-1&&p.value<=50)
        .sort((a,b)=>a.date.localeCompare(b.date));
      if(points.length<500||points.at(-1).date!==payload.as_of)
        throw Error('CALL_KR official observation dates inconsistent');
      for(let i=1;i<points.length;i++){
        if(points[i].date===points[i-1].date) throw Error('CALL_KR duplicate observation date');
      }
      if(points.length!==payload.points.length)throw Error('Official observation loss');
      const last = points.at(-1);
      if(!BY_ID.CALL_KR){
        add('CALL_KR','한국 콜금리(익일물)','금리·채권·신용시장','KR',last.value,'%',2,'rate',
          '금융기관 사이에서 하루 동안 빌리고 갚는 초단기 자금의 금리입니다. 한국은행 기준금리의 단기자금시장 전달을 살펴보는 시장금리입니다. 한국은행 콜금리(익일물) 중개회사거래 기준입니다.','일');
        BY_ID.CALL_KR=D.at(-1);
      }
      const d=BY_ID.CALL_KR;
      d.series=points;
      d.value=last.value;
      d.freq='일';
      d.real=true;
      d.asOf=last.date;
      updateOfficialCoverageBanner();
      renderHome();renderSectors();renderCompare();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='CALL_KR')openDetail('CALL_KR');
      console.info('한국 콜금리(익일물) ECOS 공식 관측치 연동:',last.date,last.value+'%',points.length+'건');
    } catch(err){
      // Fail closed: without verified official data, do not show an invented CD quote.
      console.warn('CD 91일 공식 ECOS 시계열 연동 대기:',err.message||err);
    }
  }
  loadOfficialCALL_KR();
})();
