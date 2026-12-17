/* Market Lens: trustworthy two-date labels for the unified indicator list.
   Never substitutes a page-view time for an official observation date. */
(function(){
  'use strict';
  const FILES={
    BOK:'bok_rate.json',FED:'fed_target.json',RBA:'rba_policy.json',ECB:'ecb_dfr.json',ESTR:'estr.json',BUND10:'bund10.json',BOJ:'boj_policy.json',
    SPREAD_US:'curve_us.json', CURVE_US:'curve_us.json', CURVE_KR:'curve_kr.json', CURVE_JP:'curve_jp.json',
    SOFR:'sofr.json',EFFR:'effr.json',TONA:'tona.json',CD91:'cd91.json',CALL_KR:'call_kr.json',
    UST3M:'us3m.json',UST2:'us2y.json',UST5:'us5y.json',UST10:'us10y.json',UST30:'us30y.json',
    KTB2:'curve_kr.json',KTB3:'curve_kr.json',KTB5:'curve_kr.json',KTB10:'curve_kr.json',KTB30:'curve_kr.json',
    JGB2:'curve_jp.json',JGB5:'curve_jp.json',JGB10:'curve_jp.json',JGB30:'curve_jp.json',
    PBOC_ON:'pboc_overnight.json', PBOC:'pboc_7day.json', LPR1:'lpr_cn.json', LPR5:'lpr_cn.json', CGB10:'cgb10_chinabond.json'
  };
  let snapshot=null;
  const NOTICE='최신 데이터는 현재 확인 중이며, 기존 공식 데이터와 과거 시계열은 정상적으로 이용할 수 있습니다.';
  const api=()=>window.mlOfficialSnapshot;
  function dataIssue(d){if(!d?.real)return null;const file=sourceFile(d);if(!file)return null;const a=api(),info=snapshot?.files?.[file];
    if(a.retained(file)){const failure=a.failure(file)||'';return /^HTTP |Failed to fetch|NetworkError|Load failed|AbortError/i.test(failure)?'최신 자료 로드 실패':failure==='Older deployment snapshot'?'최신 데이터 갱신 확인 필요':'신규 자료 검증 실패';}
    if(!a.verified(file))return null;
    if(info?.collector_outcome==='failure')return '자료 수집 실패';
    if(info?.audit_ok===false)return '자료 검증 필요';
    if(info?.collector_outcome!=='success')return '최신 데이터 갱신 확인 필요';
    if(ageDays(snapshot.checked_at_kst)>3||ageDays(snapshot.checked_at_kst)<-0.1)return '최신 데이터 갱신 확인 필요';
    return null;
  }
  function lastSuccess(file){const stamp=api().record(file)?.lastSuccess;if(!stamp||!Number.isFinite(Date.parse(stamp)))return '';return '마지막 정상 갱신 확인 '+stamp.slice(0,10);}
  function issueMarkup(d){const label=dataIssue(d);if(!label)return '';const last=lastSuccess(sourceFile(d));return `<span class="ml-data-issue" style="display:block;white-space:normal;font-size:11px;color:#92621a;line-height:1.5">${last?'<span style="display:block;color:#65748a">'+last+'</span>':''}<span class="ml-checked ml-checked-${label==='자료 수집 실패'?'bad':'warn'}"><i aria-hidden="true"></i>${label}</span><span style="display:block">${NOTICE}</span></span>`;}
  window.mlOfficialDataNotice=issueMarkup;
  let fomcExpiryTimer=null;
  let fomcExpiryKey=null;
  let bokExpiryTimer=null;
  let bokExpiryKey=null;
  // ML_V4303_ECB_DECISION: independent expiry timer.
  let ecbExpiryTimer=null;
  let ecbExpiryKey=null;
  // ML_V4304_BOJ_DECISION: independent expiry timer.
  let bojExpiryTimer=null;
  let bojExpiryKey=null;
  // ML_V4305_RBA_DECISION: independent expiry timer.
  let rbaExpiryTimer=null;
  let rbaExpiryKey=null;

  // Refresh the badge once when the 24-hour notice expires.
  function scheduleFomcExpiry(stamp, remainingMs){
    if(fomcExpiryKey===stamp || typeof setTimeout!=='function')return;
    if(fomcExpiryTimer!==null && typeof clearTimeout==='function')
      clearTimeout(fomcExpiryTimer);
    fomcExpiryKey=stamp;
    fomcExpiryTimer=setTimeout(()=>{
      fomcExpiryTimer=null;
      fomcExpiryKey=null;
      if(typeof renderSectors==='function')renderSectors();
    },Math.max(1,Math.ceil(remainingMs)+50));
  }

  // Independent timer: BOK and FOMC notices may coexist.
  function scheduleBokExpiry(stamp, remainingMs){
    if(bokExpiryKey===stamp || typeof setTimeout!=='function')return;
    if(bokExpiryTimer!==null && typeof clearTimeout==='function')
      clearTimeout(bokExpiryTimer);
    bokExpiryKey=stamp;
    bokExpiryTimer=setTimeout(()=>{
      bokExpiryTimer=null;
      bokExpiryKey=null;
      if(typeof renderSectors==='function')renderSectors();
    },Math.max(1,Math.ceil(remainingMs)+50));
  }

  function scheduleEcbExpiry(stamp, remainingMs){
    if(ecbExpiryKey===stamp || typeof setTimeout!=='function')return;
    if(ecbExpiryTimer!==null && typeof clearTimeout==='function')
      clearTimeout(ecbExpiryTimer);
    ecbExpiryKey=stamp;
    ecbExpiryTimer=setTimeout(()=>{
      ecbExpiryTimer=null;
      ecbExpiryKey=null;
      if(typeof renderSectors==='function')renderSectors();
    },Math.max(1,Math.ceil(remainingMs)+50));
  }

  function scheduleBojExpiry(stamp, remainingMs){
    if(bojExpiryKey===stamp || typeof setTimeout!=='function')return;
    if(bojExpiryTimer!==null && typeof clearTimeout==='function')
      clearTimeout(bojExpiryTimer);
    bojExpiryKey=stamp;
    bojExpiryTimer=setTimeout(()=>{
      bojExpiryTimer=null;
      bojExpiryKey=null;
      if(typeof renderSectors==='function')renderSectors();
    },Math.max(1,Math.ceil(remainingMs)+50));
  }

  function scheduleRbaExpiry(stamp, remainingMs){
    if(rbaExpiryKey===stamp || typeof setTimeout!=='function')return;
    if(rbaExpiryTimer!==null && typeof clearTimeout==='function')
      clearTimeout(rbaExpiryTimer);
    rbaExpiryKey=stamp;
    rbaExpiryTimer=setTimeout(()=>{
      rbaExpiryTimer=null;
      rbaExpiryKey=null;
      if(typeof renderSectors==='function')renderSectors();
    },Math.max(1,Math.ceil(remainingMs)+50));
  }

  function sourceFile(d){
    if(d.officialFile)return d.officialFile;
    if(FILES[d.id])return FILES[d.id];
    if(/장단기\s*금리차|수익률곡선/.test(d.name||'')){
      return {US:'curve_us.json',KR:'curve_kr.json',JP:'curve_jp.json'}[d.region]||null;
    }
    return null;
  }
  function ageDays(ts){
    const t=Date.parse(ts||'');
    return Number.isFinite(t)?(Date.now()-t)/86400000:Infinity;
  }
  // ML_V43051_FOMC_PENDING: ordinary delay is not a fully verified meeting.
  window.mlRefreshBadge=function(d){
    const pending=d?.id==='FED'&&typeof validPendingFomc==='function'?validPendingFomc():d?.id==='ECB'?window.validPendingEcbMeeting?.():d?.id==='BOJ'?window.validPendingBojMeeting?.():d?.id==='BOK'?window.validPendingBokMeeting?.():d?.id==='RBA'?window.validPendingRbaMeeting?.():null;
    const issue=issueMarkup(d);if(issue)return issue;
    if(pending&&(!snapshot||!snapshot.files))return '<span class="ml-checked ml-checked-warn"><i aria-hidden="true"></i>'+(d.id==='FED'?'신규 금리 데이터 반영 대기 중':'저장된 공식 결정 · 재확인 중')+'</span>';
    if(!d||!d.real||!snapshot||!snapshot.files)return '';
    const file=sourceFile(d);
    const info=file&&snapshot.files[file];
    if(!info)return ''; // No unsupported claim for demo or unrecognized official series.
    const ok=window.mlOfficialSnapshot.verified(file)&&info.audit_ok===true && info.collector_outcome==='success';
    const elapsed=ageDays(snapshot.checked_at_kst);
    const recent=elapsed>=-0.1 && elapsed<=3;
    // ML_V43072: all meeting-based policy rates require independent
    // decision collection, stored audit and browser cross-check.
    // PBOC quarterly communications are not policy-rate decisions.
    const meetingFile={BOK:'bok_decision.json',FED:'fomc_decision.json',
      BOJ:'boj_decision.json',ECB:'ecb_decision.json',RBA:'rba_decision.json'}[d.id];
    const meetingStatus=meetingFile&&snapshot.files[meetingFile];
    const meetingVerified=!!meetingFile&&window.mlOfficialSnapshot.verified(meetingFile)&&meetingStatus?.audit_ok===true && meetingStatus.collector_outcome==='success';
    let meeting=null;
    if(meetingFile&&ok&&recent&&meetingVerified&&!pending){
      try{
        if(d.id==='BOK'&&typeof validLatestBokMeeting==='function')meeting=validLatestBokMeeting();
        if(d.id==='FED'&&typeof validLatestFomc==='function')meeting=validLatestFomc();
        if(d.id==='BOJ'&&typeof validLatestBojMeeting==='function')meeting=validLatestBojMeeting();
        if(d.id==='ECB'&&typeof validLatestEcbMeeting==='function')meeting=validLatestEcbMeeting();
        if(d.id==='RBA'&&typeof validLatestRbaMeeting==='function')meeting=validLatestRbaMeeting();
      }catch(_){meeting=null;}
    }
    const meetingPending=!!meetingFile&&!meeting;
    const healthy=ok && recent && !meetingPending;
    const stale=ok && (!recent || meetingPending);
    const type=healthy?'good':stale?'warn':info.collector_outcome==='failure'||info.audit_ok===false?'bad':'unknown';
    const date=/^\d{4}-\d{2}-\d{2}$/.test(snapshot.date_kst||'')?snapshot.date_kst:'';
    const shortDate=date?
      (Number(date.slice(0,4))===new Date().getFullYear()?'':Number(date.slice(0,4))+'년 ')+
      Number(date.slice(5,7))+'월 '+Number(date.slice(8,10))+'일':'';
    // Only a newly verified FOMC meeting may temporarily replace the
    // standard refresh badge. Keep the original audit/freshness safeguards.
    if(pending){
      const confirmed=ok&&recent&&meetingVerified;
      return `<span class="ml-checked ml-checked-warn" title="공식 결정과 공식 시계열은 별도입니다."><i aria-hidden="true"></i>${confirmed?'신규 금리 데이터 반영 대기 중':'저장된 공식 결정 · 재확인 중'}</span>`;
    }
    const latestFomc=healthy&&d.id==='FED'?meeting:null;
    const stamp=latestFomc?.first_verified_at_utc;
    const stampedAt=typeof stamp==='string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(stamp)
      ? Date.parse(stamp) : NaN;
    const ageMs=Date.now()-stampedAt;
    const newFomcVerified=Number.isFinite(stampedAt) &&
      ageMs>=0 && ageMs<24*60*60*1000;
    if(newFomcVerified)
      scheduleFomcExpiry(stamp,24*60*60*1000-ageMs);

    // A BOK decision is special ONLY when both the rate source and
    // the separate policy-decision collector passed the official audit.
    const latestBok=healthy&&d.id==='BOK'?meeting:null;
    const bokStamp=latestBok?.first_verified_at_utc;
    const bokStampedAt=typeof bokStamp==='string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(bokStamp)
      ? Date.parse(bokStamp) : NaN;
    const bokAgeMs=Date.now()-bokStampedAt;
    const newBokVerified=Number.isFinite(bokStampedAt) &&
      bokAgeMs>=0 && bokAgeMs<24*60*60*1000;
    if(newBokVerified)
      scheduleBokExpiry(bokStamp,24*60*60*1000-bokAgeMs);

    const latestEcb=healthy&&d.id==='ECB'?meeting:null;
    const ecbStamp=latestEcb?.first_verified_at_utc;
    const ecbStampedAt=typeof ecbStamp==='string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(ecbStamp)
      ? Date.parse(ecbStamp) : NaN;
    const ecbAgeMs=Date.now()-ecbStampedAt;
    const newEcbVerified=Number.isFinite(ecbStampedAt) &&
      ecbAgeMs>=0 && ecbAgeMs<24*60*60*1000;
    if(newEcbVerified)
      scheduleEcbExpiry(ecbStamp,24*60*60*1000-ecbAgeMs);

    const latestBoj=healthy&&d.id==='BOJ'?meeting:null;
    const bojStamp=latestBoj?.first_verified_at_utc;
    const bojStampedAt=typeof bojStamp==='string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(bojStamp)
      ? Date.parse(bojStamp) : NaN;
    const bojAgeMs=Date.now()-bojStampedAt;
    const newBojVerified=Number.isFinite(bojStampedAt) &&
      bojAgeMs>=0 && bojAgeMs<24*60*60*1000;
    if(newBojVerified)
      scheduleBojExpiry(bojStamp,24*60*60*1000-bojAgeMs);

    const latestRba=healthy&&d.id==='RBA'?meeting:null;
    const rbaStamp=latestRba?.first_verified_at_utc;
    const rbaStampedAt=typeof rbaStamp==='string' &&
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(rbaStamp)
      ? Date.parse(rbaStamp) : NaN;
    const rbaAgeMs=Date.now()-rbaStampedAt;
    const newRbaVerified=Number.isFinite(rbaStampedAt) &&
      rbaAgeMs>=0 && rbaAgeMs<24*60*60*1000;
    if(newRbaVerified)
      scheduleRbaExpiry(rbaStamp,24*60*60*1000-rbaAgeMs);

    const label=newFomcVerified?'새 FOMC 결정·발표문 확인 완료':
      newBokVerified?'새 한국은행 금통위 결정·발표문 확인 완료':
      newEcbVerified?'새 ECB 결정·발표문 확인 완료':
      newBojVerified?'새 BOJ 결정·발표문 확인 완료':
      newRbaVerified?'새 RBA 결정·발표문 확인 완료':
      healthy?'최종 갱신 확인 '+shortDate:
      stale?(recent&&meetingPending?'정책 결정문 갱신 확인 필요':'최종 점검 '+shortDate+' · 재확인 필요'):
      info.collector_outcome==='failure'?'자료 수집 실패':
      info.audit_ok===false?'자료 검증 필요':'확인 대기';
    const title=healthy?'자동수집 단계 정상 종료 및 저장된 JSON 품질 검사 통과. 실제 신규 관측치 발표나 원천 서버 직접 수신 여부를 보증하지 않습니다.':'자동수집 단계 실패·지연 또는 저장 JSON 검사 미완료. 이전 값이 유지될 수 있습니다.';
    return `<span class="ml-checked ml-checked-${type}" title="${title}"><i aria-hidden="true"></i>${label}</span>`;
  };
  // All detail variants pass through the common public entry point (including zoom rerenders).
  const previousOpen=window.openDetail;
  if(typeof previousOpen==='function')window.openDetail=function(id){const result=previousOpen.apply(this,arguments);const d=BY_ID[id],drawer=document.getElementById('detail-drawer');const notice=issueMarkup(d);if(drawer&&notice&&!drawer.querySelector('.ml-data-issue')){const anchor=drawer.querySelector('.drawer-title');if(anchor)anchor.insertAdjacentHTML('afterend',notice);}return result;};
  window.mlOfficialFetch('data/refresh_status.json?mlrefresh='+Date.now(),{cache:'no-store'})
    .then(r=>{if(!r.ok)throw new Error('freshness status absent');return r.json();})
    .then(data=>{
      if(data&&data.schema===1&&data.files&&typeof data.checked_at_kst==='string'){
        snapshot=data;
        if(typeof renderSectors==='function')renderSectors();
        if(typeof renderHome==='function')renderHome();
        if(typeof renderCompare==='function')renderCompare();
        window.MarketLensHomeOfficial?.refresh?.();
      }
    })
    .catch(()=>{/* No green dot when the status manifest is absent/unverified. */});
})();
