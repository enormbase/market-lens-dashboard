/* Market Lens — Bank of Korea policy-rate panel.
   Existing FED modal is the UI template; this panel uses ONE official base rate,
   not the US lower/upper range. ECOS observation dates are NOT meeting dates. */
(function(){ 'use strict';
 const POLICY_URL='https://www.bok.or.kr/portal/singl/baseRate/list.do?dataSeCd=01&menuNo=200656';
 let bokConfirmedMeeting=null,bokDecision=null;
 // ML_V43073: independent official schedule; never infer a policy decision from a calendar.
 let bokCalendar=null,bokCalendarStatus=null;
 const calendarSource='https://www.bok.or.kr/eng/main/contents.do?menuNo=400020';
 function bokCalDay(x){
   if(typeof x!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(x))return false;
   const t=Date.parse(x+'T00:00:00Z');return Number.isFinite(t)&&new Date(t).toISOString().slice(0,10)===x;
 }
 function bokCalToday(){return new Date(Date.now()+9*3600000).toISOString().slice(0,10);}
 function bokCalUrl(r){
   if(r?.source==='official HTML policy-setting schedule')return r.release_url===calendarSource?calendarSource:null;
   if(r?.source!=='official annual release PDF')return null;
   return /^https:\/\/www\.bok\.or\.kr\/eng\/bbs\/E0000634\/view\.do\?nttId=\d{4,15}&menuNo=400069$/.test(r.release_url||'')||/^https:\/\/www\.bok\.or\.kr\/eng\/bbs\/E0000627\/view\.do\?nttId=\d{4,15}&menuNo=400022$/.test(r.release_url||'')?r.release_url:null;
 }
 function bokCalUpcoming(info,today){
   if(info?.schema_version!==1||info.series!=='BOK_CALENDAR'||info.country!=='KR'||!bokCalDay(info.checked_on)||info.checked_on>today||!Array.isArray(info.calendars)||!info.calendars.length)return null;
   let previous=0, all=[];
   for(const r of info.calendars){
     const url=bokCalUrl(r);
     if(!url||!Number.isInteger(r.year)||r.year<=previous||r.year>Number(info.checked_on.slice(0,4))+1||!Array.isArray(r.dates)||r.dates.length!==8)return null;
     previous=r.year;
     let last='';const months=new Set();
     for(const day of r.dates){
       if(!bokCalDay(day)||Number(day.slice(0,4))!==r.year||day<=last||[0,6].includes(new Date(day+'T00:00:00Z').getUTCDay()))return null;
       last=day;months.add(day.slice(5,7));all.push({date:day,url});
     }
     if(months.size!==8)return null;
   }
   if(!info.calendars.some(r=>r.year===Number(info.checked_on.slice(0,4))))return null;
   const atCheck=all.find(r=>r.date>=info.checked_on);
   if((atCheck?.date??null)!==info.next_scheduled_decision_date||(atCheck?.url??null)!==info.next_schedule_url)return null;
   return {next:all.find(r=>r.date>=today)||null,checked:info.checked_on};
 }
 function bokCalendarMarkup(info,status,today){
   const value=bokCalUpcoming(info,today), next=value?.next;
   const stamp=Date.parse(status?.checked_at_kst||'');
   const age=(Date.now()-stamp)/86400000;
   const st=status?.files?.['bok_calendar.json'];
   const verified=!!(window.mlOfficialSnapshot.verified('bok_calendar.json')&&value&&status?.schema===1&&status.date_kst===value.checked&&Number.isFinite(age)&&age>=0&&age<=3&&st?.audit_ok===true&&st.collector_outcome==='success');
   const note=verified?'공식 일정 확인 '+value.checked:'저장된 공식 일정 · 갱신 확인 필요';
   if(!next)return `<p class="fed-event-desc">다음 회의 일정 확인 중</p><a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${calendarSource}">한국은행 공식 일정 ↗</a>`;
   return `<p class="fed-event-desc">다음 회의 예정일: <b>${safe(next.date)}</b> (한국시간) · ${safe(note)}</p><a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${safe(next.url)}">한국은행 공식 일정 ↗</a>`;
 }
 async function loadCalendar(){
   const read=async path=>{const r=await window.mlOfficialFetch(path+'?ts='+Date.now(),{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);return r.json();};
   const results=await Promise.allSettled([read('data/bok_calendar.json'),read('data/refresh_status.json')]);
   if(results[0].status==='fulfilled')bokCalendar=results[0].value;
   if(results[1].status==='fulfilled')bokCalendarStatus=results[1].value;
   if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='BOK')openDetail('BOK');
 }
 const formatDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s||'')?s:'—';
 function validOfficialMeeting(m,rate){
   if(!m||!['hike','cut','hold'].includes(m.action)||
      !/^\d{4}-\d{2}-\d{2}$/.test(m.date||'')||
      !Number.isFinite(m.before)||!Number.isFinite(m.after)||
      !Number.isFinite(m.change_bp)||
      Math.abs((m.after-m.before)*100-m.change_bp)>.01||
      Math.abs(m.after-rate)>.001||
      !/^https:\/\/www\.bok\.or\.kr\/portal\/bbs\/P0000559\/view\.do\?/.test(m.statement_url||''))return false;
   // Never call a manually confirmed old release the *latest* meeting indefinitely.
   const days=(Date.now()-Date.parse(m.date+'T00:00:00+09:00'))/86400000;
    // Show the last verified meeting with its actual date; never imply
   // that a failed collector proves no newer meeting was published.
   return days>=-1;
 }
 // ML_V43074B: pending announcement, not an ECOS observation.
 function validPending(metric){
   const p=bokDecision?.pending_meeting,m=bokConfirmedMeeting,r=metric?.bokPolicy;
   if(!p||!r?.connected||!m||!bokCalDay(p.date)||!bokCalDay(p.series_as_of)||p.date<=m.date||p.date>bokCalToday()||p.effective_date!==null||'first_verified_at_utc' in p)return null;
   const span=(a,b)=>(Date.parse(b)-Date.parse(a))/86400000;
   if(span(p.date,bokCalToday())>7||Math.abs(span(p.date,p.series_as_of))>7||p.series_as_of>r.asOf)return null;
   if(![p.before,p.after,p.change_bp].every(Number.isFinite)||[p.before,p.after].some(v=>v<0||v>20)||Math.abs(p.change_bp)>200||Math.abs((p.after-p.before)*100-p.change_bp)>.001||!(p.action==='hike'&&p.change_bp>0||p.action==='cut'&&p.change_bp<0)||Math.abs(m.after-p.before)>=.001||Math.abs(metric.value-p.before)>=.001)return null;
   if(!/^https:\/\/www\.bok\.or\.kr\/portal\/bbs\/P0000559\/view\.do\?nttId=\d{4,15}&menuNo=200690$/.test(p.statement_url||''))return null;
   if(!r.points.some(x=>x.date===p.series_as_of&&Math.abs(x.value-p.before)<.001)||r.points.some(x=>x.date>=m.date&&Math.abs(x.value-p.before)>=.001))return null;
   return p;
 }
 window.validPendingBokMeeting=()=>validPending(BY_ID.BOK);
 window.bokListStatus=function(metric){
   if(!metric?.bokPolicy?.connected)return {c:'price-flat',text:'연동 대기'};
   if(validPending(metric))return {c:'price-flat ml-fed-pending-observed',text:'최근 관측 금리'};
   const m=window.validLatestBokMeeting();
   return m?{c:m.action==='hike'?'price-up':m.action==='cut'?'price-down':'price-flat',text:m.action==='hike'?'인상':m.action==='cut'?'인하':'동결',note:'검증된 한국은행 공식 금통위 발표 결과'}:{c:'price-flat',text:'회의 확인 중'};
 };
 function stepChart(points){
   const cutoff=new Date(Date.parse(points.at(-1).date+'T00:00:00Z')-DETAIL_DAYS[detailPeriod]*86400000).toISOString().slice(0,10);
   const earlier=points.filter(p=>p.date<cutoff).at(-1);
   let p=points.filter(x=>x.date>=cutoff);
   if(earlier)p=[{date:cutoff,value:earlier.value},...p];
   if(p.length<2)return '<div class="empty" style="padding:45px 12px">선택한 기간의 공식 관측치가 부족합니다.</div>';
   const W=790,H=274,l=45,r=46,t=18,b=34,pw=W-l-r,ph=H-t-b;
   const rawLow=Math.min(...p.map(v=>v.value)),rawHigh=Math.max(...p.map(v=>v.value));
   const center=(rawHigh+rawLow)/2,span=Math.max(.4,rawHigh-rawLow+.2);
   const low=Math.floor((center-span/2)*4)/4,high=Math.ceil((center+span/2)*4)/4;
   const dateStart=Date.parse(p[0].date+'T00:00:00Z'),dateEnd=Date.parse(p.at(-1).date+'T00:00:00Z');
   const x=date=>l+(Date.parse(date+'T00:00:00Z')-dateStart)/Math.max(1,dateEnd-dateStart)*pw;
   const y=v=>t+ph-(v-low)/(high-low)*ph;
   let path=`M${x(p[0].date).toFixed(1)} ${y(p[0].value).toFixed(1)}`;
   for(let i=1;i<p.length;i++)if(Math.abs(p[i].value-p[i-1].value)>1e-8)
     path+=` H${x(p[i].date).toFixed(1)} V${y(p[i].value).toFixed(1)}`;
   path+=` H${x(p.at(-1).date).toFixed(1)}`;
   let grid='';
   for(let i=0;i<=4;i++){
     const val=low+(high-low)*i/4,yy=y(val);
     grid+=`<line x1="${l}" x2="${W-r}" y1="${yy}" y2="${yy}" stroke="#e7edf6"/><text x="${l-8}" y="${yy+4}" text-anchor="end" fill="#8290a6" font-size="11">${number(val,2)}</text>`;
   }
   for(let i=0;i<=4;i++){
     const idx=Math.round(i*(p.length-1)/4),date=p[idx].date,xx=x(date);
     grid+=`<text x="${xx}" y="${H-8}" fill="#8d9cb2" font-size="11" text-anchor="middle">${date.slice(2,7).replace('-','.')}</text>`;
   }
   return `<div style="padding:0 6px 6px"><svg class="ml-bok-policy-chart" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto" aria-label="한국은행 기준금리 ${detailPeriod} 공식 계단형 추이"><rect width="${W}" height="${H}" fill="white"/>${grid}<path d="${path}" stroke="#1766df" stroke-width="2.8" stroke-linejoin="round" fill="none"/><circle cx="${x(p.at(-1).date)}" cy="${y(p.at(-1).value)}" r="3.8" fill="#1766df"/></svg><div style="display:flex;justify-content:center;font-size:11px;color:#6b7c96"><span><b style="color:#1766df">━</b> 한국은행 기준금리 ${number(p.at(-1).value,2)}%</span></div></div>`;
 }
 function installHover(points){
   const panel=document.querySelector('#detail-drawer .detail-chart'),svg=panel?.querySelector('svg.ml-bok-policy-chart');
   if(!panel||!svg||!points.length)return;
   const tip=document.createElement('div');tip.className='ml-fed-hover-tooltip';panel.appendChild(tip);
   const cutoff=new Date(Date.parse(points.at(-1).date+'T00:00:00Z')-DETAIL_DAYS[detailPeriod]*86400000).toISOString().slice(0,10);
   const prior=points.filter(p=>p.date<cutoff).at(-1);
   const inRange=points.filter(p=>p.date>=cutoff);
   const data=prior?[{date:cutoff,value:prior.value},...inRange]:inRange;
   if(data.length<2)return;
   const ts=data.map(p=>Date.parse(p.date+'T00:00:00Z'));
   svg.addEventListener('mousemove',evt=>{
     const rect=svg.getBoundingClientRect();if(!rect.width)return;
     const relative=((evt.clientX-rect.left)/rect.width*790-45)/(790-45-46);
     const target=ts[0]+Math.min(1,Math.max(0,relative))*(ts.at(-1)-ts[0]);
     let a=0,b=ts.length-1;
     while(a<b){const m=(a+b+1)>>1;if(ts[m]<=target)a=m;else b=m-1;}
     tip.textContent=data[a].date+' · 기준금리 '+number(data[a].value,2)+'%';
     tip.style.display='block';tip.style.left=Math.max(8,Math.min(rect.width-260,evt.clientX-rect.left+12))+'px';tip.style.top='42px';
   });
   svg.addEventListener('mouseleave',()=>{tip.style.display='none'});
 }
 // Used by the existing catalog sparkline renderer (one step line, Fed style).
 window.bokSparkSVG=function(points){
   if(!Array.isArray(points)||points.length<2)return '';
   const cut=new Date(Date.parse(points.at(-1).date+'T00:00:00Z')-365*86400000).toISOString().slice(0,10);
   const earlier=points.filter(p=>p.date<cut).at(-1);
   const selected=points.filter(p=>p.date>=cut);
   const p=earlier?[{date:cut,value:earlier.value},...selected]:selected;
   if(p.length<2)return '';
   return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" aria-label="한국은행 기준금리 최근 1년 추이"><path d="${fedStepPoints(p,'value')}" stroke="#1766df" fill="none" stroke-width="2.3" stroke-linejoin="round"/></svg>`;
 };
 window.openBokPolicyDetail=function(d){
   const r=d.bokPolicy,connected=!!r?.connected;
   const meeting=connected?window.validLatestBokMeeting():null;
   const pending=validPending(d);
   const last=connected?r.lastChange:null;
   const meetingLabel=meeting?(meeting.action==='hike'?'금리 인상':meeting.action==='cut'?'금리 인하':'금리 동결'):'공식 회의 결과 재확인 중';
   const meetingColor=meeting?(meeting.change_bp>0?'price-up':meeting.change_bp<0?'price-down':'price-flat'):'price-flat';
   const bp=n=>(n>0?'+':'')+number(n,1)+'bp';
   const lastColor=last?(last.change_bp>0?'price-up':last.change_bp<0?'price-down':'price-flat'):'price-flat';
   const lastLabel=last?(number(Math.abs(last.change_bp)/100,2)+'%p '+(last.change_bp>0?'인상':'인하')):'변경 이력 확인 중';
   const matching=meeting&&last&&Math.abs(last.change_bp-meeting.change_bp)<.01&&
     Math.abs(Date.parse(last.date+'T00:00:00Z')-Date.parse(meeting.date+'T00:00:00Z'))<6*86400000;
   const meetingCard=`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 최근 검증된 공식 금통위 회의 결과</span><span class="fed-event-date">${meeting?safe(meeting.date):'발표문 확인 대기'}</span></div>
     <div class="fed-event-main"><strong>${meetingLabel}</strong><span class="fed-event-delta ${meetingColor}">${meeting?bp(meeting.change_bp):'—'}</span></div>
     <p class="fed-event-desc">${meeting?`한국은행 기준금리를 ${number(meeting.before,2)}%에서 ${number(meeting.after,2)}%로 ${meeting.action==='hold'?'유지':'조정'}한 공식 발표입니다. 확인된 발표 시점을 기준으로 하며 이후 회의는 별도 확인이 필요합니다.`:'최근 금통위의 동결·인상·인하 여부는 공식 통화정책방향 발표문에서만 확인합니다. 금리 수치가 같다는 이유만으로 최근 회의를 동결로 판정하지 않습니다.'}</p>
     ${meeting?`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${safe(meeting.statement_url)}">한국은행 공식 발표문 ↗</a>`:`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${POLICY_URL}">한국은행 공식 기준금리 이력 ↗</a>`}${bokCalendarMarkup(bokCalendar,bokCalendarStatus,bokCalToday())}</div>`;
   const pendingCard=pending?`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 신규 공식 한국은행 결정</span><span class="fed-event-date">${safe(pending.date)}</span></div><div class="fed-event-main"><strong>금리 ${pending.action==='hike'?'인상':'인하'}</strong><span class="fed-event-delta ${pending.action==='hike'?'price-up':'price-down'}">${bp(pending.change_bp)}</span></div><p class="fed-event-desc">${number(pending.before,2)}% → ${number(pending.after,2)}% · 적용일 별도 확인 필요</p><p class="fed-pending-notice">공식 발표 확인 기록 · 신규 금리 데이터 반영 대기 중. 현재 값과 차트는 ECOS 관측치 기준입니다.</p><a class="fed-event-link" href="${safe(pending.statement_url)}" target="_blank" rel="noopener noreferrer">한국은행 공식 발표문 ↗</a>${bokCalendarMarkup(bokCalendar,bokCalendarStatus,bokCalToday())}</div>`:'';
   const lastCard=`<div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막으로 실제 금리가 바뀐 때</span><span class="fed-event-date">${last?'관측 '+safe(last.date):'변경 이력 확인 중'}</span></div>
     <div class="fed-event-main"><strong>${lastLabel}</strong><span class="fed-event-delta ${lastColor}">${last?bp(last.change_bp):'—'}</span></div>
     <p class="fed-event-desc">${last?`${number(last.before,2)}% → ${number(last.after,2)}% · ECOS 시계열에서 금리가 달라진 첫 관측일입니다. 이 날짜는 금통위 결정일과 다를 수 있습니다.`:'시계열에서 최근 변경 이력을 계산할 수 없거나 공식 데이터 연결을 확인 중입니다.'}</p>
     ${matching?`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${safe(meeting.statement_url)}">관련 공식 의결 발표 ↗</a>`:''}</div>`;
   const chart=connected&&r.points.length>=2?stepChart(r.points):'<div class="empty" style="padding:35px 10px">ECOS 공식 금리 시계열 연동을 확인 중입니다. 임의의 차트를 표시하지 않습니다.</div>';
   document.getElementById('detail-drawer').innerHTML=`<div class="drawer-top"><span class="drawer-label">${safe(d.cat)} / 한국</span><button class="drawer-close" onclick="closeDetail()">×</button></div>
     <h1 class="drawer-title">한국은행 기준금리</h1>
     <p class="drawer-sub">🇰🇷 한국 · 한국은행 금융통화위원회 결정 · ${connected?'ECOS 722Y001 공식 시계열':'공식 데이터 연동 대기'}</p>
     <div class="detail-price" style="margin-bottom:18px"><strong>${connected?number(d.value,2)+' <span style="font-size:15px;color:#8393aa">%</span>':'공식 값 확인 중'}</strong></div>
     <div class="fed-policy-events">${pendingCard||meetingCard}${lastCard}</div>
     <div class="fed-asof"><span>③ 공식 금리 데이터 관측일</span><b>${connected?safe(r.asOf):'ECOS 연동 대기'}</b></div>
     <div class="detail-chart"><div style="display:flex;justify-content:space-between;gap:8px;padding:5px 12px 7px"><b>한국은행 기준금리 ${detailPeriod} 추이</b><span style="font-size:11px;color:#9cabbc">${connected?'한국은행 ECOS · 공식 관측치':'연동 전'}</span></div>${detailPeriodButtons()}${chart}</div>
     <div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>한국은행 금융통화위원회가 통화정책을 위해 결정하는 기준금리입니다. 미국 Fed처럼 상·하한 범위가 아니라 <b>하나의 금리(%)</b>로 표시합니다. 국고채 수익률과는 다른 정책금리입니다.</p></div>
     <div class="drawer-section"><h3>최근 결정과 금리 변경을 구분해 보세요</h3><p>① 최근 공식 발표문은 금리를 인상·인하·동결했는지를 알려줍니다. ② 마지막 실제 변경은 ECOS 금리값이 달라진 시점입니다. ③ 관측일은 ECOS 시계열의 마지막 날짜로, 회의일이나 발표일과 같지 않을 수 있습니다. 정책금리는 변화가 없을 때 차트가 평평한 계단처럼 나타납니다.</p></div>
     <div class="drawer-section"><h3>데이터 출처 및 기준</h3><p class="source-note">한국은행 ECOS 기준금리(722Y001 / 0101000, 일별)${connected?' · 관측일 '+safe(r.asOf):' · 연동 확인 중'}. <a target="_blank" rel="noopener noreferrer" href="https://ecos.bok.or.kr/">ECOS 원자료 ↗</a> · <a target="_blank" rel="noopener noreferrer" href="${POLICY_URL}">기준금리 변경 이력 ↗</a>. 금통위 발표문은 ECOS와 별도로 자동 검증합니다. 새 발표 검증에 실패하면 마지막으로 검증된 회의 기록을 유지하며, 해당 기록이 현재 발표된 최신 회의임을 보증하지는 않습니다.</p></div>
     <div class="drawer-actions"><button class="primary-btn" ${connected?'':'disabled title="공식 시계열 연동 후 비교 가능"'} onclick="addDetailToCompare('BOK')">＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
   document.getElementById('detail-cover').classList.add('open');document.body.style.overflow='hidden';
   if(connected)installHover(r.points);
 };
  // Read-only access for the verified 24-hour refresh notice.
  // The global catalog may be a lexical binding, not window.BY_ID.
  window.validLatestBokMeeting=function(){
    const d=(typeof BY_ID!=='undefined' && BY_ID)?BY_ID.BOK:null;
    if(!d||!d.bokPolicy?.connected||!Number.isFinite(d.value))return null;
    return !bokDecision?.pending_meeting&&validOfficialMeeting(bokConfirmedMeeting,d.value)?bokConfirmedMeeting:null;
  };

 async function load(){
   const d=BY_ID.BOK;
   if(!d)return;
   d.bokPolicy={connected:false};
   try{
     const resp=await window.mlOfficialFetch('data/bok_rate.json?ts='+Date.now(),{cache:'no-store'});
     if(!resp.ok)throw Error('ECOS 정책금리 JSON HTTP '+resp.status);
     const data=await resp.json();
     if(data.series!=='BOK'||data.country!=='KR'||!Array.isArray(data.points)||data.points.length<12)
       throw Error('공식 정책금리 JSON 식별/관측치 오류');
     let prior='',points=[];
     for(const row of data.points){
       if(!row||!/^\d{4}-\d{2}-\d{2}$/.test(row.date)||row.date<=prior||
          typeof row.value!=='number'||!Number.isFinite(row.value)||row.value<0||row.value>30)
         throw Error('정책금리 날짜 순서 또는 금리값 오류');
       points.push({date:row.date,value:row.value});prior=row.date;
     }
     if(data.as_of!==points.at(-1).date)throw Error('ECOS 관측일 불일치');
     const last=data.last_change;
     if(last&&(!/^\d{4}-\d{2}-\d{2}$/.test(last.date)||!Number.isFinite(last.change_bp)||
        !Number.isFinite(last.before)||!Number.isFinite(last.after)||
        Math.abs((last.after-last.before)*100-last.change_bp)>.02))
       throw Error('정책금리 변경 이력 불일치');
     // ECOS may report an unchanged rate on many consecutive days.
     d.value=points.at(-1).value;d.series=points;d.real=true;d.freq='일';d.asOf=data.as_of;
     d.bokPolicy={connected:true,asOf:data.as_of,lastChange:last||null,points};
     try{
       const mr=await window.mlOfficialFetch('data/bok_decision.json?ts='+Date.now(),{cache:'no-store'});
       if(mr.ok){const m=await mr.json();if(m.series==='BOK_MEETING'&&m.latest_confirmed){
          bokDecision=m;bokConfirmedMeeting=m.latest_confirmed;}
       if(validOfficialMeeting(bokConfirmedMeeting,d.value))d.bokMeetingStatus=bokConfirmedMeeting.action;}
     }catch(err){console.warn('BOK 금통위 공식 발표 스냅샷 확인 대기:',err.message||err)}
     updateOfficialCoverageBanner();renderHome();renderSectors();renderCompare();
     if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='BOK')openDetail('BOK');
     console.info('[Market Lens] ECOS 기준금리 공식 연동:',d.asOf,d.value+'%');
   }catch(err){
     console.warn('[Market Lens] 한국은행 기준금리 공식 자료 연동 대기 (시연값을 공식값으로 표시하지 않음):',err.message||err);
     updateOfficialCoverageBanner();renderHome();renderSectors();
     if(document.getElementById('detail-cover')?.classList.contains('open')&&detailId==='BOK')openDetail('BOK');
   }
 }
 load();
 loadCalendar();
})();
