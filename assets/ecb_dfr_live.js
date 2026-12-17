/* Market Lens V4.24.3: official ECB Deposit Facility Rate, effective dates only.
   No simulated fallback and no manufactured daily source observations.
   On chart/comparison, deposit-facility rate is in force from its effective date to next date. */
(() => {
  'use strict';
  const ID = 'ECB';
  const d = BY_ID[ID];
  if (!d) return;
  d.compareRequiresOfficial = true;
  d.ecbPolicy = {connected:false};
  const source = 'https://data.ecb.europa.eu/data/datasets/FM/FM.B.U2.EUR.4F.KR.DFR.LEV';
  // ML_V4303_ECB_DECISION: verified official meeting evidence, separate from DFR history.
  const calendarSource='https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html';
  const meetingURL=/^https:\/\/www\.ecb\.europa\.eu\/press\/pr\/date\/(20\d{2})\/html\/ecb\.mp(\d{6})~[a-f0-9]+\.en\.html$/;
  const exactDate=s=>typeof s==='string' && /^\d{4}-\d{2}-\d{2}$/.test(s) && Number.isFinite(Date.parse(s)) && new Date(s).toISOString().slice(0,10)===s;
  const same=(a,b)=>typeof a==='number' && typeof b==='number' && Number.isFinite(a) && Number.isFinite(b) && Math.abs(a-b)<.001;
  function berlinDay(){
    const p=new Intl.DateTimeFormat('en-GB',{timeZone:'Europe/Berlin',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
    const get=t=>p.find(x=>x.type===t)?.value;
    return `${get('year')}-${get('month')}-${get('day')}`;
  }
  function validMeetingShape(m,allowFuture=false){
    if(!m || !exactDate(m.date) || m.date>berlinDay() || !['hold','hike','cut'].includes(m.action))return false;
    const u=typeof m.statement_url==='string' && m.statement_url.match(meetingURL);
    if(!u || u[1]!==m.date.slice(0,4) || u[2]!==m.date.replace(/-/g,'').slice(2))return false;
    if(![m.before,m.after,m.change_bp].every(v=>typeof v==='number' && Number.isFinite(v)) || !same((m.after-m.before)*100,m.change_bp) || Math.abs(m.change_bp)>200 || [m.before,m.after].some(v=>v< -5||v>20))return false;
    if(m.action==='hold')return same(m.change_bp,0) && m.effective_date===null;
    return (m.action==='hike'?m.change_bp>0:m.change_bp<0) && exactDate(m.effective_date) && m.effective_date>=m.date && (allowFuture||m.effective_date<=berlinDay()) && Date.parse(m.effective_date)-Date.parse(m.date)<=14*86400000;
  }
  function matchesLast(metric,m){
    const l=metric?.ecbPolicy?.lastChange;
    return validMeetingShape(m) && m.action!=='hold' && !!l && m.effective_date===l.date && same(m.before,l.before) && same(m.after,l.after) && same(m.change_bp,l.change_bp);
  }
  function validLatest(metric){
    const j=metric?.ecbPolicy?.decision, m=j?.latest_confirmed, c=j?.last_change_decision;
    if(j?.pending_meeting||!metric?.real || !metric.ecbPolicy?.connected || !validMeetingShape(m) || !matchesLast(metric,c) || c.date>m.date || !exactDate(j.next_meeting) || j.next_meeting<=m.date || berlinDay()>=j.next_meeting || !same(metric.value,m.after) || !same(m.after,c.after))return null;
    if(m.action==='hold' ? c.effective_date>m.date : !matchesLast(metric,m)||m.date!==c.date)return null;
    return m;
  }
  window.validLatestEcbMeeting=()=>validLatest(d);
  function validPending(metric){
    const j=metric?.ecbPolicy?.decision,p=j?.pending_meeting,m=j?.latest_confirmed;
    if(!metric?.real||!metric.ecbPolicy?.connected||!validMeetingShape(p,true)||p.action==='hold'||'first_verified_at_utc' in p||!validMeetingShape(m)||!matchesLast(metric,j.last_change_decision)||p.date<=m.date||!same(p.before,m.after)||!same(metric.value,p.before)||!exactDate(p.series_as_of)||metric.asOf<p.series_as_of||metric.asOf>=p.effective_date||!metric.series?.some(r=>r.date===p.series_as_of&&same(r.value,p.before))||!exactDate(j.next_meeting)||j.next_meeting<=p.date||berlinDay()>=j.next_meeting||Date.parse(berlinDay())-Date.parse(p.effective_date)>7*86400000)return null;
    return p;
  }
  window.validPendingEcbMeeting=()=>validPending(d);
  const actionLabel=m=>({hold:'동결',hike:'인상',cut:'인하'}[m.action]);
  const colorFor=m=>m.action==='hike'?'price-up':m.action==='cut'?'price-down':'price-flat';
  const bpText=m=>(m.change_bp>0?'+':'')+m.change_bp.toFixed(1)+'bp';
  window.ecbListStatus=function(metric){
    if(!metric?.real || !metric.ecbPolicy?.connected)
      return {c:'price-flat',text:'연동 대기',note:'ECB 공식 예금금리 데이터 연결 확인 중'};
    if(validPending(metric))return {c:'price-flat ml-fed-pending-observed',text:'최근 적용 금리'};
    const m=validLatest(metric);
    if(m)return {c:colorFor(m),text:actionLabel(m),note:m.date+' ECB 공식 회의 발표문 기준'};
    return {c:'price-flat',text:'회의 확인 중',note:'최신 공식 정책결정 및 적용일을 재확인해야 합니다.'};
  };
  const iso = s => /^\d{4}-\d{2}-\d{2}$/.test(String(s||''));
  const fmt = n => Number(n).toLocaleString('ko-KR',{minimumFractionDigits:2,maximumFractionDigits:2});
  const dayMs = s => Date.parse(s+'T00:00:00Z');
  const dayStr = t => new Date(t).toISOString().slice(0,10);
  const HORIZONS = {'1M':31,'3M':92,'6M':184,'1Y':366,'3Y':1096,'5Y':1828,'10Y':3653};

  function status(){
    const panel=document.getElementById('detail-drawer');
    if(panel&&document.getElementById('detail-cover')?.classList.contains('open') && detailId===ID)
      openDetail(ID);
  }
  function ratesInForce(idList, rows, span){
    if(!idList.includes(ID)||!d.real||!Array.isArray(d.series))return rows;
    const column=idList.indexOf(ID), history=d.series;
    // Only presentation-time calculation: the currently effective deposit-facility rate
    // is a policy state derived from the ECB's published effective dates.
    // Never write these derived values to the official JSON or d.series.
    // On a ECB-only comparison the previous policy change may be older than
    // 1M. Anchor the visualization to TODAY, not the last meeting date.
    if(idList.length===1){
      const today=dayStr(Date.now());
      const cutoff=span>=36500?history[0].date:dayStr(Date.now()-span*86400000);
      rows=rows.filter(r=>r.date>=cutoff&&r.date<=today);
      if(!rows.some(r=>r.date===cutoff))rows.unshift({date:cutoff,vals:[null]});
      if(!rows.some(r=>r.date===today))rows.push({date:today,vals:[null]});
      rows.sort((a,b)=>a.date.localeCompare(b.date));
    }
    let pos=-1;
    return rows.map(row=>{
      while(pos+1<history.length && history[pos+1].date<=row.date)pos++;
      const state=pos>=0 ? history[pos].value : null;
      const copy={...row, vals:row.vals.slice()};
      copy.vals[column]=state;
      return copy;
    });
  }
  const oldAligned=getAligned;
  getAligned=function(ids,span){return ratesInForce(ids,oldAligned.apply(this,arguments),span);};

  window.ecbSparkSVG=function(points){
    if(!Array.isArray(points)||!points.length)return '';
    const now=dayStr(Date.now()),cutoff=dayStr(Date.now()-365*86400000);
    const prior=points.filter(p=>p.date<=cutoff).at(-1);
    const inWindow=points.filter(p=>p.date>cutoff&&p.date<=now);
    const data=prior?[{date:cutoff,value:prior.value},...inWindow]:inWindow;
    if(!data.length)return '';
    const vals=data.map(p=>p.value),lo=Math.min(...vals)-.15,hi=Math.max(...vals)+.15;
    const x=date=>2+(dayMs(date)-dayMs(cutoff))/(dayMs(now)-dayMs(cutoff))*126;
    const y=v=>38-(v-lo)/(hi-lo)*36;
    let path='M'+x(data[0].date).toFixed(1)+' '+y(data[0].value).toFixed(1);
    for(let i=1;i<data.length;i++)path+=' H'+x(data[i].date).toFixed(1)+' V'+y(data[i].value).toFixed(1);
    path+=' H128';
    return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" role="img" aria-label="유로존 ECB 예금금리 유효기간 최근 1년"><path d="${path}" fill="none" stroke="#1766df" stroke-width="2.2" stroke-linejoin="round"/></svg>`;
  };

  function drawSteps(points, cutoff, last, width=790, height=274){
    const L=46,R=46,T=18,B=40;
    const start=dayMs(cutoff), end=dayMs(last);
    if(!(end>start))return '<div class="empty">관측 기간을 확인할 수 없습니다.</div>';
    const prior=points.filter(p=>p.date<=cutoff).at(-1);
    const inside=points.filter(p=>p.date>cutoff&&p.date<=last);
    const series=prior?[{date:cutoff,value:prior.value},...inside]:inside;
    if(!series.length)return '<div class="empty">선택 기간 내 공식 이력이 없습니다.</div>';
    const values=series.map(p=>p.value);
    let lo=Math.min(...values),hi=Math.max(...values),pad=(hi-lo||.5)*.15;
    lo-=pad;hi+=pad;
    const x=s=>L+(dayMs(s)-start)/(end-start)*(width-L-R);
    const y=v=>T+(hi-v)/(hi-lo)*(height-T-B);
    let path=`M ${x(series[0].date).toFixed(2)} ${y(series[0].value).toFixed(2)}`;
    for(let i=1;i<series.length;i++)path+=` H ${x(series[i].date).toFixed(2)} V ${y(series[i].value).toFixed(2)}`;
    path+=` H ${x(last).toFixed(2)}`;
    let grid='';
    for(let i=0;i<5;i++){
      const v=lo+(hi-lo)*i/4, yy=y(v);
      grid+=`<line x1="${L}" y1="${yy}" x2="${width-R}" y2="${yy}" stroke="#e9eef7"/><text x="${L-8}" y="${yy+4}" text-anchor="end" font-size="11" fill="#6d7e97">${fmt(v)}</text>`;
    }
    for(let i=0;i<=5;i++){
      const date=dayStr(start+(end-start)*i/5),xx=x(date);
      grid+=`<text x="${xx}" y="${height-12}" text-anchor="middle" font-size="10" fill="#8c99ad">${date.slice(2,7).replace('-','.')}</text>`;
    }
    return `<div style="padding:0 6px 6px"><svg class="ml-ecb-chart" viewBox="0 0 ${width} ${height}" style="display:block;width:100%" role="img" aria-label="ECB 정책금리 적용기간 계단형 차트"><rect width="${width}" height="${height}" fill="white"/>${grid}<path d="${path}" fill="none" stroke="#1766df" stroke-width="2.7" stroke-linejoin="round"/></svg><div style="text-align:center;font-size:11px;color:#627996"><span style="color:#1766df">━</span> 공식 예금금리 유효기간 · 정책결정 적용일 기준</div></div>`;
  }
  window.openEcbPolicyDetail=function(metric){
    const connected=metric.real===true && metric.ecbPolicy?.connected;
    const points=connected?metric.series:[];
    const last=connected?metric.ecbPolicy.lastChange:null;
    const now=dayStr(Date.now());
    const latest=connected?metric.asOf:null;
    const windowEnd=now; // deposit-facility rate remains in force after last ECB effective date
    const span=HORIZONS[detailPeriod]||HORIZONS['5Y'];
    const cutoff=span>=36500?points[0]?.date:dayStr(dayMs(windowEnd)-span*86400000);
    const periodButtons=Object.keys(HORIZONS).map(label=>`<button class="period-btn ${detailPeriod===label?'active':''}" type="button" onclick="detailPeriod='${label}';openDetail('ECB')">${label}</button>`).join('');
    const decision=metric.ecbPolicy?.decision;
    const m=connected?validLatest(metric):null;
    const saved=validMeetingShape(decision?.latest_confirmed)?decision.latest_confirmed:null;
    const next=exactDate(decision?.next_meeting) && decision.next_meeting>berlinDay()?decision.next_meeting:null;
    const pending=validPending(metric);
    const pendingCard=pending?`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 신규 공식 ECB 결정</span><span class="fed-event-date">${pending.date}</span></div><div class="fed-event-main"><strong>금리 ${actionLabel(pending)}</strong><span class="fed-event-delta ${colorFor(pending)}">${bpText(pending)}</span></div><p class="fed-event-desc">${fmt(pending.before)}% → ${fmt(pending.after)}% · 공식 적용일 ${pending.effective_date}</p><p class="fed-pending-notice">공식 발표 확인 기록 · 신규 금리 데이터 반영 대기 중. 현재 값과 차트는 DFR 적용일 이력 기준입니다.</p><a class="fed-event-link" href="${pending.statement_url}" target="_blank" rel="noopener noreferrer">ECB 공식 결정문 ↗</a><p class="fed-event-desc">다음 회의 예정일: ${next||'확인 중'} · <a href="${calendarSource}" target="_blank" rel="noopener noreferrer">ECB 공식 일정 ↗</a></p></div>`:'';
    const meetingCard=`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 최근 공식 ECB 통화정책회의 결과</span><span class="fed-event-date">${m?m.date:saved?'마지막 확인 기록 '+saved.date:'확인 중'}</span></div>
      <div class="fed-event-main"><strong>${m?'금리 '+actionLabel(m):'최근 회의 결과 재확인 중'}</strong><span class="fed-event-delta ${m?colorFor(m):'price-flat'}">${m?bpText(m):'—'}</span></div>
      <p class="fed-event-desc">${m?fmt(m.before)+'% → '+fmt(m.after)+'% · '+(m.action==='hold'?'공식 동결 결정입니다.':'공식 적용일 '+m.effective_date+'의 DFR과 일치합니다.'):'최신 발표문과 공식 예금금리의 일치 여부를 확인하고 있습니다. 금리가 같다는 이유만으로 동결을 추정하지 않습니다.'}</p>
      ${saved?`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${saved.statement_url}">${saved.date} ECB 공식 회의 발표문 ↗</a>`:''}
      <p class="fed-event-desc">다음 회의 예정일: ${next||'확인 중'} · <a target="_blank" rel="noopener noreferrer" href="${calendarSource}">ECB 공식 일정 ↗</a></p></div>`;
    const lastBp=last?Number(last.change_bp):null;
    const lastLabel=last?(fmt(Math.abs(lastBp)/100)+'%p '+(lastBp>0?'인상':lastBp<0?'인하':'동결')):'변경 이력 확인 중';
    const lastColor=lastBp>0?'price-up':lastBp<0?'price-down':'price-flat';
    const lastBpText=last?(lastBp>0?'+':'')+lastBp.toFixed(1)+'bp':'—';
    const change=decision?.last_change_decision;
    const matchedChange=connected && matchesLast(metric,change);
    const lastCard=`<div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막으로 실제 금리가 바뀐 때</span><span class="fed-event-date">${last?'적용 '+last.date:'변경 이력 확인 중'}</span></div>
      <div class="fed-event-main"><strong>${lastLabel}</strong><span class="fed-event-delta ${lastColor}">${lastBpText}</span></div>
      <p class="fed-event-desc">${last?fmt(last.before)+'% → '+fmt(last.after)+'% · ECB 공식 예금금리 시계열에서 마지막으로 변경된 적용일입니다. 회의 발표일은 적용일과 다를 수 있습니다.':'공식 예금금리의 변경 이력을 확인하고 있습니다.'}</p>
      <a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${matchedChange?change.statement_url:source}">${matchedChange?change.date+' ECB 공식 '+actionLabel(change)+' 발표문':'ECB 공식 금리 변경 이력'} ↗</a></div>`;
    document.getElementById('detail-drawer').innerHTML=`
      <div class="drawer-top"><span class="drawer-label">금리·채권·신용시장 / 유로존</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
      <h1 class="drawer-title">유로존 ECB 예금금리</h1>
      <p class="drawer-sub">🇪🇺 유로존 · Deposit Facility Rate · ${connected?'ECB 공식 예금금리 적용일 이력':'공식 자료 연결 확인 중'}</p>
      <div class="detail-price" style="margin-bottom:18px"><strong>${connected?fmt(metric.value)+' <span style="font-size:15px;color:#8393aa">%</span>':'공식 연동 대기'}</strong></div>
      <div class="fed-policy-events">${pendingCard||meetingCard}${lastCard}</div>
      <div class="fed-asof"><span>③ 공식 예금금리 최근 적용일 (매일 관측일 아님)</span><b>${latest||'확인 중'}</b></div>
      <div class="detail-chart"><div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;padding:5px 12px 7px"><b>유로존 예금금리 ${detailPeriod} 추이</b><span style="font-size:11px;color:#9cabbc">적용일 이력을 잇는 계단형 차트</span></div><div class="group" style="display:flex;flex-wrap:wrap;margin:6px 11px 10px">${periodButtons}</div>${connected?drawSteps(points,cutoff,windowEnd):'<div class="empty" style="padding:32px">ECB 공식 데이터 수집 후 표시됩니다. 시연 데이터는 사용하지 않습니다.</div>'}</div>
      <div class="drawer-section"><h3>회의 결과·금리 변경·적용일의 차이</h3><p>①은 ECB가 발표한 회의 결과, ②는 공식 시계열에서 실제 예금금리가 마지막으로 바뀐 적용일, ③은 공식 시계열의 최신 적용일입니다. 금리 변경일과 회의일은 다를 수 있습니다. 새 회의가 열리면 최신 발표문 확인 전까지 이전 회의를 최신이라고 표시하지 않습니다.</p></div><div class="drawer-section"><h3>어떤 금리인가요?</h3><p>유럽중앙은행(ECB)이 결정하는 Deposit Facility Rate입니다. €STR 같은 실제 익일물 시장금리나 국채 수익률이 아닙니다. 결정에 따른 예금금리는 공식 적용일에 변경되며, 다음 변경 전까지 같은 예금금리가 유지됩니다.</p></div>
      <div class="drawer-section"><h3>데이터 출처·날짜 기준</h3><p class="source-note">공식 출처: <a href="${source}" target="_blank" rel="noopener noreferrer">ECB Deposit Facility Rate</a>. JSON에는 ECB가 발표한 적용일 기록만 저장합니다. 선으로 이어진 날짜는 공식 발표에 따른 금리 유효기간을 표현한 것으로, 해당 날짜마다 별도 관측이 있었다는 의미는 아닙니다. 최신 적용일 ${latest||'미확인'}.</p></div>
      <div class="drawer-actions"><button class="primary-btn" ${connected?'':'disabled'} onclick="addDetailToCompare('ECB')">＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
    document.getElementById('detail-cover').classList.add('open');document.body.style.overflow='hidden';
  };

  async function load(){
    try {
      const response=await window.mlOfficialFetch('data/ecb_dfr.json?ts='+Date.now(),{cache:'no-store'});
      if(!response.ok)throw Error('ECB official JSON not available (HTTP '+response.status+')');
      const j=await response.json();
      if(j.series!=='ECB_DFR'||j.country!=='EA'||j.frequency!=='policy_effective_dates'||!Array.isArray(j.points)||j.points.length<18)
        throw Error('ECB series identifier or history length invalid');
      let previous='';
      for(const p of j.points){
        if(!p||!iso(p.date)||p.date<=previous||!Number.isFinite(p.value)||p.value< -5||p.value>20)
          throw Error('ECB dates or policy rates invalid');
        previous=p.date;
      }
      if(j.points[0].date>'2016-01-01'||j.as_of!==previous ||
          dayMs(previous)>Date.now()+86400000 || Date.now()-dayMs(previous)>730*86400000)
        throw Error('ECB as_of, historical coverage or freshness invalid');
      if(j.last_change){
        const c=j.last_change;
        if(!iso(c.date)||c.date>j.as_of||!Number.isFinite(c.before)||!Number.isFinite(c.after)||
            !Number.isFinite(c.change_bp)||Math.abs((c.after-c.before)*100-c.change_bp)>.02)
          throw Error('ECB latest change inconsistent');
      }
      d.value=j.points.at(-1).value;d.series=j.points;d.real=true;d.asOf=j.as_of;
      d.ecbPolicy={connected:true,lastChange:j.last_change||null};
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();status();
      if(window.MarketLensHomeOfficial?.refresh)window.MarketLensHomeOfficial.refresh();
      console.info('[Market Lens] ECB Deposit Facility Rate official connected',d.asOf,d.value+'%');
      // Decision failure must not disconnect official DFR, charts or comparison.
      try {
        const response=await window.mlOfficialFetch('data/ecb_decision.json?ts='+Date.now(),{cache:'no-store'});
        if(!response.ok)throw Error('ECB decision HTTP '+response.status);
        const j=await response.json();
        if(j.series!=='ECB_MEETING'||j.country!=='EA'||j.calendar_url!==calendarSource||!validMeetingShape(j.latest_confirmed)||!validMeetingShape(j.last_change_decision)||!exactDate(j.next_meeting)||j.next_meeting<=j.latest_confirmed.date)throw Error('Invalid ECB decision JSON');
        d.ecbPolicy.decision=j;
      }catch(err){console.warn('[Market Lens] ECB decision pending:',err.message||err);}
      renderSectors();status();
    }catch(err){
      d.real=false;d.series=undefined;d.ecbPolicy={connected:false};
      console.warn('[Market Lens] ECB official Deposit Facility Rate unavailable; no demo data:',err.message||err);
      // Leave the official-only compare option disabled; user-facing detail explains status.
      renderHome();renderSectors();status();
    }
  }
  load();
})();
