/* Market Lens V4.25.2 — PBOC overnight policy-rate detail.
 * Observation-based change != central-bank committee 'hold' decision.
 * All rate observations come solely from BY_ID.PBOC_ON (official live connector).
 * Quarterly policy communications are independently collected and audited.
 */
(() => {
  'use strict';
  const ID = 'PBOC_ON';
  const INDEX_URL = 'https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/index.html';
  const fmt = n => Number(n).toLocaleString('ko-KR',{minimumFractionDigits:2,maximumFractionDigits:2});
  const iso = s => /^\d{4}-\d{2}-\d{2}$/.test(String(s||''));
  const s = v => safe(v); // reuses the existing app's HTML-escaping helper
  // ML_V4306_PBOC_DOCUMENTS: independent quarterly communications, never rate decisions.
  const REPORT_INDEX='https://www.pbc.gov.cn/zhengcehuobisi/125207/125227/125957/index.html';
  const MEETING_INDEX='https://www.pbc.gov.cn/zhengcehuobisi/125207/3870933/3870936/index.html';
  let documents=null, docsStatus=null, docsLoading=true;
  const exactDay=v=>typeof v==='string'&&iso(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
  const todayCN=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  const dayGap=(a,b)=>(Date.parse(b)-Date.parse(a))/86400000;
  function officialURL(v,index,extension){
    if(typeof v!=='string'||!/^https:\/\/www\.pbc\.gov\.cn\/[A-Za-z0-9_\/-]+\.(html|pdf)$/.test(v))return false;
    return v.endsWith(extension)&&(!index||v.startsWith(index.slice(0,-'index.html'.length))&&v!==index);
  }
  function validDoc(m,kind){
    if(!m||!Number.isInteger(m.year)||m.year<2001||!Number.isInteger(m.quarter)||m.quarter<1||m.quarter>4||!exactDay(m.publication_date)||m.publication_date>todayCN())return false;
    const q='一二三四'[m.quarter-1], expected=kind==='report'?`${m.year}年第${q}季度中国货币政策执行报告`:`中国人民银行货币政策委员会召开${m.year}年第${q}季度例会`;
    if(m.title_zh!==expected||!officialURL(m.article_url,kind==='report'?REPORT_INDEX:MEETING_INDEX,'/index.html'))return false;
    const start=new Date(Date.UTC(m.year,(m.quarter-1)*3,1)).toISOString().slice(0,10), end=new Date(Date.UTC(m.year,m.quarter*3,0)).toISOString().slice(0,10);
    if(kind==='report')return dayGap(end,m.publication_date)>=0&&dayGap(end,m.publication_date)<=180&&officialURL(m.pdf_url,null,'.pdf');
    return exactDay(m.meeting_date)&&m.meeting_date>=start&&dayGap(end,m.meeting_date)<=45&&dayGap(m.meeting_date,m.publication_date)>=0&&dayGap(m.meeting_date,m.publication_date)<=45&&Number.isInteger(m.meeting_number)&&m.meeting_number>0;
  }
  function validDocuments(d){return d?.schema===1&&d.series==='PBOC_DOCUMENTS'&&d.country==='CN'&&d.report_index_url===REPORT_INDEX&&d.meeting_index_url===MEETING_INDEX&&validDoc(d.latest_report,'report')&&validDoc(d.latest_meeting,'meeting');}
  const link=(url,label)=>`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${s(url)}">${label} ↗</a>`;
  function policyDocsHTML(){
    const info=docsStatus?.files?.['pboc_documents.json'];
    const age=(Date.now()-Date.parse(docsStatus?.checked_at_kst||''))/86400000;
    const ok=window.mlOfficialSnapshot.verified('pboc_documents.json')&&!!documents&&docsStatus?.schema===1&&info?.audit_ok===true&&info.collector_outcome==='success'&&age>=-0.01&&age<=3&&exactDay(docsStatus.date_kst)&&[documents.latest_report,documents.latest_meeting].every(x=>dayGap(x.publication_date,todayCN())<=180);
    const status=docsLoading?'정책자료 확인 중':ok?'정책자료 최종 갱신 확인 '+docsStatus.date_kst:documents?'저장된 공식 자료 · 최신 발표 재확인 필요':'공식 정책자료 확인 불가';
    const statusHTML=`<span class="ml-checked ml-checked-${ok?'good':'warn'}" style="margin-bottom:10px;white-space:normal"><i aria-hidden="true"></i>${s(status)}</span>`;
    if(!documents)return statusHTML+`<div class="fed-event">${link(MEETING_INDEX,'통화정책위원회 공식 목록')} · ${link(REPORT_INDEX,'통화정책 집행보고서 공식 목록')}</div>`;
    const m=documents.latest_meeting,r=documents.latest_report;
    return statusHTML+`
      <div class="fed-event" style="margin-bottom:10px">
        <div class="fed-event-head"><span class="fed-event-label">${ok?'최근':'저장된'} 통화정책위원회 회의 발표문</span><span class="fed-event-date">발표 ${s(m.publication_date)}</span></div>
        <div class="fed-event-main"><strong>${m.year}년 ${m.quarter}분기 정례회의</strong></div>
        <p class="fed-event-desc">실제 회의일 ${s(m.meeting_date)} · 제${m.meeting_number}차 회의</p>
        <p class="fed-event-desc">경제 상황을 점검하고 향후 통화정책 방향과 정책수단을 논의하는 분기별 회의 자료입니다. 정책금리를 직접 결정하는 회의는 아닙니다.</p>
        ${link(m.article_url,'공식 발표문')} · ${link(MEETING_INDEX,'전체 회의 목록')}
      </div>
      <div class="fed-event">
        <div class="fed-event-head"><span class="fed-event-label">${ok?'최근':'저장된'} 통화정책 집행보고서</span><span class="fed-event-date">발표 ${s(r.publication_date)}</span></div>
        <div class="fed-event-main"><strong>${r.year}년 ${r.quarter}분기</strong></div>
        <p class="fed-event-desc">중국의 경제성장, 물가, 금융시장 상황과 통화정책 운영 결과 및 향후 정책 방향을 종합적으로 설명하는 분기별 보고서입니다.</p>
        ${link(r.article_url,'공식 보고서')} · ${link(r.pdf_url,'PDF 원문')} · ${link(REPORT_INDEX,'전체 보고서 목록')}
      </div>`;
  }
  async function loadPolicyDocs(){
    const load=async path=>{const response=await window.mlOfficialFetch(path+'?ts='+Date.now(),{cache:'no-store'});if(!response.ok)throw Error('HTTP '+response.status);return response.json();};
    await Promise.all([
      load('data/pboc_documents.json').then(d=>{if(!validDocuments(d))throw Error('invalid PBOC documents');documents=d;}).catch(e=>console.warn('PBOC documents unavailable:',e)),
      load('data/refresh_status.json').then(d=>{docsStatus=d;}).catch(()=>{})
    ]);
    docsLoading=false;
    const el=document.getElementById('ml-pboc-documents');if(el)el.innerHTML=policyDocsHTML();
  }
  loadPolicyDocs();
  const hasOfficial = d => d?.real===true && Array.isArray(d.series) && d.series.length>=2 &&
    iso(d.asOf) && d.series.at(-1)?.date===d.asOf &&
    Number.isFinite(d.value) && Math.abs(d.series.at(-1).value-d.value)<0.000001;
  function latestChange(points){
    if(!Array.isArray(points))return null;
    for(let i=points.length-1;i>0;i--){
      const before=points[i-1].value,after=points[i].value;
      if(Number.isFinite(before)&&Number.isFinite(after)&&Math.abs(after-before)>1e-8)
        return {date:points[i].date,before,after,bp:(after-before)*100};
    }
    return null;
  }
  function direction(bp){
    return bp>0.00001?'인상':bp< -0.00001?'인하':'변화 없음';
  }
  const tone=bp=>bp>0.00001?'price-up':bp< -0.00001?'price-down':'price-flat';
  const bpLabel=bp=>(bp>0?'+':'')+Number(Math.abs(bp)<0.00001?0:bp).toFixed(1)+'bp';

  // List status describes change between two *observations*, never a committee vote.
  window.pbocListStatus = function(d){
    if(!hasOfficial(d))return {c:'price-flat',text:'공식 연동 대기'};
    const rows=d.series, bp=(rows.at(-1).value-rows.at(-2).value)*100;
    return {c:tone(bp),text:direction(bp),
      note:'직전 공식 관측일 '+rows.at(-2).date+' 대비 '+bpLabel(bp)+' · 회의 동결 판단 아님'};
  };

  // Policy-rate mini chart uses the same blue step style as BOK/BOJ.
  window.pbocSparkSVG = function(rows,label='중국 익일물 정책금리 실제 관측값'){
    if(!Array.isArray(rows)||rows.length<2)return '';
    const p=rows.slice(-45),lo=Math.min(...p.map(x=>x.value)),hi=Math.max(...p.map(x=>x.value));
    const pad=(hi-lo)||0.40;
    const y=v=>38-(v-(lo-pad*.25))/((hi-lo)+pad*.50)*36;
    const x=i=>2+126*i/Math.max(1,p.length-1);
    let path=`M${x(0).toFixed(2)} ${y(p[0].value).toFixed(2)}`;
    for(let i=1;i<p.length;i++)path+=` H${x(i).toFixed(2)} V${y(p[i].value).toFixed(2)}`;
    return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" role="img" aria-label="${s(label)}"><path d="${path}" stroke="#1766df" fill="none" stroke-width="2.3" stroke-linejoin="round"/></svg>`;
  };

  window.openPbocPolicyDetail = function(d){
    const connected=hasOfficial(d);
    const rows=connected?d.series:[];
    const last=connected?rows.at(-1):null;
    const prev=connected?rows.at(-2):null;
    const bp=connected?(last.value-prev.value)*100:0;
    const change=connected?latestChange(rows):null;
    const linked = /^https:\/\/www\.pbc\.gov\.cn\//.test(d.pbocOfficialAnnouncementUrl||'')
      ? d.pbocOfficialAnnouncementUrl: INDEX_URL;
    const latestNoticeLink=`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${s(linked)}">PBOC 최신 수집 공고 원문 ↗</a>`;
    const first=connected?rows[0].date:null;
    const events=`
      <div class="fed-event latest">
        <div class="fed-event-head"><span class="fed-event-label">① 최근 공개시장운영 관측 결과</span><span class="fed-event-date">${connected?s(last.date):'공식 자료 연결 대기'}</span></div>
        <div class="fed-event-main"><strong>${connected?'금리 '+direction(bp):'공식 연동 대기'}</strong>
          <span class="fed-event-delta ${connected?tone(bp):'price-flat'}">${connected?bpLabel(bp):'—'}</span></div>
        <p class="fed-event-desc">${connected?`${s(prev.date)} 대비 ${fmt(prev.value)}% → ${fmt(last.value)}% · 매 영업일 발표되는 역레포 운영 금리의 비교입니다. 금리 변화 없음은 통화정책위원회의 공식 ‘동결’ 의결을 의미하지 않습니다.`:'공식 관측치를 확인하기 전에는 금리 상태를 표시하지 않습니다.'}</p>
        ${connected?latestNoticeLink:`<a class="fed-event-link" href="${INDEX_URL}" target="_blank" rel="noopener noreferrer">인민은행 공식 공고 목록 ↗</a>`}
      </div>
      <div class="fed-event">
        <div class="fed-event-head"><span class="fed-event-label">② 마지막 실제 금리 변경</span>
          <span class="fed-event-date">${change?s(change.date):connected?'관측 범위 '+s(first)+'~'+s(last.date):'공식 이력 대기'}</span></div>
        <div class="fed-event-main"><strong>${change?'금리 '+direction(change.bp):connected?'관측 시작 이후 변경 없음':'확인 중'}</strong>
          <span class="fed-event-delta ${change?tone(change.bp):'price-flat'}">${change?bpLabel(change.bp):'—'}</span></div>
        <p class="fed-event-desc">${change?`${fmt(change.before)}% → ${fmt(change.after)}% · 공식 시계열의 마지막 변경 관측일입니다. 공개시장운영 공고일과 회의일은 서로 다를 수 있습니다.`:connected?`확보된 ${s(first)}~${s(last.date)} 공식 관측값 사이에 금리 변경이 없습니다. 최초 관측 이전 금리 변화는 추정하지 않습니다.`:'실제 금리 기록을 확인한 뒤 표시합니다.'}</p>
      </div>`;
    const policyDocs=policyDocsHTML();
    document.getElementById('detail-drawer').innerHTML=`
      <div class="drawer-top"><span class="drawer-label">${s(d.cat)} / 중국</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
      <h1 class="drawer-title">중국 인민은행 익일물 역레포</h1>
      <p class="drawer-sub">🇨🇳 중국 · 현행 주요 정책금리 · 중앙은행 기준금리 역할 · ${connected?'공식 관측일 '+s(d.asOf):'공식 데이터 연동 대기'}</p>
      <div class="detail-price" style="margin-bottom:18px"><strong>${connected?fmt(d.value)+' <span style="font-size:15px;color:#8393aa">%</span>':'공식 자료 확인 중'}</strong></div>
      <div class="fed-policy-events">${events}</div>
      <div class="fed-asof"><span>③ 최신 금리 관측일 (회의일이 아님)</span><b>${connected?s(d.asOf):'확인 중'}</b></div>
      <div class="detail-chart">
        <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:5px 12px 7px"><b>익일물 정책금리 ${s(detailPeriod)} 추이</b><span style="font-size:11px;color:#9cabbc">${connected?'실제 영업일 관측값 · 보간 없음':'공식 연동 대기'}</span></div>
        ${detailPeriodButtons()}<div id="detail-plot" class="chart-shell"></div>
      </div>
      <div class="drawer-section"><h3>④ 중국 인민은행 통화정책 발표 자료</h3>
        <p style="margin-bottom:12px;color:#6b7c96">실제 적용 금리와 향후 정책 방향을 이해하기 위한 자료는 구분해서 확인합니다.</p>
        <div id="ml-pboc-documents">${policyDocs}</div>
      </div>
      <div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>${s(d.about)}</p></div>
      <div class="drawer-section"><h3>이전 정책금리와 비교</h3><p>2026년 11월 2일 이전 주요 정책금리인 7일물 역레포와는 별개의 시계열입니다. <button class="secondary-btn" onclick="openDetail('PBOC')">7일물 역레포 과거 이력 보기</button></p></div>
      <div class="drawer-section"><h3>중국의 정책금리 결정 방식</h3><p>중국은 한국이나 미국과 달리 정해진 금리 결정 일정을 공개하지 않습니다. 인민은행은 경제·금융 상황에 따라 금리를 조정하며, 매 영업일 공개시장운영 공고를 통해 적용 금리를 발표합니다.</p></div>
      <div class="drawer-section"><h3>인상·인하·변화 없음의 의미</h3><p>전 관측일 대비 금리가 오르면 인상, 내리면 인하, 같으면 변화 없음으로 표시합니다. 이는 공식 영업일별 금리의 <b>관측 변화</b>이며 회의의 의결 결과와는 다릅니다. 신규 체계 시행일(2026-11-02) 이전 금리를 이어 붙이거나 결측일 금리를 생성하지 않습니다.</p></div>
      <div class="drawer-section"><h3>공식 데이터 출처</h3><p class="source-note">중국 인민은행 공개시장운영 공고, 실제 영업일별 금리 · 최신 관측 ${connected?s(d.asOf):'미확인'}.
        <a href="${s(linked)}" target="_blank" rel="noopener noreferrer">관측 공고 원문 ↗</a> · <a href="${INDEX_URL}" target="_blank" rel="noopener noreferrer">공고 전체 목록 ↗</a></p></div>
      <div class="drawer-actions"><button class="primary-btn" onclick="addDetailToCompare('PBOC_ON')" ${connected?'':'disabled title="공식 연동 후 비교 가능"'}>＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
    document.getElementById('detail-cover').classList.add('open');
    document.body.style.overflow='hidden';
    if(connected){
      const aligned=getAligned([ID],DETAIL_DAYS[detailPeriod]);
      drawChart(document.getElementById('detail-plot'),[ID],aligned,'raw',290,true);
    }else{
      document.getElementById('detail-plot').innerHTML='<div class="empty" style="padding:30px 12px">실제 공식 시계열 연결 전에는 가상 차트를 표시하지 않습니다.</div>';
    }
  };
})();
