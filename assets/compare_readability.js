/* Market Lens V4.18.5: compare-chart readability (no changes to observations).
   Overlaid view keeps the existing axis planner. Split view reuses drawChart and
   the SAME aligned rows with a common time span, preserving tooltip behavior. */
(function(root){
  'use strict';
  const VERSION='V4.30.7.6';
  const currencyNames={KRW:'원',JPY:'엔',CNY:'위안',USD:'USD',EUR:'EUR',GBP:'GBP'};
  function displayUnit(id,rawUnit){
    const unit=String(rawUnit||'');
    const code=String(id||'').toUpperCase();
    // Currency pair ID uses BASEQUOTE (USDKRW -> KRW per 1 USD).
    if(/^[A-Z]{6}$/.test(code)){
      const base=code.slice(0,3),quote=code.slice(3);
      if(Object.prototype.hasOwnProperty.call(currencyNames,base)&&
         Object.prototype.hasOwnProperty.call(currencyNames,quote)){
        return currencyNames[quote]+'/'+base;
      }
    }
    if(code==='SAMSUNG'&&unit==='원')return '원/주';
    if(code==='NVIDIA'&&(unit==='달러'||unit==='USD'))return 'USD/주';
    return unit;
  }
  function axisUnit(axis,ids){
    const index=axis&&Array.isArray(axis.members)?axis.members[0]:-1;
    return displayUnit(index>=0?ids[index]:'',axis&&axis.unit);
  }
  function percentOutlier(ids,rows){
    if(!Array.isArray(ids)||ids.length<2||!Array.isArray(rows)||rows.length<2)return null;
    const start=rows[0]&&rows[0].vals;
    if(!Array.isArray(start))return null;
    const peaks=ids.map((id,i)=>{
      const b=rows.find(r=>r&&Array.isArray(r.vals)&&Number.isFinite(r.vals[i]))?.vals[i];
      if(!(typeof b==='number'&&Number.isFinite(b)&&Math.abs(b)>1e-9))return null;
      let peak=0;
      for(const r of rows){
        const v=r.vals&&r.vals[i];
        if(typeof v==='number'&&Number.isFinite(v))peak=Math.max(peak,Math.abs((v-b)/Math.abs(b)*100));
      }
      return peak;
    });
    const good=peaks.filter(v=>v!==null&&Number.isFinite(v));
    if(good.length<2)return null;
    const max=Math.max(...good),min=Math.min(...good);
    if(max<250||max/Math.max(min,1)<12)return null;
    return {maxPercent:max,ratio:max/Math.max(min,1),
      message:'선택한 지표의 상대변동률 차이가 커서 작은 변동률의 선이 평평하게 보일 수 있습니다. 분리 보기에서 각 지표의 흐름을 확인하세요. 금리의 변화폭은 bp도 함께 참고하세요.'};
  }
  function appendWarning(el,warning){
    if(!el||!warning)return;
    const box=document.createElement('div');
    box.className='ml-compare-pct-warning';
    box.setAttribute('role','note');
    box.style.cssText='margin:8px 4px 2px;padding:10px 12px;border:1px solid #f0dfb9;border-radius:8px;background:#fffbef;color:#765a27;font-size:12px;line-height:1.6';
    box.textContent=warning.message;
    el.appendChild(box);
  }
  // V4.19.8: all split panels share one reference date; absent dates remain absent.
  function wireSplitSync(el,ids,rows,mode,byId,colors){
    if(!rows.length)return;
    const charts=Array.from(el.querySelectorAll('.ml-compare-split-chart'));
    if(charts.length!==ids.length)return;
    const ts=rows.map(r=>Date.parse(r.date+'T00:00:00Z'));
    if(ts.some(n=>!Number.isFinite(n)))return;
    const first=ts[0],last=ts[ts.length-1],span=Math.max(1,last-first);
    // Match the visible chart's original-period baseline even after zoom.
    const bases=root.MarketLensCompareZoom?.baseline(ids,rows,false) ?? ids.map((_,i)=>{
      const found=rows.find(r=>Number.isFinite(r.vals[i]));
      return found?found.vals[i]:null;
    });
    const views=charts.map(chart=>({
      svg:chart.querySelector('svg'),area:chart.querySelector('#hover-area'),
      line:chart.querySelector('#hover-line'),tip:chart.querySelector('.chart-tooltip')
    }));
    if(views.some(v=>!v.svg||!v.area||!v.line||!v.tip))return;
    function nearest(t){
      let lo=0,hi=ts.length-1;
      while(lo<hi){const mid=(lo+hi)>>>1;if(ts[mid]<t)lo=mid+1;else hi=mid;}
      return lo>0&&Math.abs(ts[lo-1]-t)<Math.abs(ts[lo]-t)?lo-1:lo;
    }
    function render(index){
      views.forEach((v,j)=>{
        const left=Number(v.area.getAttribute('x'));
        const width=Number(v.area.getAttribute('width'));
        const x=left+(ts[index]-first)/span*width;
        v.line.setAttribute('x1',String(x));
        v.line.setAttribute('x2',String(x));
        v.line.setAttribute('opacity','1');
        const data=byId[ids[j]];
        const value=rows[index].vals[j];
        const observed=typeof value==='number'&&Number.isFinite(value);
        const digits=Math.max(0,Math.min(6,Number(data&&data.digits)||2));
        const formatted=observed?value.toLocaleString('ko-KR',{maximumFractionDigits:digits}):'해당 날짜 관측 없음';
        const baseline=bases[j];
        const pct=mode==='pct'&&observed&&Number.isFinite(baseline)&&Math.abs(baseline)>1e-9
          ?(value-baseline)/Math.abs(baseline)*100:null;
        const change=pct===null?'':' · '+(pct>=0?'+':'')+pct.toFixed(2)+'%';
        v.tip.textContent=rows[index].date+' · '+(data&&data.name||ids[j])+' : '+formatted+(observed?' '+(data&&data.unit||''):'')+change;
        v.tip.style.display='block';
        const bounds=v.svg.getBoundingClientRect();
        const viewWidth=v.svg.viewBox.baseVal.width||1010;
        v.tip.style.left=root.mlCompareTooltipLeft(v.tip,v.svg,x/viewWidth*bounds.width+10)+'px';
        v.tip.style.top=root.mlCompareTooltipTop(v.tip,v.svg,8)+'px';
      });
    }
    function clear(){
      views.forEach(v=>{v.line.setAttribute('opacity','0');v.tip.style.display='none';});
    }
    views.forEach(v=>{
      v.area.addEventListener('mousemove',event=>{
        const bounds=v.svg.getBoundingClientRect();
        if(!bounds.width)return;
        const viewWidth=v.svg.viewBox.baseVal.width||1010;
        const cursor=(event.clientX-bounds.left)/bounds.width*viewWidth;
        const left=Number(v.area.getAttribute('x'));
        const width=Number(v.area.getAttribute('width'))||1;
        const fraction=Math.max(0,Math.min(1,(cursor-left)/width));
        render(nearest(first+fraction*span));
      });
      v.area.addEventListener('mouseleave',clear);
    });
  }
  function renderSplit(el,ids,rows,mode,drawChart,byId,colors){
    if(!el||!Array.isArray(ids)||ids.length<2||ids.length>4||!Array.isArray(rows))return false;
    el.textContent='';
    const explain=document.createElement('div');
    explain.className='ml-compare-split-note';
    explain.style.cssText='padding:8px 8px 12px;font-size:12px;color:#6b7a92;line-height:1.6';
    explain.textContent='분리 보기: 각 지표가 자기 Y축 범위를 사용합니다. 각 차트의 선 높이로 절대적인 크기나 변화율 크기를 비교할 수 없습니다. 날짜축은 동일합니다.';
    el.appendChild(explain);
    ids.forEach((id,i)=>{
      const info=byId[id];
      const panel=document.createElement('section');
      panel.className='ml-compare-split-panel';
      panel.style.cssText='border-top:1px solid #e8ecf4;padding:10px 0 12px';
      const heading=document.createElement('div');
      heading.style.cssText='display:flex;align-items:center;gap:8px;padding:0 12px 7px;font-size:12px;font-weight:700';
      const dot=document.createElement('span');
      dot.style.color=colors[i];
      dot.textContent='●';
      const title=document.createElement('span');
      title.textContent=(info&&info.name||id)+' ('+displayUnit(id,info&&info.unit)+')';
      heading.append(dot,title);
      const chart=document.createElement('div');
      chart.className='chart-shell ml-compare-split-chart';
      chart.style.cssText='padding:0;min-height:200px';
      panel.append(heading,chart);
      el.appendChild(panel);
      // Preserve ALL aligned dates, including gaps; avoid fabricated observations.
      const single=rows.map(r=>({date:r.date,vals:[r.vals[i]]}));
      drawChart(chart,[id],single,mode,225,false,[colors[i]]);
    });
    wireSplitSync(el,ids,rows,mode,byId,colors);
    return true;
  }
  const api=Object.freeze({version:VERSION,displayUnit,axisUnit,percentOutlier,appendWarning,renderSplit});
  root.MarketLensCompareReadability=api;
  // The inline script may have rendered before this external helper was loaded.
  if(typeof renderCompare==='function'){
    try{renderCompare();}catch(err){console.warn('Compare readability refresh skipped:',err);}
  }
})(typeof window!=='undefined'?window:globalThis);
