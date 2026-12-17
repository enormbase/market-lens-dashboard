/* Market Lens V4.26: China 1Y / 5Y+ LPR, dated monthly observations only.
   Bank of China table, with individually checked CFETS announcement anchors.
   Never substitutes illustrative observations when JSON fails. */
(()=>{
'use strict';
const BOC='https://www.boc.cn/fimarkets/lilv/fd32/201310/t20131031_2591219.html';
const CFETS='https://www.chinamoney.com.cn/chinese/bklpr/';
const IDS=['LPR1','LPR5'];
const iso=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&
  !Number.isNaN(Date.parse(v+'T00:00:00Z'))&&
  new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
const ready=d=>d?.real===true&&Array.isArray(d.series)&&d.series.length>=2&&
  d.series.at(-1)?.date===d.asOf&&Number.isFinite(d.value);
const bpFmt=v=>(v>0?'+':'')+v.toFixed(1)+'bp';
const direction=v=>v>0.00001?'인상':v< -0.00001?'인하':'변화 없음';
const tone=v=>v>0.00001?'price-up':v< -0.00001?'price-down':'price-flat';
const fmt=v=>Number(v).toLocaleString('ko-KR',{minimumFractionDigits:2,maximumFractionDigits:2});
const esc=v=>safe(String(v??''));
function changeSinceLastUpdate(d){
  const rows=d.series;
  return Math.round((rows.at(-1).value-rows.at(-2).value)*1000)/10;
}
window.lprCnListStatus=d=>{
  if(!ready(d))return {c:'price-flat',text:'공식 연동 대기'};
  const bp=changeSinceLastUpdate(d);
  return {c:tone(bp),text:bpFmt(bp),
    note:'직전 월별 발표 '+d.series.at(-2).date+' 대비 '+direction(bp)+' · 회의 결정이 아닌 LPR 공시금리의 변화'};
};
window.lprCnSparkSVG=d=>{
  if(!ready(d))return '<span style="font-size:10px;color:#94a3b8">LPR 연동 대기</span>';
  const p=d.series.slice(-45),lo=Math.min(...p.map(x=>x.value)),hi=Math.max(...p.map(x=>x.value));
  const pad=hi-lo||0.4, y=v=>38-(v-(lo-pad*.25))/((hi-lo)+pad*.5)*36;
  const x=i=>2+126*i/Math.max(1,p.length-1);
  let path=`M${x(0).toFixed(2)} ${y(p[0].value).toFixed(2)}`;
  for(let i=1;i<p.length;i++)path+=` H${x(i).toFixed(2)} V${y(p[i].value).toFixed(2)}`;
  return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" role="img" aria-label="중국 LPR 공식 월별 발표값"><path d="${path}" stroke="#1766df" fill="none" stroke-width="2.3" stroke-linejoin="round"/></svg>`;
};
window.openChinaLprDetail=d=>{
  const connected=ready(d), rows=connected?d.series:[];
  const last=connected?rows.at(-1):null, prev=connected?rows.at(-2):null;
  const bp=connected?changeSinceLastUpdate(d):0;
  let lastChange=null;
  if(connected)for(let i=rows.length-1;i>0;i--){
    if(Math.abs(rows[i].value-rows[i-1].value)>1e-8){
      lastChange={date:rows[i].date,before:rows[i-1].value,after:rows[i].value};break;
    }
  }
  const delta=lastChange?(lastChange.after-lastChange.before)*100:0;
  const verified=connected?d.lprCfetsVerifiedDates:[];
  const checked=verified?.length?verified.map(esc).join(', '):'확인된 별도 공고 없음';
  const periodLabel=detailPeriod==='ALL'?'전체':detailPeriod;
  document.getElementById('detail-drawer').innerHTML=`
    <div class="drawer-top"><span class="drawer-label">${esc(d.cat)} / 중국</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
    <h1 class="drawer-title">${esc(d.name)}</h1>
    <p class="drawer-sub">🇨🇳 중국 · 중국외환거래센터(CFETS) LPR · ${connected?'발표일 '+esc(d.asOf):'공식 데이터 연동 대기'}</p>
    <div class="detail-price" style="margin-bottom:18px"><strong>${connected?fmt(d.value)+' <span style="font-size:15px;color:#8393aa">%</span>':'—'}</strong></div>
    <div class="fed-policy-events">
      <div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 최근 월별 발표값 변동</span><span class="fed-event-date">${connected?esc(last.date):'공식 자료 대기'}</span></div>
        <div class="fed-event-main"><strong>${connected?'금리 '+direction(bp):'공식 연동 대기'}</strong>
          <span class="fed-event-delta ${connected?tone(bp):'price-flat'}">${connected?bpFmt(bp):'—'}</span></div>
        <p class="fed-event-desc">${connected?`${esc(prev.date)} ${fmt(prev.value)}% → ${esc(last.date)} ${fmt(last.value)}%. 각 발표일의 실제 LPR 값만 비교합니다. 이는 인민은행 정책위원회의 동결·인상·인하 의결이 아닙니다.`:'실제 월별 데이터 확인 전에는 가상 금리나 차트를 표시하지 않습니다.'}</p>
      </div>
      <div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막 실제 LPR 변경</span><span class="fed-event-date">${lastChange?esc(lastChange.date):connected?'확보된 기록 시작: '+esc(rows[0].date):'미확인'}</span></div>
        <div class="fed-event-main"><strong>${lastChange?'금리 '+direction(delta):connected?'확보 기간 내 변경 없음':'공식 연동 대기'}</strong>
          <span class="fed-event-delta ${lastChange?tone(delta):'price-flat'}">${lastChange?bpFmt(Math.round(delta*10)/10):'—'}</span></div>
        <p class="fed-event-desc">${lastChange?`${fmt(lastChange.before)}% → ${fmt(lastChange.after)}% · 월별 발표 관측값을 기준으로 추적했습니다.`:connected?'실제 확보한 기록 안에서만 변경 이력을 판단합니다.':'공식 자료 연결을 확인하는 중입니다.'}</p>
      </div>
    </div>
    <div class="fed-asof"><span>③ 최신 확인된 월별 발표일</span><b>${connected?esc(d.asOf):'연동 대기'}</b></div>
    <div class="detail-chart"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:5px 12px 7px"><b>${esc(d.name)} ${esc(periodLabel)} 추이</b><span style="font-size:11px;color:#9cabbc">${connected?'실제 월별 발표값 · 결측일 보간 없음':'공식 연동 대기'}</span></div>
      ${detailPeriodButtons()}<div id="detail-plot" class="chart-shell"></div></div>
    <div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>${esc(d.about)}</p></div>
    <div class="drawer-section"><h3>관측일과 금리 해석</h3><p>2019년 8월 개편 이후의 월별 발표값만 연결합니다. 매일 같은 금리를 기입하거나 휴일을 채우지 않습니다. 직전 관측값 대비 bp 변화는 LPR 고시금리 변화이며, 통화정책위원회 회의 결과나 투자수익률이 아닙니다.</p></div>
    <div class="drawer-section"><h3>원자료·교차검증</h3><p class="source-note">중국외환거래센터(CFETS)의 LPR을 중국은행(Bank of China)이 게시한 월별 이력에서 수집했습니다. 최신 수집 발표일: ${connected?esc(d.asOf):'미확인'}.<br>
      개별 CFETS 공고 원문과 별도 교차검증한 날짜: ${checked}. 그 외 월은 중국은행 게시 기록을 기준으로 제공하며, 새 발표월의 CFETS 원문은 자동 개별 검증하지 않습니다.<br>
      <a href="${BOC}" target="_blank" rel="noopener noreferrer">중국은행 LPR 과거 데이터 ↗</a> · <a href="${CFETS}" target="_blank" rel="noopener noreferrer">CFETS LPR 공식 안내 ↗</a></p></div>
    <div class="drawer-actions"><button class="primary-btn" onclick="addDetailToCompare('${esc(d.id)}')" ${connected?'':'disabled title="공식 연동 후 비교 가능"'}>＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
  document.getElementById('detail-cover').classList.add('open');
  document.body.style.overflow='hidden';
  if(connected){
    const aligned=getAligned([d.id],DETAIL_DAYS[detailPeriod]);
    drawChart(document.getElementById('detail-plot'),[d.id],aligned,'raw',290,true);
  }else{
    document.getElementById('detail-plot').innerHTML='<div class="empty" style="padding:30px 12px">공식 자료 미연동 · 가상의 관측값을 표시하지 않습니다.</div>';
  }
};
async function loadChinaLpr(){
  try{
    const response=await window.mlOfficialFetch('data/lpr_cn.json?ts='+Date.now(),{cache:'no-store'});
    if(!response.ok)throw Error('LPR JSON HTTP '+response.status);
    const doc=await response.json();
    if(doc.series!=='LPR_CN'||doc.country!=='CN'||doc.unit!=='percent_per_annum'||
       doc.frequency!=='monthly_announcement_only'||doc.start_date!=='2019-08-20'||
       doc.source_url!==BOC||!Array.isArray(doc.points)||doc.points.length<88)
      throw Error('LPR source/schema mismatch');
    let previous='',prevMonth=-1;
    for(const row of doc.points){
      if(!row||!iso(row.date)||row.date<=previous||
         !Number.isFinite(row.lpr_1y)||!Number.isFinite(row.lpr_5y_plus)||
         row.lpr_1y<=0||row.lpr_1y>=15||row.lpr_5y_plus<=0||row.lpr_5y_plus>=15)
        throw Error('Invalid LPR observation');
      const month=Number(row.date.slice(0,4))*12+Number(row.date.slice(5,7));
      if(prevMonth>=0&&month!==prevMonth+1)throw Error('Missing/duplicate LPR month');
      previous=row.date;prevMonth=month;
    }
    if(doc.points[0].date!=='2019-08-20'||doc.as_of!==previous)
      throw Error('LPR range mismatch');
    if(typeof BY_ID==='undefined'||IDS.some(id=>!BY_ID[id]))
      throw Error('LPR IDs not registered in shared catalog');
    const verified=Object.keys(doc.cfets_verified_announcements||{}).filter(iso).sort();
    if(!verified.includes('2026-09-20')||!verified.includes('2026-11-20'))
      throw Error('LPR CFETS checks missing from metadata');
    for(const [id,key] of [['LPR1','lpr_1y'],['LPR5','lpr_5y_plus']]){
      const d=BY_ID[id];
      d.series=doc.points.map(p=>({date:p.date,value:p[key]}));
      d.value=d.series.at(-1).value;
      d.unit='%';d.digits=2;d.kind='rate';d.freq='월';d.real=true;
      d.asOf=previous;d.compareRequiresOfficial=true;
      d.lprCfetsVerifiedDates=verified;
      d.about=id==='LPR1'
        ? "중국 LPR(대출우대금리)은 주요 은행 20곳이 제시한 금리를 종합해 매월 발표하는 대출금리 산정 기준입니다. 1년물은 주로 기업대출 등 일반 대출의 금리 산정에 활용됩니다. 인민은행이 직접 정하는 정책금리나 국채의 시장수익률과는 다릅니다."
        : "중국 LPR(대출우대금리)은 주요 은행 20곳이 제시한 금리를 종합해 매월 발표하는 대출금리 산정 기준입니다. 5년 이상은 주택담보대출 등 장기대출의 금리 산정에 활용됩니다. 인민은행이 직접 정하는 정책금리나 국채의 시장수익률과는 다릅니다.";
    }
    updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
    window.MarketLensHomeOfficial?.refresh?.();
    if(document.getElementById('detail-cover')?.classList.contains('open')&&IDS.includes(detailId))openDetail(detailId);
    console.info('중국 LPR 공식 월별 관측값:',previous,doc.points.length+'개월',BY_ID.LPR1.value,BY_ID.LPR5.value);
  }catch(error){
    console.warn('중국 LPR 공식 데이터 연동 실패; 시연값으로 대체하지 않습니다:',error);
    updateOfficialCoverageBanner();renderSectors();renderCompare();
  }
}
loadChinaLpr();
})();
