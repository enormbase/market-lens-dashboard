/* Market Lens V4.22.0 — official-rate home snapshot, presentation-only.
 * Reads existing D/BY_ID. No sample rate can be labeled as official here.
 * Spreads/curves stay outside the comparison registry and open dedicated analysis.
 */
(() => {
  'use strict';
  if (window.MarketLensHomeOfficial) return;

  const overview = document.getElementById('overview-cards');
  const home = document.getElementById('home');
  if (!overview || !home || typeof BY_ID === 'undefined' || typeof D === 'undefined') {
    console.warn('Market Lens V4.22: home or registry unavailable; no UI changes made');
    return;
  }
  const parent = overview.closest('.section-panel');
  if (!parent || document.getElementById('ml-home-official')) return;

  const CSS = `
    #ml-home-official{margin:0 0 20px;padding:20px 23px 17px}
    #ml-home-official .ml-ho-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px;margin-bottom:14px}
    #ml-home-official h2{font-size:17px;font-weight:850;letter-spacing:-.4px;margin:0;color:#172a43}
    #ml-home-official .ml-ho-sub{font-size:11px;color:#8a99ae}
    #ml-home-official .ml-ho-countries{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
    #ml-home-official .ml-ho-country{border:1px solid #e6ebf3;border-radius:13px;padding:13px 14px 8px;min-width:0;background:#fbfcfe}
    #ml-home-official .ml-ho-country h3{font-size:13px;font-weight:830;margin:0 0 7px;color:#30496b}
    #ml-home-official .ml-ho-rate{width:100%;display:flex;justify-content:space-between;gap:9px;align-items:center;text-align:left;background:transparent;border:0;border-top:1px solid #ebeff5;padding:10px 0 9px;color:#273954}
    #ml-home-official button.ml-ho-rate{cursor:pointer}
    #ml-home-official button.ml-ho-rate:hover .ml-ho-name{color:#205eb2}
    #ml-home-official .ml-ho-name{font-size:12px;font-weight:730}
    #ml-home-official .ml-ho-value{font-size:13px;font-weight:820;white-space:nowrap;font-variant-numeric:tabular-nums}
    #ml-home-official .ml-ho-wait{font-size:10px;font-weight:650;color:#9aa6b6;white-space:nowrap}
    #ml-home-official .ml-ho-date{display:block;font-size:9px;color:#9aa7b6;font-weight:500;margin-top:3px}
    #ml-home-official .ml-ho-links{display:flex;flex-wrap:wrap;gap:7px;border-top:1px solid #edf0f5;margin-top:15px;padding-top:13px;align-items:center}
    #ml-home-official .ml-ho-links-label{font-size:11px;font-weight:750;color:#75869e;margin-right:3px}
    #ml-home-official .ml-ho-links button{border:1px solid #dce5f0;background:#fff;border-radius:8px;padding:7px 10px;font-size:11px;font-weight:750;color:#45658f;cursor:pointer}
    #ml-home-official .ml-ho-links button:hover{background:#eff5ff;border-color:#c3d6f3}
    #ml-home-official .ml-ho-foot{font-size:10px;line-height:1.65;color:#93a1b4;margin:11px 0 0}
    @media(max-width:1100px){#ml-home-official .ml-ho-countries{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @media(max-width:670px){#ml-home-official{padding:16px 13px}#ml-home-official .ml-ho-countries{grid-template-columns:1fr;gap:8px}}
  `;
  const style = document.createElement('style');
  style.id = 'ml-home-official-style';
  style.textContent = CSS;
  document.head.appendChild(style);

  const panel = document.createElement('section');
  panel.id = 'ml-home-official';
  panel.className = 'panel';
  panel.setAttribute('aria-label', '한·미·일·호주·유로존·중국 공식 금리 빠른 확인');
  parent.insertAdjacentElement('afterend', panel);

  const groups = [
    { country:'🇰🇷 한국', list:[['BOK','기준금리'],['CALL_KR','콜금리'],['CD91','CD금리 91일'],['KTB10','국고채 10년']] },
    { country:'🇺🇸 미국', list:[['FED','Fed 목표범위'],['EFFR','EFFR'],['SOFR','SOFR'],['UST10','국채 10년']] },
    { country:'🇯🇵 일본', list:[['BOJ','BOJ 정책금리'],['TONA','TONA'],['JGB10','국채 10년']] },
    { country:'🇦🇺 호주', list:[['RBA','RBA 기준금리']] },
    { country:'🇪🇺 유로존', list:[['ECB','ECB 예금금리'],['ESTR','€STR(무담보 익일물)'],['BUND10','독일 국채 10년']] },
    { country:'🇨🇳 중국', list:[['PBOC_ON','PBOC 익일물 역레포 (현행 정책금리)'],['LPR1','LPR 1년'],['LPR5','LPR 5년 이상'],['CGB10','국채 10년']] }
  ];
  const shortcuts = [
    ['curve','KR','한국 수익률곡선'],
    ['curve','US','미국 수익률곡선'],
    ['curve','JP','일본 수익률곡선'],
    ['spread','2Y','미국 10Y−2Y'],
    ['spread','3M','미국 10Y−3M']
  ];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt = (n, digits=2) => Number(n).toLocaleString('ko-KR', {
    minimumFractionDigits:digits, maximumFractionDigits:digits
  });
  const official = d => d && d.real === true && /^\d{4}-\d{2}-\d{2}$/.test(String(d.asOf || '')) && typeof d.value === 'number' && Number.isFinite(d.value);

  function formatRate(d) {
    if (d.id==='FED' && d.targetRange?.connected &&
        Number.isFinite(d.targetRange.lower) && Number.isFinite(d.targetRange.upper)) {
      return `${fmt(d.targetRange.lower)}~${fmt(d.targetRange.upper)}%`;
    }
    const digits = Number.isInteger(d.digits) ? Math.max(0, Math.min(4, d.digits)) : 2;
    return `${fmt(d.value,digits)}${d.unit==='%'?'%':' '+String(d.unit||'')}`;
  }

  function rateRow([id,label]) {
    const d = BY_ID[id];
    if (!official(d)) {
      return `<div class="ml-ho-rate"><span class="ml-ho-name">${esc(label)}</span><span class="ml-ho-wait">공식 자료 확인 필요 · —</span></div>`;
    }
    const current = formatRate(d);
    const badge=window.mlRefreshBadge?.(d)||'';
    const warning=badge.includes('ml-checked-good')?'':badge;
    return `<button class="ml-ho-rate" type="button" data-ml-ho-id="${esc(id)}" aria-label="${esc(d.name)} 상세 보기"><span class="ml-ho-name">${esc(label)}<small class="ml-ho-date">${(d.id==='RBA'||d.id==='ECB')?'적용일':'관측일'} ${esc(d.asOf)}</small>${warning}</span><span class="ml-ho-value">${esc(current)}</span></button>`;
  }
  function render() {
    const countryHTML = groups.map(g=>`<div class="ml-ho-country"><h3>${esc(g.country)}</h3>${g.list.map(rateRow).join('')}</div>`).join('');
    const shortcutsHTML = shortcuts.map(([type,key,label])=>`<button type="button" data-ml-ho-analysis="${esc(type)}" data-ml-ho-key="${esc(key)}">${esc(label)} ↗</button>`).join('');
    panel.innerHTML = `<div class="ml-ho-head"><h2>한·미·일·호주·유로존·중국 공식 금리 한눈에</h2><span class="ml-ho-sub">각 지표의 최신 공식 관측일 기준 · 동일 시각 아님</span></div><div class="ml-ho-countries">${countryHTML}</div><div class="ml-ho-links"><span class="ml-ho-links-label">전용 분석</span>${shortcutsHTML}</div><p class="ml-ho-foot">공식 연동이 확인된 금리만 표시합니다. 수익률곡선과 장단기 금리차는 비교차트가 아닌 전용 분석 화면으로 이동합니다.</p>`;
  }

  function showAnalysis(type,key) {
    // Reuse the existing dedicated analysis launcher. Never duplicate its registry entries.
    if (typeof goSector !== 'function') return;
    goSector(4);  // 금리·채권·신용시장
    let retries=0;
    function tryClick(){
      const rows=document.querySelectorAll('#catalog-list button[data-v410-type]');
      const found=Array.from(rows).find(el=>el.dataset.v410Type===type && el.dataset.v410Key===key);
      if(found){found.click();return;}
      if(retries++ < 6) requestAnimationFrame(tryClick);
      // If the launcher is absent, leave the user in the rate sector instead of showing a fake analysis.
    }
    requestAnimationFrame(tryClick);
  }

  panel.addEventListener('click', event=>{
    const rate=event.target.closest('button[data-ml-ho-id]');
    if(rate && BY_ID[rate.dataset.mlHoId]?.real && typeof openDetail==='function') {
      openDetail(rate.dataset.mlHoId);return;
    }
    const analysis=event.target.closest('button[data-ml-ho-analysis]');
    if(analysis) showAnalysis(analysis.dataset.mlHoAnalysis,analysis.dataset.mlHoKey);
  });

  const asof=home.querySelector('.home-header .asof');
  if (asof) asof.textContent='공식·시연 지표 혼합 · 관측일은 지표별로 확인';
  render();
  // Live connectors already re-render the existing home cards after loading.
  // Watch those cards and update this panel using the same D/BY_ID source.
  new MutationObserver(()=>render()).observe(overview,{childList:true});
  window.MarketLensHomeOfficial=Object.freeze({refresh:render,showAnalysis});
})();
