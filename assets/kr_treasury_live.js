/* Market Lens V4.11 — KR government bond detail indicators.
    Same official data source as the KR yield curve: data/curve_kr.json.
    No extra ECOS API request, key, scheduled collector or duplicate JSON. */
(()=>{'use strict';
 const RATES=[
  ['KTB2','2Y','한국 국고채 2년','한국 국고채 2년물의 잔존만기 기준 수익률입니다. 단기 통화정책 기대와 채권시장 움직임을 살펴볼 수 있습니다.'],
  ['KTB3','3Y','한국 국고채 3년','한국 국고채 3년물의 잔존만기 기준 수익률입니다. 국내 중단기 시장금리의 대표 지표로, 회사채 금리와의 차이를 비교할 때도 활용합니다.'],
  ['KTB5','5Y','한국 국고채 5년','한국 국고채 5년물의 잔존만기 기준 수익률입니다. 중기 금리 기대와 만기별 금리 구조를 살펴볼 수 있습니다.'],
  ['KTB10','10Y','한국 국고채 10년','한국 국고채 10년물의 잔존만기 기준 수익률입니다. 장기 금리 기대와 기간 프리미엄 등의 영향을 받습니다.'],
  ['KTB30','30Y','한국 국고채 30년','한국 국고채 30년물의 잔존만기 기준 수익률입니다. 초장기 금리의 흐름을 살펴볼 수 있습니다.']
 ];
 const ALL=['1Y','2Y','3Y','5Y','10Y','20Y','30Y','50Y'];
 function verified(doc){
  if(!doc||doc.country!=='KR'||doc.series!=='KR_CURVE'||
     !Array.isArray(doc.tenors)||ALL.some(x=>!doc.tenors.includes(x))||
     !Array.isArray(doc.snapshots)||doc.snapshots.length<30)
      throw Error('한국은행 ECOS 수익률곡선 원본 형식 불일치');
  let prev='';
  for(const s of doc.snapshots){
   if(!s||typeof s.date!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(s.date)||
      s.date<=prev||!s.rates||ALL.some(t=>typeof s.rates[t]!=='number'||
      !Number.isFinite(s.rates[t])||s.rates[t]<-5||s.rates[t]>30))
       throw Error('공통 관측일, 만기별 수익률 누락 또는 중복');
   const t=Date.parse(s.date+'T00:00:00Z');
   if(!Number.isFinite(t)||new Date(t).toISOString().slice(0,10)!==s.date)
      throw Error('유효하지 않은 날짜');
   prev=s.date;
  }
  if(prev!==doc.as_of)throw Error('최신 공통 관측일 불일치');
  return doc.snapshots;
 }
  function historyFor(doc,tenor,rows){
   const fallback=rows.map(x=>({date:x.date,value:x.rates[tenor]}));
   if(!doc.tenor_history)return fallback; // legacy JSON until first successful backfill
   const entries=doc.tenor_history[tenor];
   if(!Array.isArray(entries)||entries.length<fallback.length)
     throw Error(tenor+': 만기별 과거 자료 형식 불일치');
   let previous='',points=[];
   for(const r of entries){
     if(!r||typeof r.date!=='string'||!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(r.date)||
        r.date<=previous||typeof r.value!=='number'||!Number.isFinite(r.value)||
        r.value< -5||r.value>30||
        !Number.isFinite(Date.parse(r.date+'T00:00:00Z'))||
        new Date(r.date+'T00:00:00Z').toISOString().slice(0,10)!==r.date)
        throw Error(tenor+': 공식 만기별 시계열 중복 또는 값 오류');
     points.push({date:r.date,value:r.value});previous=r.date;
   }
   if(previous<doc.as_of)throw Error(tenor+': 최신 관측일 누락');
   // The official curve and independent tenor series must agree on shared dates.
   const lookup=new Map(points.map(p=>[p.date,p.value]));
   for(const r of fallback){
     const n=lookup.get(r.date);
     if(n===undefined||Math.abs(n-r.value)>0.00001)
       throw Error(tenor+': 공식 공통 수익률곡선과 값 불일치');
   }
   return points;
  }
 async function install(){
  try{
   const resp=await window.mlOfficialFetch('data/curve_kr.json?ts='+Date.now(),{cache:'no-store'});
   if(!resp.ok)throw Error('공식 데이터 파일 HTTP '+resp.status);
   const data=await resp.json(),rows=verified(data),built=[];
   // Validate ALL 8 source tenors before changing ANY individual indicator.
   for(const [id,tenor,name,about] of RATES){
    const points=historyFor(data,tenor,rows);
    let d=BY_ID[id];
    if(!d){
      add(id,name,'금리·채권·신용시장','KR',points.at(-1).value,'%',2,'rate',about,'일');
      d=D.at(-1);BY_ID[id]=d;
    }
    d.name=name;d.about=about;d.series=points;d.value=points.at(-1).value;
    d.real=true;d.asOf=points.at(-1).date;d.freq='일';d.unit='%';d.digits=2;d.kind='rate';
    built.push(d);
   }
   // KTB3 and KTB10 ALREADY EXIST in V4.10. Reuse those entries, do not duplicate.
   let insertAt=D.findIndex(d=>d.id==='KTB3');
   if(insertAt<0)insertAt=D.findIndex(d=>d.id==='BOK')+1;
   for(let k=D.length-1;k>=0;k--){if(RATES.some(item=>item[0]===D[k].id))D.splice(k,1)}
   D.splice(insertAt,0,...built);
   updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
   const cover=document.getElementById('detail-cover');
   if(cover?.classList.contains('open')&&built.some(d=>d.id===detailId))openDetail(detailId);
   console.info('[Market Lens] 한국 국고채 5개 만기: 기존 ECOS 곡선 데이터 재사용',data.as_of);
  }catch(e){
   console.warn('[Market Lens] 한국 국고채 5개 만기 공식연동 보류. 임의의 금리를 공식값으로 변경하지 않습니다:',e);
  }
 }
 install();
})();
