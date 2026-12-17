/* Market Lens V4.31: official historical 7-day repo. No simulated observations. */
(()=>{
'use strict';
const ID='PBOC',INDEX='https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/index.html';
const trusted=v=>typeof v==='string'&&/^https:\/\/www\.pbc\.gov\.cn\/zhengcehuobisi\/125207\/125213\/125431\/125475\/\d+\/index\.html$/.test(v);
const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const s=v=>safe(v),fmt=n=>number(n,2);
const link=(u,label)=>`<a class="fed-event-link" href="${s(trusted(u)?u:INDEX)}" target="_blank" rel="noopener noreferrer">${s(label)} ↗</a>`;
function validate(doc){
  if(doc?.schema!==1||doc.series!==ID||doc.country!=='CN'||doc.instrument!=='PBOC_7day_reverse_repo_historical_rate'||doc.unit!=='percent_per_annum'||doc.reform_date!=='2026-11-02'||doc.start_date!=='2015-01-22'||doc.as_of!=='2026-10-30'||doc.points?.length!==2137||!Array.isArray(doc.post_reform_volume_only))throw Error('PBOC archive identity/coverage invalid');
  let last='';for(const p of doc.points){if(!day(p.date)||p.date<=last||p.date>=doc.reform_date||!Number.isFinite(p.value)||p.value<=0||p.value>=15||!Number.isFinite(p.volume_100m_cny)||p.volume_100m_cny<=0||!trusted(p.source_url))throw Error('invalid historical observation');last=p.date;}
  if(doc.points[0].date!==doc.start_date||last!==doc.as_of||doc.latest_source_url!==doc.points.at(-1).source_url)throw Error('PBOC endpoints differ');
  const checked=doc.latest_checked_notice;if(!day(checked?.publication_date)||checked.publication_date<doc.archive_latest_notice_date||!trusted(checked.source_url))throw Error('invalid latest checked notice');
  for(const row of doc.post_reform_volume_only){if(!day(row.publication_date)||row.publication_date<doc.reform_date||row.publication_date>checked.publication_date||!Number.isFinite(row.volume_100m_cny)||row.volume_100m_cny<=0||!trusted(row.source_url)||'value' in row||'rate' in row)throw Error('invalid post-reform amount');}
  return doc;
}
window.openPboc7dayDetail=function(d){
  const ready=d?.real===true&&d.series?.length===2137,rows=ready?d.series:[],last=rows.at(-1),prev=rows.at(-2),doc=d.pboc7day;
  let change=null;for(let i=rows.length-1;i>0;i--){if(rows[i].value!==rows[i-1].value){change={date:rows[i].date,before:rows[i-1].value,after:rows[i].value};break;}}
  const bp=n=>(n>0?'+':'')+number(n,1)+'bp';
  const delta=ready?(last.value-prev.value)*100:0;
  const volume=ready?doc.post_reform_volume_only.at(-1):null;
  document.getElementById('detail-drawer').innerHTML=`
    <div class="drawer-top"><span class="drawer-label">${s(d.cat)} / 중국</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
    <h1 class="drawer-title">중국 인민은행 7일물 역레포</h1>
    <p class="drawer-sub">🇨🇳 중국 · 과거 주요 정책금리 · 2026.11.02 운영체계 변경</p>
    <div class="detail-price" style="margin-bottom:18px"><strong>${ready?fmt(last.value)+' <span style="font-size:15px;color:#8393aa">%</span>':'공식 자료 확인 중'}</strong></div>
    <div class="fed-policy-events">
      <div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">① 마지막 과거 금리 관측</span><span class="fed-event-date">${ready?s(last.date):'확인 중'}</span></div><div class="fed-event-main"><strong>${ready?'과거 관측 금리 '+fmt(last.value)+'%':'공식 연동 대기'}</strong><span class="fed-event-delta price-flat">${ready?bp(delta):'—'}</span></div><p class="fed-event-desc">${ready?'직전 실제 관측 '+s(prev.date)+' 대비 '+fmt(prev.value)+'% → '+fmt(last.value)+'% ('+fmt((last.value/prev.value-1)*100)+'%) · 현재 정책금리 또는 회의 결정이 아닙니다.':'공식 관측값 없이 시연 금리를 표시하지 않습니다.'}</p>${ready?link(last.source_url,'마지막 금리 관측 공고'):link(INDEX,'공식 공고 목록')}</div>
      <div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막 실제 금리 변경</span><span class="fed-event-date">${change?s(change.date):'확인 중'}</span></div><div class="fed-event-main"><strong>${change?fmt(change.before)+'% → '+fmt(change.after)+'%':'—'}</strong><span class="fed-event-delta ${change&&change.after<change.before?'price-down':'price-flat'}">${change?bp((change.after-change.before)*100):'—'}</span></div><p class="fed-event-desc">실제 관측 금리의 변화입니다. 2026년 11월 2일 이후 금리와 연결하지 않습니다.</p></div>
    </div>
    <div class="fed-asof"><span>③ 마지막 공식 금리 관측일</span><b>${ready?s(d.asOf):'확인 중'}</b></div>
    <div class="detail-chart"><div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:5px 12px 7px"><b>7일물 과거 금리 ${s(detailPeriod)} 추이</b><span style="font-size:11px;color:#9cabbc">${ready?'실제 관측값 · 결측일 생성 없음':'공식 연동 대기'}</span></div>${detailPeriodButtons()}<div id="detail-plot" class="chart-shell"></div></div>
    <div class="drawer-section"><h3>④ 운영체계 변경 이후 공고</h3><p>7일물 역레포는 현재 주요 정책금리가 아닙니다. 공표된 운영 규모를 금리로 환산하지 않습니다.</p>${volume?`<div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">최근 확인된 7일물 운영량 공고 (금리 미공표)</span><span class="fed-event-date">${s(volume.publication_date)}</span></div><div class="fed-event-main"><strong>${number(volume.volume_100m_cny,0)}억 위안</strong></div>${link(volume.source_url,'운영량 공고 원문')}</div>`:''}</div>
    <div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>${s(d.about)}</p><p>과거 관측 이력에는 입찰 낙찰금리와 고정 운영금리가 모두 포함됩니다. 2024년 7월 22일부터 고정금리·수량입찰 방식으로 변경되었으며, 2026년 11월 2일 새로운 운영체계 이후 금리 시계열은 분리합니다.</p><button class="secondary-btn" onclick="openDetail('PBOC_ON')">현행 익일물 정책금리 보기</button></div>
    <div class="drawer-section"><h3>공식 데이터 출처</h3><p class="source-note">${ready?'확보 기간 '+s(doc.start_date)+' ~ '+s(doc.as_of)+' · 실제 관측 '+rows.length.toLocaleString('ko-KR')+'개 · 마지막 확인한 공식 공고 '+s(doc.latest_checked_notice.publication_date)+' (금리 관측일과 구분)':'공식 자료 확인 중'}</p>${ready?link(doc.latest_checked_notice.source_url,'마지막 확인 공고')+' · ':''}${link(INDEX,'공식 공고 전체 목록')}<p>${ready&&typeof window.mlRefreshBadge==='function'?window.mlRefreshBadge(d):''}</p></div>
    <div class="drawer-actions"><button class="primary-btn" onclick="addDetailToCompare('PBOC')" ${ready?'':'disabled'}>＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
  document.getElementById('detail-cover').classList.add('open');document.body.style.overflow='hidden';
  if(ready)drawChart(document.getElementById('detail-plot'),[ID],getAligned([ID],DETAIL_DAYS[detailPeriod]),'raw',290,true);
  else document.getElementById('detail-plot').innerHTML='<div class="empty">실제 공식 시계열 연결 전에는 가상 차트를 표시하지 않습니다.</div>';
};
async function load(){
 try{const response=await window.mlOfficialFetch('data/pboc_7day.json?ts='+Date.now(),{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);const doc=validate(await response.json()),d=BY_ID[ID];
 Object.assign(d,{series:doc.points,value:doc.points.at(-1).value,real:true,asOf:doc.as_of,pboc7day:doc,compareRequiresOfficial:true});
 updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();window.MarketLensHomeOfficial?.refresh?.();
 if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId===ID)openDetail(ID);
 }catch(e){console.warn('PBOC historical archive unavailable; no demo fallback:',e);updateOfficialCoverageBanner();renderSectors();renderCompare();}
}
load();
})();
