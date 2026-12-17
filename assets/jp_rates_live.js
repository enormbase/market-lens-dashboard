/* Market Lens V4.18: Japanese BOJ policy rate and 2Y/5Y/10Y/30Y JGB series.
 * JGB: uses EXISTING curve_jp.json (Japan MoF), no duplicate collection.
 * BOJ target: BIS policy rate D.JP (reported by Bank of Japan), distinct from TONA.
 * If invalid/unavailable, the demo entries remain labeled as DEMO, not official. */
(()=>{'use strict';
  const dateOK = s => typeof s==='string' && /^\d{4}-\d{2}-\d{2}$/.test(s)
    && !Number.isNaN(Date.parse(s+'T00:00:00Z'));
  const refresh = ids => {
    updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
    if(document.getElementById('detail-cover')?.classList.contains('open') && ids.includes(detailId))
      openDetail(detailId);
  };
  async function loadJGB(){
    try{
      const res=await window.mlOfficialFetch('data/curve_jp.json?ts='+Date.now(),{cache:'no-store'});
      if(!res.ok)throw Error('MOF curve_jp.json not available');
      const doc=await res.json();
      if(doc.series!=='JP_CURVE'||doc.country!=='JP'||
         !Array.isArray(doc.tenors)||!['2Y','5Y','10Y','30Y'].every(t=>doc.tenors.includes(t))||
         !Array.isArray(doc.snapshots)||doc.snapshots.length<200)
        throw Error('Japan MoF yield curve metadata/length mismatch');
      let previous='';
      for(const x of doc.snapshots){
        if(!x||!dateOK(x.date)||x.date<=previous||!x.rates||
           !['2Y','5Y','10Y','30Y'].every(t=>typeof x.rates[t]==='number'&&Number.isFinite(x.rates[t])&&
                                     x.rates[t]>=-5&&x.rates[t]<=30))
          throw Error('Japan 2Y/5Y/10Y/30Y JGB data missing, duplicated or invalid');
        previous=x.date;
      }
      if(doc.as_of!==previous)throw Error('Japan MoF latest as_of mismatch');
      const ptsLast=tenor=>doc.snapshots[doc.snapshots.length-1].rates[tenor];
      for(const [id,tenor,desc] of [
        ['JGB2','2Y','일본 재무성이 발표하는 잔존만기 2년 국채의 고정만기 수익률입니다. BOJ 정책경로에 대한 단기 시장 기대를 살펴봅니다.'],
        ['JGB5','5Y','일본 재무성이 발표하는 잔존만기 5년 국채의 고정만기 수익률입니다. 중기 금리 전망과 국채 수급을 분석할 때 참고합니다.'],
        ['JGB10','10Y','일본 재무성이 발표하는 잔존만기 10년 국채의 고정만기 수익률입니다. 시장금리이며 정책금리나 채권 보유 수익률과는 구분됩니다.'],
        ['JGB30','30Y','일본 재무성이 발표하는 잔존만기 30년 국채의 고정만기 수익률입니다. 초장기 금리·기간 프리미엄과 채권 수급을 살펴봅니다.']
      ]){
        let d=BY_ID[id];
        // JGB2/JGB5 were not in the original demo catalog. Register ONLY with
        // validated MoF observations: never invent or display a sample quote.
        if(!d && (id==='JGB2'||id==='JGB5')){
          add(id, '일본 국채 '+(id==='JGB2'?'2년':'5년'), '금리·채권·신용시장',
              'JP', ptsLast(tenor), '%', 2, 'rate', desc, '일');
          d=D[D.length-1];BY_ID[id]=d;
          // Keep the Japanese bond display in increasing maturity order.
          const at=D.findIndex(x=>x.id==='JGB10');
          if(at>=0){D.pop();D.splice(at,0,d);}
        }
        if(!d)throw Error('Missing registered ID '+id);
        const pts=doc.snapshots.map(x=>({date:x.date,value:x.rates[tenor]}));
        d.series=pts;d.value=pts.at(-1).value;d.real=true;d.freq='일';
        d.asOf=doc.as_of;d.unit='%';d.kind='rate';d.digits=2;
        d.govBond=true;d.compareRequiresOfficial=true;d.about=desc;
      }
      refresh(['JGB2','JGB5','JGB10','JGB30']);
      console.info('Official Japan MoF JGB2/JGB5/JGB10/JGB30:',doc.as_of);
    }catch(e){console.warn('Japan MoF 2Y/5Y/10Y/30Y yields not connected:',e.message||e);}
  }
  async function loadBOJ(){
    try{
      const res=await window.mlOfficialFetch('data/boj_policy.json?ts='+Date.now(),{cache:'no-store'});
      if(!res.ok)throw Error('BIS Japan BOJ_POLICY JSON not deployed');
      const doc=await res.json();
      if(doc.series!=='BOJ_POLICY'||!Array.isArray(doc.points)||doc.points.length<200)
        throw Error('BOJ policy dataset metadata or length invalid');
      let prior='';
      for(const p of doc.points){
        if(!p||!dateOK(p.date)||p.date<=prior||typeof p.value!=='number'||
           !Number.isFinite(p.value)||p.value < -5||p.value>30)
          throw Error('BOJ policy rate date/value validation failed');
        prior=p.date;
      }
      if(doc.as_of!==prior)throw Error('BOJ policy latest observation does not match as_of');
      const d=BY_ID.BOJ;if(!d)throw Error('Missing registered BOJ indicator');
      d.series=doc.points;d.value=doc.points.at(-1).value;d.real=true;
      d.asOf=doc.as_of;d.freq='일';d.unit='%';d.kind='rate';d.digits=2;
      // Reuse unified interest-rate comparison card; this is NOT a government bond.
      d.govBond=true;d.compareRequiresOfficial=true;
      d.about='일본은행이 결정하는 단기 정책금리입니다. BIS WS_CBPOL 일별 시계열은 일본은행이 보고한 정책금리 자료를 제공합니다. 실거래금리 TONA와 구분하며, 최근 통화정책회의의 동결·인상·인하는 별도 공식 회의 발표로 확인해야 합니다. BIS 관측일은 회의 발표일과 다를 수 있습니다.';
      refresh(['BOJ']);
      console.info('Official BOJ policy series via BIS:',doc.as_of,d.value+'%');
    }catch(e){console.warn('BOJ official policy-rate series unavailable:',e.message||e);}
  }
  // Old demo fields never qualify for official-only comparison.
  ['BOJ','JGB2','JGB5','JGB10','JGB30'].forEach(id=>{if(BY_ID[id])BY_ID[id].compareRequiresOfficial=true;});
  loadJGB();loadBOJ();
})();
