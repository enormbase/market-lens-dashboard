/* Market Lens V4.20 — detail chart zoom/pan/observation selection.
 * Display-only layer. Reads existing data; never fabricates observations.
 * Existing comparison, raw JSON, collectors and economic events remain unchanged.
 */
(function (root) {
  'use strict';
  const VERSION = 'V4.20';
  if (root.MarketLensDetailZoom) return;
  if (typeof root.openDetail !== 'function' || typeof root.drawChart !== 'function' ||
      typeof BY_ID === 'undefined' || typeof DETAIL_DAYS === 'undefined') {
    console.warn(VERSION + ': required Market Lens detail APIs not found');
    return;
  }
  const originalOpenDetail = root.openDetail;
  const originalDrawChart = root.drawChart;
  const originalCloseDetail = root.closeDetail;
  const DAY = 86400000;
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const ms = s => Date.parse(s + 'T00:00:00Z');
  const iso = t => new Date(t).toISOString().slice(0, 10);
  const real = n => typeof n === 'number' && Number.isFinite(n);
  const validDate = d => typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d);
  const state = {
    id: null, period: null, full: [], shown: [], zoom: null,
    tool: 'zoom', selected: null, drag: null, kind: 'normal'
  };

  function resetSelection() { state.selected = null; state.drag = null; }
  function bounds(rows) {
    return rows.length > 1 ? [ms(rows[0].date), ms(rows[rows.length - 1].date)] : null;
  }
  function filterRows(rows, zoom) {
    if (!zoom || rows.length < 2) return rows;
    const a = iso(zoom.start), b = iso(zoom.end);
    const result = rows.filter(p => p.date >= a && p.date <= b);
    const n = rows[0].vals.length;
    if (state.id === 'ECB' && state.kind === 'policy') {
      // ECB publishes effective-date CHANGES, not daily observations. During
      // a flat-rate interval there may be no changes inside the zoom window.
      // Derive the in-force rate at its boundaries for DISPLAY ONLY; never
      // append these boundary dates to the official dataset.
      const inForce = date => {
        let value = null;
        for (const row of rows) {
          if (row.date > date) break;
          if (real(row.vals[0])) value = row.vals[0];
        }
        return value;
      };
      if (!result.length || result[0].date !== a)
        result.unshift({date: a, vals: [inForce(a)]});
      if (result[result.length - 1].date !== b)
        result.push({date: b, vals: [inForce(b)]});
      return result;
    }
    if (!result.length || result[0].date !== a)
      result.unshift({date: a, vals: Array(n).fill(null)});
    if (result[result.length - 1].date !== b)
      result.push({date: b, vals: Array(n).fill(null)});
    return result;
  }
  function validRows(rows) { return rows.filter(p => p.vals.some(real)); }
  function fullBounds() { return bounds(state.full); }
  function visibleBounds() { return bounds(state.shown); }

  // The site's original drawChart remains responsible for normal detail SVGs.
  root.drawChart = function (el, ids, rows, mode, height, isDetail, seriesColors) {
    if (isDetail && el && el.id === 'detail-plot' && Array.isArray(rows) && rows.length > 1) {
      state.kind = 'normal';
      state.full = rows.slice();
      state.shown = filterRows(state.full, state.zoom);
      return originalDrawChart.call(this, el, ids, state.shown, mode, height, isDetail, seriesColors);
    }
    return originalDrawChart.apply(this, arguments);
  };

  function policyRows(id) {
    const d = BY_ID[id];
    if (!d || !d.real) return [];
    const source = id === 'FED' ? d.targetRange?.points
      : id === 'BOK' ? (d.bokPolicy?.connected ? d.bokPolicy.points : null)
      : d.series;
    if (!Array.isArray(source)) return [];
    const dates = source.filter(p => p && validDate(p.date) &&
      (id === 'FED' ? real(p.lower) && real(p.upper) && p.upper >= p.lower : real(p.value)))
      .slice().sort((a, b) => a.date.localeCompare(b.date));
    if (dates.length < 2) return [];
    if (id === 'RBA') {
      // Chart bounds are policy-in-force dates, not new daily observations.
      // Keep d.series as RBA-published effective-date events ONLY.
      const end = new Date().toISOString().slice(0,10);
      const cutoff = iso(ms(end) - (DETAIL_DAYS[detailPeriod] || 1828) * DAY);
      const earlier = dates.filter(p=>p.date<=cutoff).at(-1);
      const visible = dates.filter(p=>p.date>cutoff&&p.date<=end);
      const res = earlier?[{date:cutoff,vals:[earlier.value]}]:[{date:cutoff,vals:[null]}];
      for (const event of visible) res.push({date:event.date,vals:[event.value]});
      const last = dates.filter(p=>p.date<=end).at(-1);
      if (last && res.at(-1).date!==end) res.push({date:end,vals:[last.value]});
      return res;
    }
    if (id === 'ECB') {
      const end = new Date().toISOString().slice(0,10);
      const cutoff = iso(ms(end) - (DETAIL_DAYS[detailPeriod] || 1828) * DAY);
      const prior = dates.filter(p=>p.date<=cutoff).at(-1);
      const changes = dates.filter(p=>p.date>cutoff&&p.date<=end);
      const selected = prior?[{date:cutoff,vals:[prior.value]}]:[{date:cutoff,vals:[null]}];
      changes.forEach(p=>selected.push({date:p.date,vals:[p.value]}));
      const last = dates.filter(p=>p.date<=end).at(-1);
      if(last&&selected.at(-1).date!==end)selected.push({date:end,vals:[last.value]});
      return selected;
    }
    const end = dates[dates.length - 1].date;
    const cutoff = iso(ms(end) - (DETAIL_DAYS[detailPeriod] || 1828) * DAY);
    const n = id === 'FED' ? 2 : 1;
    const selected = dates.filter(p => p.date >= cutoff).map(p => ({
      date: p.date, vals: id === 'FED' ? [p.lower, p.upper] : [p.value]
    }));
    if (selected.length < 1 || selected[0].date !== cutoff)
      selected.unshift({date: cutoff, vals: Array(n).fill(null)});
    if (selected[selected.length - 1].date !== end)
      selected.push({date: end, vals: Array(n).fill(null)});
    return selected;
  }

  function markupPolicy() {
    const panel = document.querySelector('#detail-drawer .detail-chart');
    const oldSvg = panel && Array.from(panel.querySelectorAll('svg')).find(el => !el.closest('#ml-v420-toolbar'));
    if (!panel || !oldSvg || !state.zoom) return;
    const points = state.shown.filter(p => p.vals.some(real));
    if (!points.length) return;
    const from = ms(state.shown[0].date), until = ms(state.shown[state.shown.length - 1].date);
    const W = 790, H = 274, left = 46, right = 48, top = 18, bottom = 38;
    const pw = W - left - right, ph = H - top - bottom;
    const values = points.flatMap(p => p.vals.filter(real));
    const lo = Math.min(...values), hi = Math.max(...values);
    const pad = Math.max(0.16, (hi - lo) * 0.13);
    let ymin = Math.floor((lo - pad) * 4) / 4;
    let ymax = Math.ceil((hi + pad) * 4) / 4;
    if (ymax <= ymin) ymax = ymin + 0.5;
    const x = date => left + (ms(date) - from) / Math.max(DAY, until - from) * pw;
    const y = value => top + (ymax - value) / (ymax - ymin) * ph;
    let grid = '';
    for (let k = 0; k <= 4; k++) {
      const v = ymin + (ymax - ymin) * k / 4, yy = y(v);
      grid += '<line x1="' + left + '" x2="' + (W - right) + '" y1="' + yy +
        '" y2="' + yy + '" stroke="#e7edf6"/>';
      grid += '<text x="' + (left - 7) + '" y="' + (yy + 4) +
        '" text-anchor="end" font-size="11" fill="#8290a6">' + v.toFixed(2) + '</text>';
    }
    const short = (until - from) <= 184 * DAY;
    for (let k = 0; k <= 4; k++) {
      const tt = from + (until - from) * k / 4;
      const label = short ? iso(tt).slice(5).replace('-', '.') : iso(tt).slice(2, 7).replace('-', '.');
      const xx = left + k * pw / 4;
      grid += '<text x="' + xx + '" y="' + (H - 10) +
        '" text-anchor="middle" font-size="11" fill="#8d9cb2">' + label + '</text>';
    }
    let lines = '';
    const colors = state.id === 'FED' ? ['#16a883', '#1766df'] : ['#1766df'];
    for (let j = 0; j < colors.length; j++) {
      const observed = state.shown.filter(r => real(r.vals[j]));
      if (!observed.length) continue;
      let path = 'M' + x(observed[0].date).toFixed(2) + ' ' + y(observed[0].vals[j]).toFixed(2);
      for (let k = 1; k < observed.length; k++) {
        path += ' H' + x(observed[k].date).toFixed(2) + ' V' + y(observed[k].vals[j]).toFixed(2);
      }
      lines += '<path d="' + path + '" fill="none" stroke="' + colors[j] +
        '" stroke-width="2.65" stroke-linejoin="round"/>';
      const last = observed[observed.length - 1];
      lines += '<circle cx="' + x(last.date) + '" cy="' + y(last.vals[j]) +
        '" r="3.4" fill="' + colors[j] + '"/>';
    }
    const legend = state.id === 'FED'
      ? '<span style="color:#16a883">━</span> 하한 &nbsp; <span style="color:#1766df">━</span> 상한'
      : '<span style="color:#1766df">━</span> 정책금리';
    // Change only the chart's own SVG wrapper, not the decision cards, heading or sources.
    const container = oldSvg.parentElement;
    container.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H +
      '" style="display:block;width:100%;height:auto" aria-label="선택 날짜 구간의 공식 정책금리 계단형 차트">' +
      '<rect width="' + W + '" height="' + H + '" fill="white"/>' + grid + lines +
      '</svg><div class="ml-dz-policy-legend">' + legend + ' · 선택 구간</div>';
  }

  function geometry() {
    const panel = document.querySelector('#detail-drawer .detail-chart');
    const svg = panel && (panel.querySelector('#detail-plot svg') ||
      Array.from(panel.querySelectorAll('svg')).find(el => !el.closest('#ml-v420-toolbar')));
    if (!svg) return null;
    let area = svg.querySelector('#hover-area');
    const policy = state.kind !== 'normal';
    let left, top, width, height;
    if (!policy && area) {
      left = Number(area.getAttribute('x'));
      top = Number(area.getAttribute('y'));
      width = Number(area.getAttribute('width'));
      height = Number(area.getAttribute('height'));
    } else {
      left = state.zoom ? 46 : state.id === 'FED' ? 42 : state.id === 'BOK' ? 45 : 46;
      top = state.zoom ? 18 : state.id === 'FED' ? 16 : 18;
      const right = state.zoom ? 48 : state.id === 'FED' ? 48 : state.id === 'BOK' ? 46 : 47;
      width = 790 - left - right;
      height = 274 - top - (state.zoom ? 38 : 34);
      area = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      area.setAttribute('class', 'ml-dz-hit');
      area.setAttribute('x', left);
      area.setAttribute('y', top);
      area.setAttribute('width', width);
      area.setAttribute('height', height);
      area.setAttribute('fill', 'transparent');
      svg.appendChild(area);
    }
    if (![left, top, width, height].every(Number.isFinite) || width <= 0 || height <= 0) return null;
    return {svg, area, left, top, width, height, panel};
  }
  function frac(g, clientX) {
    const box = g.svg.getBoundingClientRect();
    const vb = g.svg.viewBox.baseVal;
    if (!box.width || !vb.width) return 0;
    return clamp(((vb.x + (clientX - box.left) / box.width * vb.width) - g.left) / g.width, 0, 1);
  }
  function dateAt(f) {
    const b = visibleBounds();
    return b ? b[0] + f * (b[1] - b[0]) : null;
  }
  function nearest(date) {
    const observed = validRows(state.shown);
    if (!observed.length) return null;
    const t = ms(date);
    let l = 0, r = observed.length - 1;
    while (l < r) {
      const mid = (l + r) >> 1;
      if (ms(observed[mid].date) < t) l = mid + 1;
      else r = mid;
    }
    return l > 0 && Math.abs(ms(observed[l - 1].date) - t) <= Math.abs(ms(observed[l].date) - t)
      ? observed[l - 1] : observed[l];
  }
  function valueDescription(row) {
    const d = BY_ID[state.id];
    const fmt = v => real(v) ? v.toLocaleString('ko-KR', {maximumFractionDigits: Math.max(2, Math.min(d?.digits || 2, 4))}) +
      ' ' + (d?.unit || '') : '관측 없음';
    if (state.id === 'FED') return '하한 ' + fmt(row.vals[0]) + ' / 상한 ' + fmt(row.vals[1]);
    return (d?.name || state.id) + ' ' + fmt(row.vals[0]);
  }
  function displaySelection(showTip) {
    const row = state.shown.find(p => p.date === state.selected);
    const g = geometryFromActive();
    const range = visibleBounds();
    if (!row || !g || !range) return;
    const x = g.left + (ms(row.date) - range[0]) / Math.max(DAY, range[1] - range[0]) * g.width;
    let line = g.svg.querySelector('.ml-dz-crosshair');
    if (!line) {
      line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      line.setAttribute('class', 'ml-dz-crosshair');
      line.setAttribute('y1', g.top);
      line.setAttribute('y2', g.top + g.height);
      line.setAttribute('stroke', '#547ab8');
      line.setAttribute('stroke-width', '1.4');
      line.setAttribute('stroke-dasharray', '4 4');
      line.setAttribute('pointer-events', 'none');
      g.svg.appendChild(line);
    }
    line.setAttribute('x1', x);
    line.setAttribute('x2', x);
    const status = document.getElementById('ml-v420-status');
    if (status) status.textContent = row.date + ' · ' + valueDescription(row);
    const tip = document.getElementById('ml-v420-tip');
    if (tip && showTip) {
      tip.textContent = row.date + ' · ' + valueDescription(row);
      tip.style.display = 'block';
      const box = g.svg.getBoundingClientRect();
      const vb = g.svg.viewBox.baseVal;
      const px = ((x - vb.x) / vb.width) * box.width;
      tip.style.left = clamp(px + 10, 5, Math.max(5, box.width - 230)) + 'px';
      tip.style.top = '8px';
    }
  }
  function geometryFromActive() { return state.geometry && state.geometry.svg.isConnected ? state.geometry : null; }
  function stepObservation(direction) {
    const dates = validRows(state.shown).map(p => p.date);
    if (!dates.length) return;
    const index = state.selected ? dates.indexOf(state.selected) : -1;
    const next = index < 0 ? (direction < 0 ? dates.length - 1 : 0) : clamp(index + direction, 0, dates.length - 1);
    state.selected = dates[next];
    displaySelection(true);
  }
  function rerender() { if (state.id) root.openDetail(state.id); }
  function zoomTo(t1, t2) {
    const lim = fullBounds();
    if (!lim) return;
    let start = Math.round(clamp(Math.min(t1, t2), lim[0], lim[1]) / DAY) * DAY;
    let end = Math.round(clamp(Math.max(t1, t2), lim[0], lim[1]) / DAY) * DAY;
    if (end - start < 2 * DAY) {
      const mid = (start + end) / 2;
      start = Math.max(lim[0], Math.round((mid - 3 * DAY) / DAY) * DAY);
      end = Math.min(lim[1], Math.round((mid + 3 * DAY) / DAY) * DAY);
    }
    if (end - start >= lim[1] - lim[0] || end <= start) state.zoom = null;
    else state.zoom = {start, end};
    resetSelection(); rerender();
  }
  function moveBy(fracOfWindow) {
    if (!state.zoom) return;
    const lim = fullBounds();
    if (!lim) return;
    const width = state.zoom.end - state.zoom.start;
    const shifted = Math.round((state.zoom.start + width * fracOfWindow) / DAY) * DAY;
    const start = clamp(shifted, lim[0], lim[1] - width);
    state.zoom = {start, end: start + width};
    resetSelection(); rerender();
  }
  function restore() {
    state.zoom = null;
    state.tool = 'zoom';
    resetSelection(); rerender();
  }
  const styleText = `
    #ml-v420-toolbar{display:flex;flex-direction:column;gap:7px;margin:8px 7px 12px;padding:9px 11px;border:1px solid #e4eaf4;border-radius:11px;background:#f9fbff;color:#4d607a;font-size:12px}
    #ml-v420-toolbar .mldz-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
    #ml-v420-toolbar .mldz-secondary{padding-top:7px;border-top:1px solid #e7edf6}
    #ml-v420-toolbar .mldz-group{display:inline-flex;gap:2px;align-items:center;background:#f0f3f9;padding:3px;border:1px solid #e7eaf1;border-radius:9px}
    #ml-v420-toolbar .mldz-label{padding:0 5px;color:#6d7c91;font-size:11px;white-space:nowrap}
    #ml-v420-toolbar button{display:inline-flex;gap:5px;align-items:center;justify-content:center;border:1px solid transparent;border-radius:7px;background:transparent;color:#3f5575;padding:7px 9px;font:inherit;cursor:pointer;white-space:nowrap;line-height:1}
    #ml-v420-toolbar button:hover:not(:disabled){background:#e0e9f8;color:#284b82}
    #ml-v420-toolbar button[aria-pressed=true]{background:#34568e;color:#fff}
    #ml-v420-toolbar button:disabled{opacity:.37;cursor:not-allowed}
    #ml-v420-toolbar button:focus-visible{outline:2px solid #1766df;outline-offset:2px}
    #ml-v420-toolbar .mldz-reset{border-color:#ccd9ed;background:#eef4fd;color:#365c91;font-weight:650}
    #ml-v420-toolbar .mldz-reset:hover:not(:disabled){background:#dae8fb}
    #ml-v420-toolbar .mldz-icon{width:14px;height:14px;flex:none;stroke:currentColor;stroke-width:1.9;fill:none;stroke-linecap:round;stroke-linejoin:round}
    #ml-v420-toolbar .mldz-arrow{min-width:30px;padding:7px}
    #ml-v420-toolbar .mldz-hint,#ml-v420-status{font-size:11px;color:#70829a;line-height:1.55;overflow-wrap:anywhere}
    #ml-v420-toolbar .mldz-window{font-weight:650;color:#47658b}
    #ml-v420-status{color:#526e95}
    #detail-drawer .detail-chart{position:relative}
    #detail-drawer .ml-dz-hit{cursor:crosshair;touch-action:none}
    #detail-drawer .ml-dz-drag{fill:#3b72d6;fill-opacity:.13;stroke:#3b72d6;stroke-width:1;stroke-dasharray:3 3;pointer-events:none}
    #detail-drawer .ml-dz-policy-legend{text-align:center;font-size:11px;color:#6b7c96;padding:3px 0 6px}
    #detail-drawer #ml-v420-tip{position:absolute;z-index:8;display:none;max-width:225px;pointer-events:none;padding:8px 10px;border-radius:8px;border:1px solid #e2e9f4;background:#fff;box-shadow:0 7px 18px #1a306428;font-size:11px;color:#3d5679;line-height:1.65}
    #detail-drawer #detail-plot .chart-tooltip{display:none!important}
  `;
  function makeToolbar(panel) {
    const bar = document.createElement('div');
    bar.id = 'ml-v420-toolbar';
    bar.setAttribute('role', 'toolbar');
    bar.setAttribute('aria-label', '상세차트 확대 및 관측일 탐색');
    const wrap = document.createElement('div');
    wrap.className = 'mldz-row';
    const second = document.createElement('div');
    second.className = 'mldz-row mldz-secondary';
    const icon = s => '<svg class="mldz-icon" viewBox="0 0 24 24" aria-hidden="true">' + s + '</svg>';
    const artwork = {
      zoom: icon('<circle cx="10.8" cy="10.8" r="7.3"/><path d="m16.3 16.3 5.1 5.1M10.8 7.5v6.6M7.5 10.8h6.6"/>'),
      pan: icon('<path d="M7 11V6a1.6 1.6 0 0 1 3.2 0v4M10.2 9V4.5a1.6 1.6 0 0 1 3.2 0V9M13.4 9V6a1.6 1.6 0 0 1 3.2 0v4.5M16.6 10a1.6 1.6 0 0 1 3.2 0v4.5M16.6 10a1.6 1.6 0 0 1 3.2 0v5.3c0 4.1-2.2 6.7-6.8 6.7h-2.5c-2.6 0-4-1.6-5.6-3.8l-2-2.9a1.8 1.8 0 0 1 2.9-2.1L7 14.5V11"/>'),
      left: icon('<path d="m15 18-6-6 6-6"/>'),
      right: icon('<path d="m9 18 6-6-6-6"/>'),
      reset: icon('<path d="M3 11a9 9 0 1 1 2.5 6.3"/><path d="M3 3v8h8"/>')
    };
    const group = (label) => {
      const div = document.createElement('div');
      div.className = 'mldz-group';
      if (label) {const n = document.createElement('span'); n.className = 'mldz-label'; n.textContent = label; div.appendChild(n);}
      return div;
    };
    const button = (action, name, symbol, groupKind) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.action = action;
      btn.innerHTML = artwork[symbol] + (name ? '<span>' + name + '</span>' : '');
      btn.title = name || (action === 'back' ? '이전 구간' : action === 'forward' ? '다음 구간' : action === 'prev' ? '이전 관측일' : '다음 관측일');
      btn.setAttribute('aria-label', btn.title);
      if (groupKind === 'tool') btn.setAttribute('aria-pressed', String(state.tool === action));
      if ((action === 'pan' || action === 'restore' || action === 'back' || action === 'forward') && !state.zoom) btn.disabled = true;
      if ((action === 'prev' || action === 'next') && !validRows(state.shown).length) btn.disabled = true;
      if (action === 'restore') btn.classList.add('mldz-reset');
      if (groupKind === 'move' || groupKind === 'observe') btn.classList.add('mldz-arrow');
      btn.addEventListener('click', () => {
        if (action === 'zoom' || action === 'pan') {
          state.tool = action; makeToolbar(panel);
          if (state.geometry?.area.isConnected)
            state.geometry.area.style.cursor = action === 'pan' && state.zoom ? 'grab' : 'crosshair';
          return;
        }
        if (action === 'restore') restore();
        else if (action === 'back' || action === 'forward') moveBy(action === 'back' ? -0.65 : 0.65);
        else stepObservation(action === 'prev' ? -1 : 1);
      });
      return btn;
    };
    const mouse = group('');
    mouse.appendChild(button('zoom', '구간 확대', 'zoom', 'tool'));
    mouse.appendChild(button('pan', '화면 이동', 'pan', 'tool'));
    wrap.appendChild(mouse);
    wrap.appendChild(button('restore', '전체로 복원', 'reset', 'restore'));
    const chunks = group('구간 이동');
    chunks.appendChild(button('back', '', 'left', 'move'));
    chunks.appendChild(button('forward', '', 'right', 'move'));
    second.appendChild(chunks);
    const days = group('관측일 이동');
    days.appendChild(button('prev', '', 'left', 'observe'));
    days.appendChild(button('next', '', 'right', 'observe'));
    second.appendChild(days);
    bar.appendChild(wrap);
    bar.appendChild(second);
    const text = document.createElement('div');
    text.className = 'mldz-hint';
    const span = document.createElement('span');
    span.className = 'mldz-window';
    span.textContent = state.zoom ? iso(state.zoom.start) + ' ~ ' + iso(state.zoom.end) : '선택 기간 전체';
    text.appendChild(span);
    text.appendChild(document.createTextNode(state.tool === 'pan' && state.zoom
      ? ' · 차트를 드래그해 이동 · 날짜는 ← → 키로 탐색'
      : ' · 드래그하여 확대 · 날짜 선택 후 ← → 키로 탐색'));
    bar.appendChild(text);
    const status = document.createElement('div');
    status.id = 'ml-v420-status';
    status.setAttribute('aria-live', 'polite');
    status.textContent = '관심 구간을 확대해 실제 관측일을 정확히 선택할 수 있습니다.';
    bar.appendChild(status);
    const old = document.getElementById('ml-v420-toolbar');
    if (old) old.replaceWith(bar);
    else {
      const period = panel.querySelector('.ml-detail-period');
      if (period) period.insertAdjacentElement('afterend', bar);
      else panel.prepend(bar);
    }
  }
  function dragRect(g) {
    let shape = g.svg.querySelector('.ml-dz-drag');
    if (!shape) {
      shape = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      shape.setAttribute('class', 'ml-dz-drag');
      shape.setAttribute('y', g.top);
      shape.setAttribute('height', g.height);
      g.svg.appendChild(shape);
    }
    return shape;
  }
  function attach() {
    const panel = document.querySelector('#detail-drawer .detail-chart');
    if (!panel || !state.full.length || !panel.querySelector('svg') || validRows(state.full).length < 2) return;
    makeToolbar(panel);
    const tip = document.createElement('div');
    tip.id = 'ml-v420-tip';
    panel.appendChild(tip);
    const g = geometry();
    if (!g) return;
    state.geometry = g;
    g.area.style.cursor = state.tool === 'pan' && state.zoom ? 'grab' : 'crosshair';
    if (state.kind !== 'normal') {
      const native = panel.querySelectorAll('.ml-fed-hover-tooltip');
      native.forEach(el => { el.style.display = 'none'; });
      g.area.addEventListener('mousemove', e => {e.stopPropagation(); e.stopImmediatePropagation();}, true);
    }
    g.area.addEventListener('pointerdown', e => {
      if (e.button !== 0 || e.pointerType === 'touch') return;
      e.preventDefault();
      const f = frac(g, e.clientX);
      state.drag = {id: e.pointerId, g, tool: state.tool, from: f, to: f,
        bounds: visibleBounds(), x0: e.clientX, x1: e.clientX};
    });
    g.area.addEventListener('pointermove', e => {
      if (state.drag) return;
      const t = dateAt(frac(g, e.clientX));
      if (t === null) return;
      const row = nearest(iso(Math.round(t / DAY) * DAY));
      if (row) { state.selected = row.date; displaySelection(true); }
    });
    g.area.addEventListener('pointerleave', () => {
      const tooltip = document.getElementById('ml-v420-tip');
      if (tooltip) tooltip.style.display = 'none';
    });
    if (state.selected) displaySelection(false);
  }
  function onMove(e) {
    const d = state.drag;
    if (!d || d.id !== e.pointerId) return;
    d.to = frac(d.g, e.clientX); d.x1 = e.clientX;
    if (d.tool !== 'zoom') return;
    const box = dragRect(d.g);
    const start = Math.min(d.from, d.to), end = Math.max(d.from, d.to);
    box.setAttribute('x', d.g.left + start * d.g.width);
    box.setAttribute('width', (end - start) * d.g.width);
  }
  function onUp(e) {
    const d = state.drag;
    if (!d || d.id !== e.pointerId) return;
    d.to = frac(d.g, e.clientX); d.x1 = e.clientX;
    state.drag = null;
    d.g.svg.querySelector('.ml-dz-drag')?.remove();
    if (Math.abs(d.x1 - d.x0) < 7 || !d.bounds) return;
    const diff = d.bounds[1] - d.bounds[0];
    if (d.tool === 'zoom') {
      zoomTo(d.bounds[0] + Math.min(d.from, d.to) * diff,
        d.bounds[0] + Math.max(d.from, d.to) * diff);
    } else if (state.zoom) {
      const delta = -(d.to - d.from) * diff;
      const lim = fullBounds(), width = state.zoom.end - state.zoom.start;
      const start = clamp(Math.round((state.zoom.start + delta) / DAY) * DAY,
        lim[0], lim[1] - width);
      state.zoom = {start, end: start + width};
      resetSelection(); rerender();
    }
  }

  root.openDetail = function (id) {
    const period = String(detailPeriod);
    if (state.id !== id || state.period !== period) {
      state.id = id;
      state.period = period;
      state.zoom = null;
      state.tool = 'zoom';
      resetSelection();
    }
    const res = originalOpenDetail.apply(this, arguments);
    if (id === 'FED' || id === 'BOK' || id === 'BOJ' || id === 'RBA' || id === 'ECB') {
      state.kind = 'policy';
      state.full = policyRows(id);
      state.shown = filterRows(state.full, state.zoom);
      if (state.zoom) markupPolicy();
    }
    const full = fullBounds();
    if (state.zoom && full) {
      const w = state.zoom.end - state.zoom.start;
      if (w >= full[1] - full[0]) state.zoom = null;
      else if (state.zoom.start < full[0] || state.zoom.end > full[1]) {
        const start = clamp(state.zoom.start, full[0], full[1] - w);
        state.zoom = {start, end: start + w};
      }
    }
    attach();
    return res;
  };
  root.closeDetail = function () {
    const result = originalCloseDetail.apply(this, arguments);
    if (!document.getElementById('detail-cover')?.classList.contains('open')) {
      state.id = null; state.zoom = null; state.tool = 'zoom';
      state.full = []; state.shown = []; resetSelection();
    }
    return result;
  };
  root.addEventListener('pointermove', onMove);
  root.addEventListener('pointerup', onUp);
  root.addEventListener('pointercancel', onUp);
  document.addEventListener('keydown', e => {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    if (!document.getElementById('detail-cover')?.classList.contains('open') || !state.id) return;
    if (document.getElementById('selector-backdrop')?.classList.contains('open')) return;
    if (e.target instanceof Element && e.target.closest('input,textarea,select,[contenteditable="true"]')) return;
    if (!state.selected) return;
    e.preventDefault();
    stepObservation(e.key === 'ArrowLeft' ? -1 : 1);
  });
  const style = document.createElement('style');
  style.setAttribute('data-marketlens-version', VERSION);
  style.textContent = styleText;
  document.head.appendChild(style);
  root.MarketLensDetailZoom = Object.freeze({
    version: VERSION,
    isShortZoom: rows => !!(state.zoom && Array.isArray(rows) && rows.length > 1 &&
      ms(rows[rows.length - 1].date) - ms(rows[0].date) <= 184 * DAY),
    getState: () => ({id: state.id, period: state.period,
      fullRows: state.full.length, shownRows: state.shown.length,
      zoom: state.zoom && [iso(state.zoom.start), iso(state.zoom.end)]})
  });
})(window);
