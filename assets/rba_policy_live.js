/* Market Lens V4.24.1: official RBA Cash Rate Target, effective dates only.
   No simulated fallback and no manufactured daily source observations.
   On chart/comparison, target is in force from its effective date to next date. */
(() => {
  'use strict';
  const ID = 'RBA';
  const d = BY_ID[ID];
  if (!d) return;
  d.compareRequiresOfficial = true;
  d.rbaPolicy = {connected:false};
  const source = 'https://www.rba.gov.au/statistics/cash-rate/';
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
    // Only presentation-time calculation: the currently effective target
    // is a policy state derived from the RBA's published effective dates.
    // Never write these derived values to the official JSON or d.series.
    // On a RBA-only comparison the previous policy change may be older than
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

  window.rbaSparkSVG=function(points){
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
    return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" role="img" aria-label="호주 RBA 기준금리 유효기간 최근 1년"><path d="${path}" fill="none" stroke="#1766df" stroke-width="2.2" stroke-linejoin="round"/></svg>`;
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
    lo=Math.max(0,lo-pad);hi+=pad;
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
    return `<div style="padding:0 6px 6px"><svg class="ml-rba-chart" viewBox="0 0 ${width} ${height}" style="display:block;width:100%" role="img" aria-label="RBA 정책금리 적용기간 계단형 차트"><rect width="${width}" height="${height}" fill="white"/>${grid}<path d="${path}" fill="none" stroke="#1766df" stroke-width="2.7" stroke-linejoin="round"/></svg><div style="text-align:center;font-size:11px;color:#627996"><span style="color:#1766df">━</span> 공식 목표금리 유효기간 · 정책결정 적용일 기준</div></div>`;
  }

  // A policy-rate time series cannot establish the outcome of a HOLD meeting.
  // Meeting results are loaded only from a separately verified RBA release.
  const sydneyDay=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Australia/Sydney',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  // ML_V4305_RBA_DECISION: separate official meeting evidence from policy records.
  const CALENDAR='https://www.rba.gov.au/schedules-events/board-meeting-schedules.html';
  const ARCHIVE='https://www.rba.gov.au/monetary-policy/int-rate-decisions/';
  const exactDate=s=>typeof s==='string'&&iso(s)&&Number.isFinite(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s;
  const close=(a,b)=>Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<.001;
  const spanDays=(a,b)=>(dayMs(b)-dayMs(a))/86400000;
  const actionLabel=m=>({hold:'동결',hike:'인상',cut:'인하'}[m.action]);
  const sourceLink=(url,label)=>`<a class="fed-event-link" href="${url}" target="_blank" rel="noopener noreferrer">${label} ↗</a>`;
  function validMeeting(m){
    if(!m||!exactDate(m.date)||!exactDate(m.effective_date)||m.date>sydneyDay()||m.effective_date>sydneyDay()||![m.before,m.after,m.change_bp].every(Number.isFinite)||[m.before,m.after].some(v=>v<0||v>20)||Math.abs(m.change_bp)>200||!close((m.after-m.before)*100,m.change_bp))return false;
    const u=typeof m.statement_url==='string'&&m.statement_url.match(/^https:\/\/www\.rba\.gov\.au\/media-releases\/(20\d{2})\/mr-(\d{2})-\d{2}\.html$/);
    if(!u||u[1]!==m.date.slice(0,4)||u[2]!==m.date.slice(2,4))return false;
    if(m.action==='hold')return close(m.change_bp,0)&&m.effective_date<=m.date;
    return (m.action==='hike'&&m.change_bp>0||m.action==='cut'&&m.change_bp<0)&&m.date<=m.effective_date&&spanDays(m.date,m.effective_date)<=7;
  }
  function validSchedule(record){
    const m=record?.latest_meeting,a=record?.next_scheduled_meeting_start,b=record?.next_scheduled_decision_date;
    return record?.calendar_url===CALENDAR&&validMeeting(m)&&exactDate(a)&&exactDate(b)&&m.date<a&&a<=b&&spanDays(a,b)<=7;
  }
  function matchesLast(metric,c){
    const last=metric?.rbaPolicy?.lastChange;
    return validMeeting(c)&&c.action!=='hold'&&!!last&&last.date===c.effective_date&&close(last.before,c.before)&&close(last.after,c.after)&&close(last.change_bp,c.change_bp);
  }
  function verifiedMeeting(metric){
    const record=metric?.rbaMeeting,m=record?.latest_meeting,c=record?.last_change_decision;
    if(record?.pending_meeting||!metric?.real||!metric.rbaPolicy?.connected||!validSchedule(record)||!matchesLast(metric,c)||c.date>m.date||!close(m.after,c.after)||!close(metric.value,m.after)||m.effective_date!==c.effective_date||m.effective_date>metric.asOf||sydneyDay()>=record.next_scheduled_decision_date)return null;
    if(m.action==='hold'){
      if(c.date>=m.date||c.effective_date>m.date)return null;
    }else if(m.date!==c.date||m.statement_url!==c.statement_url||m.action!==c.action||!close(m.before,c.before)||!close(m.change_bp,c.change_bp))return null;
    return m;
  }
  function validPending(metric){
    const j=metric?.rbaMeeting,p=j?.pending_meeting,m=j?.latest_meeting,c=j?.last_change_decision;
    if(!p||!metric?.real||!metric.rbaPolicy?.connected||!validSchedule(j)||!matchesLast(metric,c)||!exactDate(p.date)||!exactDate(p.series_as_of)||p.date<=m.date||p.date>sydneyDay()||spanDays(p.date,sydneyDay())>7||p.series_as_of>p.date||p.series_as_of<c.effective_date||p.effective_date!==null||'first_verified_at_utc' in p||metric.asOf>p.date||p.date>=j.next_scheduled_meeting_start)return null;
    if(![p.before,p.after,p.change_bp].every(Number.isFinite)||[p.before,p.after].some(v=>v<0||v>20)||Math.abs(p.change_bp)>200||!close((p.after-p.before)*100,p.change_bp)||!(p.action==='hike'&&p.change_bp>0||p.action==='cut'&&p.change_bp<0)||!close(p.before,m.after)||!close(p.before,metric.value))return null;
    const u=String(p.statement_url||'').match(/^https:\/\/www\.rba\.gov\.au\/media-releases\/(20\d{2})\/mr-(\d{2})-\d{2}\.html$/);
    if(!u||u[1]!==p.date.slice(0,4)||u[2]!==p.date.slice(2,4)||!metric.series.some(x=>x.date===p.series_as_of&&close(x.value,p.before)))return null;
    return p;
  }
  window.validPendingRbaMeeting=()=>validPending(BY_ID.RBA);
  window.validLatestRbaMeeting=()=>verifiedMeeting(BY_ID.RBA);
  window.rbaListStatus=function(metric){
    if(!metric?.rbaPolicy?.connected)return {c:'price-flat',text:'연동 대기'};
    if(validPending(metric))return {c:'price-flat ml-fed-pending-observed',text:'최근 적용 금리'};
    const m=verifiedMeeting(metric);
    if(!m)return {c:'price-flat',text:'회의 확인 중',note:'정책금리 변화만으로 마지막 통화정책회의 결과를 추정하지 않습니다.'};
    const action=m.action==='hike'?'인상':m.action==='cut'?'인하':'동결';
    return {c:m.action==='hike'?'price-up':m.action==='cut'?'price-down':'price-flat',
            text:action,note:'RBA '+m.date+' 공식 회의 발표 확인 · '+action};
  };
  async function loadMeeting(){
    try{
      const resp=await window.mlOfficialFetch('data/rba_decision.json?ts='+Date.now(),{cache:'no-store'});
      if(!resp.ok)throw Error('RBA decision JSON HTTP '+resp.status);
      const info=await resp.json();
      if(info.series!=='RBA_DECISION'||info.country!=='AU'||!validSchedule(info)||!validMeeting(info.last_change_decision))
        throw Error('RBA official meeting record identifier invalid');
      d.rbaMeeting=info;
      // Old snapshots stay available as a historical reference, but the UI
      // will stop calling them the current meeting after the verified cutoff.
      renderSectors();status();
    }catch(err){
      d.rbaMeeting=null;
      console.warn('[Market Lens] RBA statement verification unavailable:',err.message||err);
      renderSectors();status();
    }
  }

  window.openRbaPolicyDetail=function(metric){
    const connected=metric.real===true && metric.rbaPolicy?.connected;
    const points=connected?metric.series:[];
    const last=connected?metric.rbaPolicy.lastChange:null;
    const now=dayStr(Date.now());
    const latest=connected?metric.asOf:null;
    const windowEnd=now; // target remains in force after last RBA effective date
    const span=HORIZONS[detailPeriod]||HORIZONS['5Y'];
    const cutoff=span>=36500?points[0]?.date:dayStr(dayMs(windowEnd)-span*86400000);
    const periodButtons=Object.keys(HORIZONS).map(label=>`<button class="period-btn ${detailPeriod===label?'active':''}" type="button" onclick="detailPeriod='${label}';openDetail('RBA')">${label}</button>`).join('');
    const meeting=connected?verifiedMeeting(metric):null;
    const record=metric.rbaMeeting;
    const recorded=validMeeting(record?.latest_meeting)?record.latest_meeting:null;
    const change=record?.last_change_decision;
    const matchingChange=connected&&matchesLast(metric,change);
    const next=validSchedule(record)&&sydneyDay()<record.next_scheduled_decision_date?record.next_scheduled_decision_date:null;
    const signedBp=n=>(n>0?'+':'')+Number(n).toFixed(1)+'bp';
    const meetingLabel=meeting?'금리 '+actionLabel(meeting):'공식 회의 결과 재확인 중';
    const meetingColor=meeting?(meeting.change_bp>0?'price-up':meeting.change_bp<0?'price-down':'price-flat'):'price-flat';
    const meetingCard=`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 최근 공식 RBA 통화정책회의 결과</span><span class="fed-event-date">${meeting?meeting.date:recorded?'최근 확인된 기록: '+recorded.date:'공식 발표 검증 대기'}</span></div>
      <div class="fed-event-main"><strong>${meetingLabel}</strong><span class="fed-event-delta ${meetingColor}">${meeting?signedBp(meeting.change_bp):'—'}</span></div>
      <p class="fed-event-desc">${meeting?`${fmt(meeting.before)}% → ${fmt(meeting.after)}% · ${meeting.action==='hold'?'공식 발표문으로 확인된 동결 결정입니다.':'공식 적용일 '+meeting.effective_date+' · 정책금리 이력과 교차검증 완료.'}`:'금리가 유지되었다는 사실만으로 동결 여부를 판단하지 않습니다. 최신 공식 발표문과 정책금리 이력을 재확인 중입니다.'}</p>
      ${recorded?sourceLink(recorded.statement_url,recorded.date+' RBA 공식 발표문'):sourceLink(ARCHIVE,'RBA 공식 회의 발표 확인')}
      <p class="fed-event-desc">다음 회의 예정일: ${next?record.next_scheduled_meeting_start+' ~ '+next:'확인 중'} · ${sourceLink(CALENDAR,'RBA 공식 일정')}</p></div>`;
    const pending=validPending(metric);
    const pendingCard=pending?`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 신규 공식 RBA 결정</span><span class="fed-event-date">${pending.date}</span></div><div class="fed-event-main"><strong>금리 ${actionLabel(pending)}</strong><span class="fed-event-delta ${pending.action==='hike'?'price-up':'price-down'}">${signedBp(pending.change_bp)}</span></div><p class="fed-event-desc">${fmt(pending.before)}% → ${fmt(pending.after)}% · 적용일 별도 확인 필요</p><p class="fed-pending-notice">공식 발표 확인 기록 · 신규 금리 데이터 반영 대기 중. 현재 값과 차트는 공식 정책금리 적용일 이력 기준입니다.</p>${sourceLink(pending.statement_url,'RBA 공식 결정문')}<p class="fed-event-desc">다음 회의 예정일: ${next?record.next_scheduled_meeting_start+' ~ '+next:'확인 중'} · ${sourceLink(CALENDAR,'RBA 공식 일정')}</p></div>`:'';
    const changeCard=`<div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막으로 실제 정책금리가 바뀐 때</span><span class="fed-event-date">${last?'적용 '+last.date:'변경 이력 확인 중'}</span></div>
      <div class="fed-event-main"><strong>${last?fmt(Math.abs(last.change_bp)/100)+'%p '+(last.change_bp>0?'인상':'인하'):'자료 확인 중'}</strong><span class="fed-event-delta ${last?(last.change_bp>0?'price-up':'price-down'):'price-flat'}">${last?signedBp(last.change_bp):'—'}</span></div>
      <p class="fed-event-desc">${last?`${fmt(last.before)}% → ${fmt(last.after)}% · ${matchingChange?'공식 결정일 '+change.date+' · 공식 적용일 '+change.effective_date+'입니다.':'공식 정책금리 변경 적용일이며, 결정문은 재확인 중입니다.'}`:'공식 정책금리 변경 이력을 확인 중입니다.'}</p>
      ${matchingChange?sourceLink(change.statement_url,change.date+' RBA 공식 '+actionLabel(change)+' 결정문'):sourceLink(ARCHIVE,'RBA 과거 공식 정책 발표 모음')}</div>`;
    document.getElementById('detail-drawer').innerHTML=`
      <div class="drawer-top"><span class="drawer-label">금리·채권·신용시장 / 호주</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
      <h1 class="drawer-title">호주 RBA 기준금리</h1>
      <p class="drawer-sub">🇦🇺 호주 · Cash Rate Target · ${connected?'RBA 공식 정책금리 적용일 이력':'공식 자료 연결 확인 중'}</p>
      <div class="detail-price" style="margin-bottom:18px"><strong>${connected?fmt(metric.value)+' <span style="font-size:15px;color:#8393aa">%</span>':'공식 연동 대기'}</strong></div>
      <div class="fed-policy-events">${pendingCard||meetingCard}${changeCard}</div>
      <div class="fed-asof"><span>③ 공식 정책금리 최신 기록일 (매일 관측일 아님)</span><b>${latest||'확인 중'}</b></div>
      <div class="detail-chart"><div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;padding:5px 12px 7px"><b>호주 기준금리 ${detailPeriod} 추이</b><span style="font-size:11px;color:#9cabbc">적용일 이력을 잇는 계단형 차트</span></div><div class="group" style="display:flex;flex-wrap:wrap;margin:6px 11px 10px">${periodButtons}</div>${connected?drawSteps(points,cutoff,windowEnd):'<div class="empty" style="padding:32px">RBA 공식 데이터 수집 후 표시됩니다. 시연 데이터는 사용하지 않습니다.</div>'}</div>
      <div class="drawer-section"><h3>어떤 금리인가요?</h3><p>호주중앙은행(RBA)이 결정하는 Cash Rate Target입니다. 실제 익일물 거래금리(AONIA)나 국채 수익률이 아닙니다. 결정에 따른 목표금리는 공식 적용일에 변경되며, 다음 변경 전까지 같은 목표가 유지됩니다.</p></div>
      <div class="drawer-section"><h3>회의 결과·금리 변경·날짜를 구분해 보세요</h3><p>① 최근 회의 결과는 RBA 공식 발표문에서만 판단합니다. ② 마지막 실제 금리 변경은 정책금리 적용일 이력에서 계산합니다. ③ 최신 공식 기록일은 동결 기록을 포함할 수 있으며, 마지막 실제 변경 적용일 및 거래일별 시세 관측일과 다릅니다. 금리가 동결돼도 계단형 차트는 같은 값을 유지합니다.</p></div>
      <div class="drawer-section"><h3>데이터 출처·날짜 기준</h3><p class="source-note">공식 출처: <a href="${source}" target="_blank" rel="noopener noreferrer">RBA Cash Rate Target</a>. JSON에는 RBA가 발표한 적용일 기록만 저장합니다. 선으로 이어진 날짜는 공식 발표에 따른 금리 유효기간을 표현한 것으로, 해당 날짜마다 별도 관측이 있었다는 의미는 아닙니다. 최신 공식 기록일 ${latest||'미확인'}.</p></div>
      <div class="drawer-actions"><button class="primary-btn" ${connected?'':'disabled'} onclick="addDetailToCompare('RBA')">＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
    document.getElementById('detail-cover').classList.add('open');document.body.style.overflow='hidden';
  };

  async function load(){
    try {
      const response=await window.mlOfficialFetch('data/rba_policy.json?ts='+Date.now(),{cache:'no-store'});
      if(!response.ok)throw Error('RBA official JSON not available (HTTP '+response.status+')');
      const j=await response.json();
      if(j.series!=='RBA_POLICY'||j.country!=='AU'||j.frequency!=='policy_effective_dates'||!Array.isArray(j.points)||j.points.length<20)
        throw Error('RBA series identifier or history length invalid');
      let previous='';
      for(const p of j.points){
        if(!p||!iso(p.date)||p.date<=previous||!Number.isFinite(p.value)||p.value<0||p.value>20)
          throw Error('RBA dates or policy rates invalid');
        previous=p.date;
      }
      const observedAsOf = j.observation_as_of || previous;
      if(j.observation_as_of && (!iso(j.observation_as_of)||j.observation_as_of<previous||dayMs(j.observation_as_of)>Date.now()+86400000))
        throw Error('RBA F1 observation date invalid');
      if(j.points[0].date>'2016-12-07'||j.as_of!==previous ||
          dayMs(previous)>Date.now()+86400000 || Date.now()-dayMs(observedAsOf)>(j.observation_as_of?35:185)*86400000)
        throw Error('RBA as_of, historical coverage or freshness invalid');
      if(j.last_change){
        const c=j.last_change;
        if(!iso(c.date)||c.date>j.as_of||!Number.isFinite(c.before)||!Number.isFinite(c.after)||
            !Number.isFinite(c.change_bp)||Math.abs((c.after-c.before)*100-c.change_bp)>.02)
          throw Error('RBA latest change inconsistent');
      }
      d.value=j.points.at(-1).value;d.series=j.points;d.real=true;d.asOf=j.as_of;
      d.rbaPolicy={connected:true,lastChange:j.last_change||null};
      loadMeeting();
      updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();status();
      if(window.MarketLensHomeOfficial?.refresh)window.MarketLensHomeOfficial.refresh();
      console.info('[Market Lens] RBA Cash Rate Target official connected',d.asOf,d.value+'%');
    }catch(err){
      d.real=false;d.series=undefined;d.rbaPolicy={connected:false};
      console.warn('[Market Lens] RBA official Cash Rate Target unavailable; no demo data:',err.message||err);
      // Leave the official-only compare option disabled; user-facing detail explains status.
      renderHome();renderSectors();status();
    }
  }
  load();
})();
