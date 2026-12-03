/* Market Lens V4.18.1 — BOJ policy decision UI.
 * The current rate comes ONLY from validated BIS BOJ_POLICY data (V4.18).
 * The separate meeting record below is verified against BOJ source PDFs.
 * Never infer a meeting 'hold' from consecutive daily BIS rates.
 * Strictly stop calling the 2026-10-30 meeting latest after the next MPM.
 */
(() => {
  'use strict';
  const STATEMENT_URL='https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k261030a.pdf';
  const CHANGE_URL='https://www.boj.or.jp/en/mopo/mpmdeci/mpr_2026/k260918a.pdf';
  const ARCHIVE_URL='https://www.boj.or.jp/en/mopo/mpmdeci/state_2026/index.htm';
  const OPINIONS_URL='https://www.boj.or.jp/en/mopo/mpmsche_minu/opinion_2026/index.htm';
  const MINUTES_URL='https://www.boj.or.jp/en/mopo/mpmsche_minu/minu_2026/index.htm';
  const BIS_URL='https://data.bis.org/topics/CBPOL/BIS%2CWS_CBPOL%2C1.0/D.JP';
  // 2026-10-30 statement: hold at 1.25%, BOJ vote 8–1.
  // 2026-09-18 guideline: hike from 1.00% to 1.25%, effective 2026-09-24.
  const MEETING={date:'2026-10-30',action:'hold',before:1.25,after:1.25,changeBp:0,
                 nextMpmFinalDay:'2026-12-18'};
  const sourceLink=(url,label)=>`<a class="fed-event-link" target="_blank" rel="noopener noreferrer" href="${url}">${label} ↗</a>`;
  const jstDay=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  function verifiedRecentMeeting(d){
    return !!(d?.real&&Array.isArray(d.series)&&Number.isFinite(d.value)&&
              Math.abs(d.value-MEETING.after)<0.001&&
              d.asOf>=MEETING.date&&jstDay()<MEETING.nextMpmFinalDay);
  }
  window.bojListStatus=function(d){
    if(!d?.real)return {c:'price-flat',text:'연동 대기',note:'BIS 공식 정책금리 시계열 연동 전'};
    if(verifiedRecentMeeting(d))return {c:'price-flat',text:'동결',note:'BOJ 2026-10-30 공식 성명문 확인 · 목표 1.25%'};
    return {c:'price-flat',text:'회의 확인 중',note:'새 BOJ 통화정책회의 결과 확인 전에는 동결 여부를 추정하지 않습니다.'};
  };
  window.bojSparkSVG=function(points){
    if(!Array.isArray(points)||points.length<2)return '';
    const last=points.at(-1).date;
    const cutoff=new Date(Date.parse(last+'T00:00:00Z')-366*86400000).toISOString().slice(0,10);
    const prev=points.filter(p=>p.date<cutoff).at(-1);
    const visible=points.filter(p=>p.date>=cutoff);
    const p=prev?[{date:cutoff,value:prev.value},...visible]:visible;
    if(p.length<2)return '';
    // Reuse the same step-path convention as the Korean base-rate mini chart.
    return `<svg viewBox="0 0 130 40" preserveAspectRatio="none" aria-label="BOJ 정책금리 최근 1년 공식 추이"><path d="${fedStepPoints(p,'value')}" stroke="#1766df" fill="none" stroke-width="2.3" stroke-linejoin="round"/></svg>`;
  };
  function lastChange(points){
    if(!Array.isArray(points)||points.length<2)return null;
    for(let i=points.length-1;i>0;i--){
      const before=points[i-1].value,after=points[i].value;
      if(Math.abs(after-before)>0.00001)
        return {date:points[i].date,before,after,changeBp:(after-before)*100};
    }
    return null;
  }
  function shownPeriod(points){
    const last=points.at(-1),cutoff=new Date(Date.parse(last.date+'T00:00:00Z')-
      DETAIL_DAYS[detailPeriod]*86400000).toISOString().slice(0,10);
    const previous=points.filter(p=>p.date<cutoff).at(-1);
    const visible=points.filter(p=>p.date>=cutoff);
    return previous?[{date:cutoff,value:previous.value},...visible]:visible;
  }
  function stepChart(p){
    if(p.length<2)return '<div class="empty" style="padding:40px 14px">선택한 기간의 공식 관측치가 부족합니다.</div>';
    const W=790,H=274,L=46,R=47,T=18,B=38,PW=W-L-R,PH=H-T-B;
    const values=p.map(x=>x.value),mn=Math.min(...values),mx=Math.max(...values);
    let low=Math.floor((mn-.16)*4)/4,high=Math.ceil((mx+.16)*4)/4;
    if(high-low<.5){const mid=(low+high)/2;low=mid-.25;high=mid+.25;}
    const start=Date.parse(p[0].date+'T00:00:00Z'),end=Date.parse(p.at(-1).date+'T00:00:00Z');
    const x=s=>L+(Date.parse(s+'T00:00:00Z')-start)/Math.max(1,end-start)*PW;
    const y=v=>T+(high-v)/(high-low)*PH;
    let path=`M${x(p[0].date).toFixed(2)} ${y(p[0].value).toFixed(2)}`;
    for(let i=1;i<p.length;i++)if(Math.abs(p[i].value-p[i-1].value)>1e-8)
      path+=` H${x(p[i].date).toFixed(2)} V${y(p[i].value).toFixed(2)}`;
    path+=` H${x(p.at(-1).date).toFixed(2)}`;
    let grid='';
    for(let i=0;i<=4;i++){
      const value=low+(high-low)*i/4,yy=y(value);
      grid+=`<line x1="${L}" x2="${W-R}" y1="${yy}" y2="${yy}" stroke="#e8edf6"/>`+
        `<text x="${L-8}" y="${yy+4}" text-anchor="end" fill="#8290a6" font-size="11">${number(value,2)}</text>`;
    }
    for(let i=0;i<=4;i++){
      const xx=L+PW*i/4,day=new Date(start+(end-start)*i/4).toISOString().slice(2,10);
      grid+=`<text x="${xx}" y="${H-12}" text-anchor="middle" fill="#8290a6" font-size="11">${day}</text>`;
    }
    return `<div style="padding:0 6px 6px"><svg class="ml-boj-policy-chart" viewBox="0 0 ${W} ${H}" style="display:block;width:100%;height:auto" aria-label="BOJ 정책금리 ${detailPeriod} 계단형 추이"><rect width="${W}" height="${H}" fill="#fff"/>${grid}<path d="${path}" stroke="#1766df" stroke-width="2.7" stroke-linejoin="round" fill="none"/><circle cx="${x(p.at(-1).date)}" cy="${y(p.at(-1).value)}" r="3.8" fill="#1766df"/></svg><div style="text-align:center;font-size:11px;color:#6b7c96;margin-top:4px">● BOJ 정책금리 ${number(p.at(-1).value,2)}%</div></div>`;
  }
  function hoverChart(p){
    const panel=document.querySelector('#detail-drawer .detail-chart');
    const svg=panel?.querySelector('svg.ml-boj-policy-chart');if(!panel||!svg||p.length<2)return;
    const tip=document.createElement('div');tip.className='ml-fed-hover-tooltip';panel.appendChild(tip);
    const ts=p.map(x=>Date.parse(x.date+'T00:00:00Z'));
    svg.addEventListener('mousemove',evt=>{
      const rect=svg.getBoundingClientRect();if(rect.width<1)return;
      const pos=Math.max(0,Math.min(1,((evt.clientX-rect.left)/rect.width*790-46)/(790-46-47)));
      const target=ts[0]+pos*(ts.at(-1)-ts[0]);
      let a=0,b=ts.length-1;
      while(a<b){const m=(a+b+1)>>1;if(ts[m]<=target)a=m;else b=m-1;}
      tip.textContent=p[a].date+' · BOJ 정책금리 '+number(p[a].value,2)+'%';
      tip.style.display='block';tip.style.left=Math.max(8,Math.min(rect.width-270,evt.clientX-rect.left+12))+'px';tip.style.top='42px';
    });
    svg.addEventListener('mouseleave',()=>{tip.style.display='none';});
  }
  // Exact CSS/components used by Korean and US rate panels, but with BOJ-policy wording.
  function bojRateSummary(d,connected){
    if(!connected)return '<div class="ml-gov-rate"><div class="ml-gov-head"><span class="ml-gov-current-label">현재 정책금리</span><strong>공식 데이터 확인 중</strong></div></div>';
    const rows=d.series;
    const current=rows.at(-1),previous=rows.at(-2);
    const firstOfMonth=current.date.slice(0,7)+'-01';
    const prevMonthDate=new Date(firstOfMonth+'T00:00:00Z');prevMonthDate.setUTCDate(0);
    const prevMonthKey=prevMonthDate.toISOString().slice(0,7);
    const prior=rows.filter(r=>r.date<firstOfMonth).at(-1);
    const prevMonth=prior?.date.slice(0,7)===prevMonthKey?prior:null;
    const signed=(n,digits)=>(n>0?'+':'')+number(Math.abs(n)<1e-9?0:n,digits);
    function box(label,ref){
      if(!ref)return `<div class="ml-gov-change"><span class="ml-gov-label">${label}</span><b class="price-flat">—</b><small class="price-flat">자료 없음</small></div>`;
      const bp=(current.value-ref.value)*100;
      const pct=ref.value>0?(current.value-ref.value)/ref.value*100:null;
      const tone=bp>0?'price-up':bp<0?'price-down':'price-flat';
      return `<div class="ml-gov-change"><span class="ml-gov-label">${label}</span><b class="${tone}">${pct===null?'—':signed(pct,2)+'%'}</b><small class="${tone}">${signed(bp,1)}bp</small><span class="ml-gov-date">기준 ${safe(ref.date)}</span></div>`;
    }
    return `<div class="ml-gov-rate"><div class="ml-gov-head"><span class="ml-gov-current-label">현재 정책금리</span><strong>${number(current.value,2)}<small>%</small></strong></div>`+
      `<div class="ml-gov-grid">${box('직전 관측일 대비',previous)}${box('전월 말 대비',prevMonth)}</div>`+
      `<p class="ml-gov-foot">정책금리 자체의 상대변동률(%)과 금리 변화폭(bp)입니다. 투자수익률이 아니며, 전월 말은 지난달 마지막 공식 관측일을 기준으로 합니다. 기준금리가 0% 이하이면 상대변동률을 표시하지 않습니다.</p></div>`;
  }
  window.openBojPolicyDetail=function(d){
    const connected=!!(d?.real&&d.asOf&&Array.isArray(d.series)&&d.series.length>2&&
      d.series.at(-1).date===d.asOf&&Math.abs(d.series.at(-1).value-d.value)<1e-7);
    const current=connected?d.value:null;
    const confirmed=connected&&verifiedRecentMeeting(d);
    const change=connected?lastChange(d.series):null;
    const changeColor=change?(change.changeBp>0?'price-up':'price-down'):'price-flat';
    const changeLabel=change?(number(Math.abs(change.changeBp)/100,2)+'%p '+(change.changeBp>0?'인상':'인하')):'공식 변경 이력 확인 중';
    const signedBp=n=>(n>0?'+':'')+number(n,1)+'bp';
    const matchingSept=!!(change&&change.date>='2026-09-18'&&change.date<='2026-09-30'&&
      Math.abs(change.before-1.0)<0.001&&Math.abs(change.after-1.25)<0.001);
    const meetingCard=`<div class="fed-event latest"><div class="fed-event-head"><span class="fed-event-label">① 최근 공식 금융정책결정회의 결과</span><span class="fed-event-date">${confirmed?'2026-10-30':'최근 확인된 기록: 2026-10-30'}</span></div>`+
      `<div class="fed-event-main"><strong>${confirmed?'금리 동결':'최신 회의 결과 확인 중'}</strong><span class="fed-event-delta price-flat">${confirmed?'0.0bp':'—'}</span></div>`+
      `<p class="fed-event-desc">${confirmed?'BOJ 금융정책결정회의에서 무담보 익일물 콜금리가 약 1.25%를 유지하도록 결정했습니다. 이는 BOJ의 발표문에 근거한 회의 결정이며, BIS의 일별 관측치로 추정한 결과가 아닙니다.':'2026년 10월 30일 성명문을 마지막으로 직접 확인했습니다. 이후 회의가 열렸거나 금리 시계열과 불일치해 최신 동결·인상·인하 여부를 확인 중입니다.'}</p>`+
      `${sourceLink(STATEMENT_URL,'2026-10-30 BOJ 공식 성명문')}`+
      `</div>`;
    const lastCard=`<div class="fed-event"><div class="fed-event-head"><span class="fed-event-label">② 마지막으로 실제 정책금리가 바뀐 때</span><span class="fed-event-date">${change?'최초 변경 관측 '+safe(change.date):'확인 중'}</span></div>`+
      `<div class="fed-event-main"><strong>${changeLabel}</strong><span class="fed-event-delta ${changeColor}">${change?signedBp(change.changeBp):'—'}</span></div>`+
      `<p class="fed-event-desc">${change?number(change.before,2)+'% → '+number(change.after,2)+'% · BIS 정책금리 시계열상 금리가 처음 달라진 관측일입니다. 실제 회의 결정일과 적용일은 다를 수 있습니다.':'BIS 공식 금리 시계열의 변경 이력을 확인하고 있습니다.'}</p>`+
      `${matchingSept?sourceLink(CHANGE_URL,'2026-09-18 BOJ 인상 결정문 (9월 24일 적용)'):sourceLink(ARCHIVE_URL,'BOJ 과거 공식 정책 발표 모음')}`+
      `</div>`;
    const p=connected?shownPeriod(d.series):[];
    document.getElementById('detail-drawer').innerHTML=`<div class="drawer-top"><span class="drawer-label">${safe(d.cat)} / 일본</span><button class="drawer-close" onclick="closeDetail()">×</button></div>`+
      `<h1 class="drawer-title">일본은행 BOJ 정책금리</h1>`+
      `<p class="drawer-sub">🇯🇵 일본 · 금융정책결정회의(MPM) · ${connected?'BIS 공식 일별 정책금리':'공식 금리 시계열 확인 중'}</p>`+
      bojRateSummary(d,connected)+
      `<div class="fed-policy-events">${meetingCard}${lastCard}</div>`+
      `<div class="fed-asof"><span>③ 공식 정책금리 데이터 관측일</span><b>${connected?safe(d.asOf):'연동 확인 중'}</b></div>`+
      `<div class="detail-chart"><div style="display:flex;justify-content:space-between;gap:8px;padding:5px 12px 7px"><b>BOJ 정책금리 ${detailPeriod} 추이</b><span style="font-size:11px;color:#9cabbc">BIS · BOJ 보고 정책금리</span></div>${detailPeriodButtons()}${connected?stepChart(p):'<div class="empty" style="padding:35px 12px">공식 시계열 연결을 확인 중입니다. 시연 차트를 표시하지 않습니다.</div>'}</div>`+
      `<div class="drawer-section"><h3>이 지표는 무엇인가요?</h3><p>일본은행이 금융정책결정회의에서 정하는 단기 정책금리 목표입니다. 미국 Fed의 목표범위가 아닌 단일 금리(%)로 표시합니다. TONA는 시장에서 실제 거래된 무담보 익일물 콜금리이므로 구분해서 봐야 합니다.</p></div>`+
      `<div class="drawer-section"><h3>성명문과 의견·회의록의 차이</h3><p>성명문은 회의의 정책 결정을 발표하는 문서입니다. 주요 의견(Summary of Opinions)은 위원들 견해를 나중에 공개하며, 회의록(Minutes)은 별도 일정에 따라 더 늦게 발표됩니다. <a href="${OPINIONS_URL}" target="_blank" rel="noopener noreferrer">BOJ 주요 의견 ↗</a> · <a href="${MINUTES_URL}" target="_blank" rel="noopener noreferrer">BOJ 회의록 ↗</a></p></div>`+
      `<div class="drawer-section"><h3>회의 결과·변경 이력·관측일</h3><p>①은 확인된 BOJ 성명문에 따른 회의 결과, ②는 BIS 금리 시계열에서 마지막으로 값이 달라진 관측일, ③은 최신 일별 시계열의 관측일입니다. 세 날짜는 다를 수 있습니다. 2026년 12월 18일 회의 이후에는 새 성명문이 별도로 검증될 때까지 이전 회의를 최신이라고 표시하지 않습니다.</p></div>`+
      `<div class="drawer-section"><h3>공식 출처</h3><p class="source-note">BOJ 정책결정 발표: ${sourceLink(ARCHIVE_URL,'BOJ 금융정책 성명문 목록')} · 정책금리 수치: ${sourceLink(BIS_URL,'BIS WS_CBPOL D.JP')} ${connected?' · 관측일 '+safe(d.asOf):''}. BOJ 회의 결과를 일별 시계열만으로 판정하지 않습니다.</p></div>`+
      `<div class="drawer-actions"><button class="primary-btn" ${connected?'':'disabled title="공식 시계열 연결 후 비교 가능"'} onclick="addDetailToCompare('BOJ')">＋ 비교차트에 추가</button><button class="secondary-btn" onclick="closeDetail()">목록으로 돌아가기</button></div>`;
    document.getElementById('detail-cover').classList.add('open');
    document.body.style.overflow='hidden';
    if(connected&&p.length>1)hoverChart(p);
  };
})();
