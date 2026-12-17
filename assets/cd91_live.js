/* Market Lens — official Korea CD yield (91 days), ECOS 817Y002 / D / 010502000.
   The metric is added only after verified official series loads. No synthetic placeholder. */
(function(){
  'use strict';
  async function loadOfficialCD91(){
    try {
      const response = await window.mlOfficialFetch('data/cd91.json?ts='+Date.now(),{cache:'no-store'});
      if (!response.ok) throw Error('CD91 official file is not available yet');
      const payload = await response.json();
      if (payload.series!=='CD91'||payload.table!=='817Y002'||
          payload.item!=='010502000'||!Array.isArray(payload.points)||payload.points.length<500)
        throw Error('CD91 official JSON metadata/length does not match');
      const dateOK = s => /^\d{4}-\d{2}-\d{2}$/.test(s||'') && !Number.isNaN(Date.parse(s+'T00:00:00Z'));
      const points = payload.points.filter(p=>p&&dateOK(p.date)&&Number.isFinite(p.value)&&p.value>=-1&&p.value<=50)
        .sort((a,b)=>a.date.localeCompare(b.date));
      if(points.length<500||points.at(-1).date!==payload.as_of)
        throw Error('CD91 official observation dates inconsistent');
      for(let i=1;i<points.length;i++){
        if(points[i].date===points[i-1].date) throw Error('CD91 duplicate observation date');
      }
      if(points.length!==payload.points.length)throw Error('Official observation loss');
      const last = points.at(-1);
      if(!BY_ID.CD91){
        add('CD91','한국 CD금리 91일','금리·채권·신용시장','KR',last.value,'%',2,'rate',
          '만기 약 91일인 양도성예금증서(CD)의 대표 시장수익률입니다. 은행의 단기 자금조달 여건을 파악할 때 참고합니다. 한국은행 기준금리와는 다른 시장금리입니다.','일');
        BY_ID.CD91=D.at(-1);
      }
      const d=BY_ID.CD91;
      d.series=points;
      d.value=last.value;
      d.freq='일';
      d.real=true;
      d.asOf=last.date;
      updateOfficialCoverageBanner();
      renderHome();renderSectors();renderCompare();
      if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='CD91')openDetail('CD91');
      console.info('한국 CD금리 91일 ECOS 공식 관측치 연동:',last.date,last.value+'%',points.length+'건');
    } catch(err){
      // Fail closed: without verified official data, do not show an invented CD quote.
      console.warn('CD 91일 공식 ECOS 시계열 연동 대기:',err.message||err);
    }
  }
  loadOfficialCD91();
})();
