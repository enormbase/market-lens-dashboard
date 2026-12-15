/* Market Lens V4.19.9 - comparison zoom/pan and exact observation keyboard navigation.
 * Pure presentation-layer extension. Does not write, synthesize, or forward-fill data.
 */
(function (root) {
  'use strict';
  const VERSION = 'V4.19.9';
  if (root.MarketLensCompareZoom) return;
  if (typeof root.renderCompare !== 'function' || typeof root.getAligned !== 'function') {
    console.warn(VERSION + ': comparison chart API is unavailable');
    return;
  }
  const originalRender = root.renderCompare;
  const originalAligned = root.getAligned;
  const DAY = 86400000;
  const state = {
    full: [], shown: [], fullIds: [], signature: null,
    zoom: null, tool: 'zoom', selectedDate: null,
    inRender: false, drag: null
  };
  const dateMs = d => Date.parse(d + 'T00:00:00Z');
  const iso = ms => new Date(ms).toISOString().slice(0, 10);
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  const real = v => typeof v === 'number' && Number.isFinite(v);
  const emptyRow = (date, n) => ({date, vals: Array(n).fill(null)});

  function fullRange() {
    if (state.full.length < 2) return null;
    return [dateMs(state.full[0].date), dateMs(state.full[state.full.length - 1].date)];
  }
  function filteredRows(full, zoom, n) {
    if (!zoom) return full;
    const start = iso(zoom.start), end = iso(zoom.end);
    const found = full.filter(r => r.date >= start && r.date <= end);
    if (!found.length || found[0].date !== start) found.unshift(emptyRow(start, n));
    if (found[found.length - 1].date !== end) found.push(emptyRow(end, n));
    return found;
  }
  // Get the same official observations as before. Only the displayed date window changes.
  root.getAligned = function(ids, span) {
    const full = originalAligned.apply(this, arguments);
    if (!state.inRender) return full; // Detail drawers are not affected by compare zoom.
    const signature = JSON.stringify([ids, span]);
    if (signature !== state.signature) {
      state.signature = signature;
      state.zoom = null;
      state.selectedDate = null;
      state.tool = 'zoom';
    }
    state.full = full;
    state.fullIds = ids.slice();
    const limits = fullRange();
    if (!limits || !state.zoom) state.zoom = null;
    else {
      const width = state.zoom.end - state.zoom.start;
      if (width >= limits[1] - limits[0] || width < DAY) state.zoom = null;
      else {
        state.zoom.start = clamp(state.zoom.start, limits[0], limits[1] - width);
        state.zoom.end = state.zoom.start + width;
      }
    }
    state.shown = filteredRows(full, state.zoom, ids.length);
    return state.shown;
  };

  // Keep the original 10Y/5Y/etc. percent baseline when zooming. No rebasing on zoom.
  function fullBaseline(ids) {
    return ids.map(id => {
      const pos = state.fullIds.indexOf(id);
      if (pos === -1) return null;
      const first = state.full.find(row => real(row.vals[pos]));
      return first ? first.vals[pos] : null;
    });
  }
  function baseline(ids, rows, isDetail) {
    if (!state.zoom || isDetail || !state.inRender) return null;
    return fullBaseline(ids);
  }
  function eligibleBase(id, index, rows) {
    if (!state.zoom || !state.inRender) return null;
    const b = fullBaseline([id])[0];
    return Number.isFinite(b) && Math.abs(b) > 1e-9;
  }
  function isShortZoom(rows) {
    return !!(state.zoom && Array.isArray(rows) && rows.length > 1 &&
      dateMs(rows[rows.length - 1].date) - dateMs(rows[0].date) <= 184 * DAY);
  }

  function zoomTo(start, end) {
    const limits = fullRange();
    if (!limits) return;
    let a = Math.floor(clamp(start, limits[0], limits[1]) / DAY) * DAY;
    let b = Math.ceil(clamp(end, limits[0], limits[1]) / DAY) * DAY;
    if (b - a < DAY) {
      const mid = (a + b) / 2;
      a = clamp(mid - 2 * DAY, limits[0], limits[1]);
      b = clamp(mid + 2 * DAY, limits[0], limits[1]);
    }
    if (b - a >= limits[1] - limits[0]) state.zoom = null;
    else state.zoom = {start: a, end: b};
    state.selectedDate = null;
    root.renderCompare();
  }
  function panByFraction(fraction) {
    if (!state.zoom) return;
    const limits = fullRange();
    if (!limits) return;
    const width = state.zoom.end - state.zoom.start;
    const a = clamp(state.zoom.start + width * fraction, limits[0], limits[1] - width);
    state.zoom = {start: a, end: a + width};
    state.selectedDate = null;
    root.renderCompare();
  }
  function resetZoom() {
    state.zoom = null;
    state.tool = 'zoom';
    state.selectedDate = null;
    root.renderCompare();
  }
  function chartNodes() {
    const rootChart = document.getElementById('compare-chart');
    if (!rootChart) return [];
    const split = Array.from(rootChart.querySelectorAll('.ml-compare-split-chart'));
    return split.length ? split : [rootChart];
  }
  function nodeGeometry(node) {
    const svg = node.querySelector('svg');
    const area = svg && svg.querySelector('#hover-area');
    if (!svg || !area) return null;
    const left = Number(area.getAttribute('x'));
    const width = Number(area.getAttribute('width'));
    if (!Number.isFinite(left) || !(width > 0)) return null;
    return {node, svg, area, left, width};
  }
  function fractionForClient(g, clientX) {
    const box = g.svg.getBoundingClientRect();
    const vb = g.svg.viewBox.baseVal;
    if (!box.width || !vb.width) return 0;
    const svgX = vb.x + (clientX - box.left) / box.width * vb.width;
    return clamp((svgX - g.left) / g.width, 0, 1);
  }
  function currentBounds() {
    const rows = state.shown;
    if (rows.length < 2) return null;
    return [dateMs(rows[0].date), dateMs(rows[rows.length - 1].date)];
  }
  function dateAtFraction(f) {
    const bounds = currentBounds();
    return bounds ? bounds[0] + f * (bounds[1] - bounds[0]) : null;
  }
  function observedRows() {
    return state.shown.filter(r => r.vals.some(real));
  }
  function nearestRow(date) {
    const rows = observedRows();
    if (!rows.length) return null;
    const t = dateMs(date);
    let lo = 0, hi = rows.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (dateMs(rows[mid].date) < t) lo = mid + 1;
      else hi = mid;
    }
    return lo && Math.abs(dateMs(rows[lo - 1].date) - t) <= Math.abs(dateMs(rows[lo].date) - t)
      ? rows[lo - 1] : rows[lo];
  }
  function selectedInfo(row, j, isPct) {
    const v = row.vals[j];
    if (!real(v)) return '관측 없음';
    const val = v.toLocaleString('ko-KR', {maximumFractionDigits: 4});
    if (!isPct) return val;
    const base = fullBaseline([state.fullIds[j]])[0];
    const pct = root.mlSignedPct ? root.mlSignedPct(v, base)
      : (real(base) && Math.abs(base) > 1e-9 ? (v - base) / Math.abs(base) * 100 : null);
    if (pct === null) return val + ' · % 계산 불가(시작값 0)';
    return val + ' · ' + (pct >= 0 ? '+' : '') + pct.toFixed(2) + '%';
  }
  function renderSelection() {
    const row = state.shown.find(r => r.date === state.selectedDate);
    const bounds = currentBounds();
    if (!row || !bounds) return;
    const charts = chartNodes();
    const isSplit = charts.length > 1;
    const isPct = !!document.querySelector('#mode-controls .mode-btn.active')?.textContent.includes('%');
    const titles = Array.from(document.querySelectorAll('#compare-chips .chip b')).map(e => e.textContent.trim());
    charts.forEach((node, k) => {
      const g = nodeGeometry(node);
      if (!g) return;
      const line = g.svg.querySelector('#hover-line');
      const tip = node.querySelector('.chart-tooltip');
      const idx = isSplit ? k : null;
      const x = g.left + (dateMs(row.date) - bounds[0]) / Math.max(DAY, bounds[1] - bounds[0]) * g.width;
      if (line) {
        line.setAttribute('x1', String(x));
        line.setAttribute('x2', String(x));
        line.setAttribute('opacity', '1');
      }
      if (tip) {
        tip.textContent = row.date + ' · ' +
          (idx === null
            ? state.fullIds.map((id, j) => (titles[j] || id) + ': ' + selectedInfo(row, j, isPct)).join(' / ')
            : (titles[idx] || state.fullIds[idx]) + ': ' + selectedInfo(row, idx, isPct));
        tip.style.display = 'block';
        const svgbox = g.svg.getBoundingClientRect();
        const vb = g.svg.viewBox.baseVal;
        const target = (x / vb.width) * svgbox.width + 10;
        tip.style.left = root.mlCompareTooltipLeft(tip,g.svg,target) + 'px';
        tip.style.top = root.mlCompareTooltipTop(tip,g.svg,8)+'px';
      }
    });
    const status = document.getElementById('ml-v4199-status');
    if (status) status.textContent = row.date + ' · ' +
      state.fullIds.map((id, i) => (titles[i] || id) + ' ' + selectedInfo(row, i, isPct)).join(' / ');
  }
  function stepDate(n) {
    const dates = observedRows().map(r => r.date);
    if (!dates.length) return;
    let idx = state.selectedDate ? dates.indexOf(state.selectedDate) : -1;
    if (idx < 0) idx = n < 0 ? dates.length : -1;
    state.selectedDate = dates[clamp(idx + n, 0, dates.length - 1)];
    renderSelection();
  }

  // V4.19.9.1 toolbar two-row layout: grouped controls, unchanged actions.
  const styleText = `
    #ml-v4199-toolbar {display:flex;flex-direction:column;gap:7px;margin:10px 0 9px;padding:9px 12px;background:#f9fbff;border:1px solid #e4eaf4;border-radius:11px;color:#4d607a;font-size:12px}
    #ml-v4199-toolbar .mlz-controls {display:flex;flex-direction:column;gap:7px}
    #ml-v4199-toolbar .mlz-row {display:flex;align-items:center;gap:9px;flex-wrap:wrap}
    #ml-v4199-toolbar .mlz-secondary {padding-top:7px;border-top:1px solid #e7edf6}
    #ml-v4199-toolbar .mlz-group {display:inline-flex;align-items:center;gap:2px;padding:3px;background:#f0f3f9;border:1px solid #e7eaf1;border-radius:9px;min-height:32px}
    #ml-v4199-toolbar .mlz-group-label {padding:0 7px 0 5px;color:#697b94;font-size:11px;white-space:nowrap}
    #ml-v4199-toolbar button {display:inline-flex;align-items:center;justify-content:center;gap:5px;border:1px solid transparent;background:transparent;color:#3f5575;padding:7px 9px;border-radius:7px;cursor:pointer;font:inherit;line-height:1;white-space:nowrap;transition:background .13s ease,color .13s ease}
    #ml-v4199-toolbar button:hover:not(:disabled) {background:#e0e9f8;color:#284b82}
    #ml-v4199-toolbar button[aria-pressed="true"] {background:#34568e;color:#fff;box-shadow:0 1px 3px rgba(25,48,87,.13)}
    #ml-v4199-toolbar button:disabled {opacity:.36;cursor:not-allowed}
    #ml-v4199-toolbar button:focus-visible {outline:2px solid #1766df;outline-offset:2px}
    #ml-v4199-toolbar .mlz-icon {width:14px;height:14px;flex:none;stroke:currentColor;stroke-width:1.9;fill:none;stroke-linecap:round;stroke-linejoin:round}
    #ml-v4199-toolbar .mlz-arrow {min-width:29px;padding:7px 6px}
    #ml-v4199-toolbar .mlz-reset {margin-left:3px;padding:8px 11px;border:1px solid #ccd9ed;background:#eef4fd;color:#365c91;border-radius:8px;font-weight:600}
    #ml-v4199-toolbar .mlz-reset:hover:not(:disabled) {background:#dae8fb;border-color:#a8c0e3}
    #ml-v4199-toolbar .mlz-info {display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-height:18px}
    #ml-v4199-toolbar .mlz-range {font-weight:600;color:#48688e;font-size:11px}
    #ml-v4199-toolbar .mlz-separator {color:#a2b0c5}
    #ml-v4199-toolbar .ml-v4199-hint {font-size:11px;color:#75869c}
    #ml-v4199-status {font-size:11px;color:#526e95;line-height:1.55;overflow-wrap:anywhere}
    .ml-v4199-range {fill:#3b72d6;fill-opacity:.15;stroke:#3b72d6;stroke-width:1;stroke-dasharray:3 3;pointer-events:none}
    @media (max-width:720px) {#ml-v4199-toolbar .mlz-row {gap:6px}#ml-v4199-toolbar .mlz-reset {margin-left:0}}
  `;
  function toolbar() {
    const chart = document.getElementById('compare-chart');
    if (!chart || !chart.querySelector('svg')) {
      document.getElementById('ml-v4199-toolbar')?.remove();
      return;
    }
    let bar = document.getElementById('ml-v4199-toolbar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'ml-v4199-toolbar';
      chart.parentNode.insertBefore(bar, chart);
    }
    const bounds = currentBounds();
    const rangeLabel = state.zoom && bounds ? iso(state.zoom.start) + ' ~ ' + iso(state.zoom.end) : '선택 기간 전체';
    bar.innerHTML = '';
    bar.setAttribute('role', 'toolbar');
    bar.setAttribute('aria-label', '비교차트 확대 및 관측일 탐색');

    // SVG icons are static UI assets; all values/observations remain unchanged.
    const icon = (paths) => '<svg class="mlz-icon" viewBox="0 0 24 24" aria-hidden="true">' + paths + '</svg>';
    const art = {
      zoom: icon('<circle cx="10.8" cy="10.8" r="7.3"/><path d="m16.3 16.3 5.1 5.1M10.8 7.5v6.6M7.5 10.8h6.6"/>'),
      pan: icon('<path d="M7 11V6a1.6 1.6 0 0 1 3.2 0v4M10.2 9V4.5a1.6 1.6 0 0 1 3.2 0V9M13.4 9V6a1.6 1.6 0 0 1 3.2 0v4.5M16.6 10a1.6 1.6 0 0 1 3.2 0v5.3c0 4.1-2.2 6.7-6.8 6.7h-2.5c-2.6 0-4-1.6-5.6-3.8l-2-2.9a1.8 1.8 0 0 1 2.9-2.1L7 14.5V11"/>'),
      left: icon('<path d="m15 18-6-6 6-6"/>'),
      right: icon('<path d="m9 18 6-6-6-6"/>'),
      reset: icon('<path d="M3 11a9 9 0 1 1 2.5 6.3"/><path d="M3 3v8h8"/>')
    };
    const makeGroup = (className, label) => {
      const group = document.createElement('div');
      group.className = 'mlz-group ' + className;
      if (label) {
        const name = document.createElement('span');
        name.className = 'mlz-group-label';
        name.textContent = label;
        group.appendChild(name);
      }
      return group;
    };
    const makeButton = (action, text, kind, symbol, ariaLabel) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.action = action;
      button.innerHTML = art[symbol] + (text ? '<span>' + text + '</span>' : '');
      button.setAttribute('aria-label', ariaLabel || text);
      button.title = ariaLabel || text;
      if (kind === 'tool') {
        button.setAttribute('aria-pressed', String(state.tool === action));
        if (action === 'pan' && !state.zoom) button.disabled = true;
      } else if ((kind === 'move' || kind === 'restore') && !state.zoom) button.disabled = true;
      else if (kind === 'observe' && !observedRows().length) button.disabled = true;
      if (kind === 'move' || kind === 'observe') button.classList.add('mlz-arrow');
      if (kind === 'restore') button.classList.add('mlz-reset');
      button.addEventListener('click', () => {
        if (action === 'zoom' || action === 'pan') {state.tool = action; toolbar();}
        else if (action === 'back') panByFraction(-0.65);
        else if (action === 'forward') panByFraction(0.65);
        else if (action === 'restore') resetZoom();
        else stepDate(action === 'prev' ? -1 : 1);
      });
      return button;
    };

    const controls = document.createElement('div');
    controls.className = 'mlz-controls';

    // Row 1: mouse interaction + return to the selected full date range.
    const primary = document.createElement('div');
    primary.className = 'mlz-row mlz-primary';
    const tools = makeGroup('mlz-tools', null);
    tools.appendChild(makeButton('zoom', '구간 확대', 'tool', 'zoom'));
    tools.appendChild(makeButton('pan', '화면 이동', 'tool', 'pan'));
    primary.appendChild(tools);
    primary.appendChild(makeButton('restore', '전체로 복원', 'restore', 'reset'));
    controls.appendChild(primary);

    // Row 2: move the visible period, or step the individual observation date.
    const secondary = document.createElement('div');
    secondary.className = 'mlz-row mlz-secondary';
    const moving = makeGroup('mlz-moving', '구간 이동');
    moving.appendChild(makeButton('back', '', 'move', 'left', '이전 구간으로 이동'));
    moving.appendChild(makeButton('forward', '', 'move', 'right', '다음 구간으로 이동'));
    secondary.appendChild(moving);
    const observation = makeGroup('mlz-observation', '관측일 이동');
    observation.appendChild(makeButton('prev', '', 'observe', 'left', '이전 관측일 선택'));
    observation.appendChild(makeButton('next', '', 'observe', 'right', '다음 관측일 선택'));
    secondary.appendChild(observation);
    controls.appendChild(secondary);
    bar.appendChild(controls);

    const info = document.createElement('div');
    info.className = 'mlz-info';
    const range = document.createElement('span');
    range.className = 'mlz-range';
    range.textContent = rangeLabel;
    info.appendChild(range);
    const sep = document.createElement('span');
    sep.className = 'mlz-separator';
    sep.textContent = '·';
    info.appendChild(sep);
    const hint = document.createElement('span');
    hint.className = 'ml-v4199-hint';
    hint.textContent = state.tool === 'pan' && state.zoom
      ? '차트를 드래그해 구간 이동 · 관측일은 ← → 키로 탐색'
      : '드래그로 확대 · 클릭 후 ← → 키로 관측일 탐색';
    info.appendChild(hint);
    bar.appendChild(info);

    const status = document.createElement('div');
    status.id = 'ml-v4199-status';
    status.setAttribute('aria-live', 'polite');
    status.textContent = state.zoom
      ? '%변동 기준은 확대 전 선택 기간의 최초 실제 관측값입니다.'
      : '관심 구간을 드래그해 확대하면 개별 관측일을 정확히 선택할 수 있어요.';
    bar.appendChild(status);
    chartNodes().forEach(node => {
      const geometry = nodeGeometry(node);
      if (geometry) geometry.area.style.cursor = state.tool === 'pan' && state.zoom ? 'grab' : 'crosshair';
    });
  }
  function makeRectangle(g) {
    let rectangle = g.svg.querySelector('.ml-v4199-range');
    if (!rectangle) {
      rectangle = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      rectangle.setAttribute('class', 'ml-v4199-range');
      rectangle.setAttribute('y', g.area.getAttribute('y'));
      rectangle.setAttribute('height', g.area.getAttribute('height'));
      rectangle.setAttribute('x', String(g.left));
      rectangle.setAttribute('width', '0');
      g.svg.appendChild(rectangle);
    }
    return rectangle;
  }
  function onPointerMove(e) {
    const drag = state.drag;
    if (!drag || drag.pointerId !== e.pointerId) return;
    drag.lastFraction = fractionForClient(drag.geometry, e.clientX);
    drag.lastX = e.clientX;
    if (drag.tool === 'zoom') {
      const rect = makeRectangle(drag.geometry);
      const a = Math.min(drag.startFraction, drag.lastFraction);
      const b = Math.max(drag.startFraction, drag.lastFraction);
      rect.setAttribute('x', String(drag.geometry.left + a * drag.geometry.width));
      rect.setAttribute('width', String((b - a) * drag.geometry.width));
    }
  }
  function onPointerUp(e) {
    const drag = state.drag;
    if (!drag || drag.pointerId !== e.pointerId) return;
    state.drag = null;
    const rectangle = drag.geometry.svg.querySelector('.ml-v4199-range');
    if (rectangle) rectangle.remove();
    const distance = Math.abs((drag.lastX ?? drag.startX) - drag.startX);
    if (distance < 7) return;
    const bounds = drag.bounds;
    if (drag.tool === 'zoom') {
      const a = bounds[0] + Math.min(drag.startFraction, drag.lastFraction) * (bounds[1] - bounds[0]);
      const b = bounds[0] + Math.max(drag.startFraction, drag.lastFraction) * (bounds[1] - bounds[0]);
      zoomTo(a, b);
    } else if (state.zoom) {
      const span = bounds[1] - bounds[0];
      const delta = -(drag.lastFraction - drag.startFraction) * span;
      const limits = fullRange();
      const width = state.zoom.end - state.zoom.start;
      const a = clamp(state.zoom.start + delta, limits[0], limits[1] - width);
      state.zoom = {start: a, end: a + width};
      state.selectedDate = null;
      root.renderCompare();
    }
  }
  function attach() {
    toolbar();
    const bounds = currentBounds();
    if (!bounds) return;
    chartNodes().forEach(node => {
      const g = nodeGeometry(node);
      if (!g) return;
      g.area.style.cursor = state.tool === 'pan' && state.zoom ? 'grab' : 'crosshair';
      g.area.addEventListener('pointerdown', e => {
        if (e.button !== 0 || !currentBounds() || (e.pointerType==='touch'&&node.classList.contains('ml-compare-scroll'))) return;
        e.preventDefault();
        const f = fractionForClient(g, e.clientX);
        state.drag = {
          pointerId: e.pointerId, geometry: g, tool: state.tool,
          bounds: currentBounds(), startFraction: f, lastFraction: f,
          startX: e.clientX, lastX: e.clientX
        };
      });
      g.area.addEventListener('pointermove', e => {
        if (state.drag) return;
        const t = dateAtFraction(fractionForClient(g, e.clientX));
        if (t === null) return;
        const row = nearestRow(iso(Math.round(t / DAY) * DAY));
        if (row) state.selectedDate = row.date;
      });
    });
    if (state.selectedDate) renderSelection();
  }
  root.renderCompare = function() {
    state.inRender = true;
    try {return originalRender.apply(this, arguments);}
    finally {state.inRender = false; attach();}
  };
  root.MarketLensCompareZoom = Object.freeze({version: VERSION, baseline, eligibleBase, isShortZoom, resetZoom});
  root.addEventListener('pointermove', onPointerMove);
  root.addEventListener('pointerup', onPointerUp);
  root.addEventListener('pointercancel', e=>{if(state.drag?.pointerId===e.pointerId){state.drag.geometry.svg.querySelector('.ml-v4199-range')?.remove();state.drag=null;}});
  document.addEventListener('keydown', e => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    if (!state.selectedDate || !document.getElementById('compare')?.classList.contains('active')) return;
    if (document.querySelector('#detail-cover.open, #selector-backdrop.open')) return;
    if (e.target.closest('input, textarea, select, [contenteditable="true"]')) return;
    e.preventDefault();
    stepDate(e.key === 'ArrowLeft' ? -1 : 1);
  });
  const style = document.createElement('style');
  style.setAttribute('data-marketlens-version', VERSION);
  style.textContent = styleText;
  document.head.appendChild(style);
  root.renderCompare();
})(window);
