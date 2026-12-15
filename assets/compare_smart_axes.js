/* Market Lens V4.18.4: metadata-driven raw compare-axis planner.
   Does not mutate original observations, catalog or % change rendering. */
(function(root){
  'use strict';
  function medianMagnitude(values, multiplier){
    const a=values.filter(v=>typeof v==='number'&&Number.isFinite(v)&&v!==0)
      .map(v=>Math.abs(v*multiplier)).sort((a,b)=>a-b);
    if(!a.length)return null;
    return a[Math.floor(a.length/2)];
  }
  function getInfo(id, byId, registry){
    const d=byId[id];
    const meta=registry&&typeof registry.get==='function'?registry.get(id):null;
    if(!d)return null;
    const usable=!!(meta&&meta.autoCommonAxis&&!meta.needsMetadataReview&&
      meta.axisGroup&&typeof meta.baseUnit==='string'&&
      Number.isFinite(meta.toBaseMultiplier)&&meta.toBaseMultiplier>0);
    const factor=usable?meta.toBaseMultiplier:1;
    return {id,key:usable?meta.axisGroup:'solo|'+id,unit:String(d.unit||''),factor,
      dimension:meta&&meta.unitDimension||'unknown',
      needsReview:!usable,displayFactor:factor};
  }
  function plan(ids,byId,rawDatasets,registry){
    if(!Array.isArray(ids)||!ids.length||ids.length>4||!Array.isArray(rawDatasets)||ids.length!==rawDatasets.length)return null;
    const axes=[],axisOf=[],factors=[],converted=[];
    ids.forEach((id,i)=>{
      const info=getInfo(id,byId,registry);
      if(!info)throw Error('Unknown compare ID: '+id);
      const values=(rawDatasets[i]||[]).map(v=>typeof v==='number'&&Number.isFinite(v)?v*info.factor:null);
      const magnitude=medianMagnitude(rawDatasets[i]||[],info.factor);
      // Same semantic group, but widely different scales: avoid flattening one series.
      let idx=axes.findIndex(a=>a.key===info.key && (
        magnitude===null||a.magnitudes.every(m=>
        Math.max(magnitude,m)/Math.max(Math.min(magnitude,m),1e-12)<=30)));
      if(idx<0){idx=axes.length;axes.push({key:info.key,unit:info.unit,displayFactor:info.displayFactor,
        dimension:info.dimension,
        members:[],magnitudes:[],range:[0,1],colorIndex:i,review:info.needsReview});}
      if(magnitude!==null)axes[idx].magnitudes.push(magnitude);
      axes[idx].members.push(i);axisOf.push(idx);factors.push(info.factor);converted.push(values);
    });
    // Keep the established ratio-axis preference, then distribute remaining axes.
    const slots=['inner-left','inner-right','outer-left','outer-right'];
    const ordered=axes.map((_,i)=>i);
    if(axes.length>1){
      const ratio=axes.findIndex(a=>a.dimension==='ratio');
      const right=ratio>=0?ratio:axes.length-1;
      ordered.splice(ordered.indexOf(right),1);
      ordered.splice(1,0,right);
    }
    ordered.forEach((i,j)=>{axes[i].position=slots[j];axes[i].label=String.fromCharCode(65+j);});
    axes.forEach(a=>{
      const good=a.members.flatMap(i=>converted[i].filter(Number.isFinite));
      // Calculate in the displayed unit, then convert range/ticks back to the base unit.
      const factor=a.displayFactor;
      const nice=niceScale(good.map(v=>v/factor));
      a.range=nice.range.map(v=>v*factor);
      a.ticks=nice.ticks;
      a.step=nice.step;
    });
    return {axes,axisOf,factors,converted,distinctAxes:axes.length,ids:ids.slice(),
      shared:axes.length===1 && ids.length>1,
      note:axes.length===1?'공통 Y축':axes.length+'개 독립 Y축 · 서로 다른 축의 선 높이나 교차점으로 수치의 크기를 비교할 수 없습니다.'};
  }
  // Integer multiples of a readable step, so a range crossing zero contains
  // an actual zero tick. Do not force zero into narrow single-sign raw ranges.
  function niceScale(values,includeZero=false){
    const good=values.filter(Number.isFinite);
    let lo=good.length?Math.min(...good):-1,hi=good.length?Math.max(...good):1;
    if(includeZero){lo=Math.min(lo,0);hi=Math.max(hi,0);}
    const span=hi-lo || Math.max(Math.abs(hi)*.08,.000001);
    const pad=span*.06;
    let low=lo-pad,high=hi+pad;
    if(lo>=0)low=Math.max(0,low);
    if(hi<=0)high=Math.min(0,high);
    if(lo===0&&hi===0){low=0;high=span;}
    const target=(high-low)/5;
    const power=10**Math.floor(Math.log10(target));
    const normalized=target/power;
    const step=(normalized<=1.5?1:normalized<=2.25?2:normalized<=3.75?2.5:normalized<=7.5?5:10)*power;
    let start=Math.floor(low/step+1e-10),end=Math.ceil(high/step-1e-10);
    if(start===end)end++;
    const ticks=Array.from({length:end-start+1},(_,i)=>{
      const n=start+i;return n===0?0:Number((n*step).toPrecision(14));
    });
    return {range:[ticks[0],ticks.at(-1)],ticks,step};
  }
  function maxObservationGap(points){
    const dates=(points||[]).filter(p=>Number.isFinite(p.value)).map(p=>Date.parse(p.date+'T00:00:00Z')).filter(Number.isFinite).sort((a,b)=>a-b);
    const gaps=dates.slice(1).map((d,i)=>d-dates[i]).filter(v=>v>0).sort((a,b)=>a-b);
    // Allow normal weekends/holidays, weekly and monthly cadence; a much
    // longer gap remains visibly blank. A one-point series is not extrapolated.
    return Math.max(7*86400000,(gaps[Math.floor(gaps.length/2)]||86400000)*3);
  }
  function fmt(value,step){
    const digits=Math.max(0,Math.min(20,Math.ceil(-Math.log10(step))+1));
    return Number(value===0?0:value).toLocaleString('ko-KR',{maximumFractionDigits:digits});
  }
  const escape=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
  function unit(a,plan){if(plan.percent)return '%';return root.MarketLensCompareReadability?.axisUnit(a,plan.ids)||a.unit;}
  const positions={'inner-left':'왼쪽 안쪽','outer-left':'왼쪽 바깥쪽','inner-right':'오른쪽 안쪽','outer-right':'오른쪽 바깥쪽'};
  function axisInfo(a,plan){
    const ids=a.members.map(i=>plan.ids[i]);
    const shared=ids.length>1;
    const short=shared?'공통축':String(ids[0]||'');
    return {key:a.label||'A',unit:unit(a,plan),ids,shared,short,position:a.position,location:positions[a.position]||''};
  }
  function axisHeader(a,plan,xx,top,anchor,colors){
    const info=axisInfo(a,plan),color=info.shared?'#475569':colors[a.colorIndex%colors.length];
    const dotsWidth=info.shared?a.members.length*9:0;
    const labelX=anchor==='end'?xx-dotsWidth-(info.shared?4:0):xx;
    const dotsStart=anchor==='end'?xx-dotsWidth+4:xx+39;
    const dots=info.shared?a.members.map((i,j)=>`<circle data-axis-swatch="${escape(plan.ids[i])}" cx="${dotsStart+j*9}" cy="${top-18}" r="3" fill="${colors[i%colors.length]}"/>`).join(''):'';
    return `<title>${escape(info.location+' · '+info.ids.join(', ')+' ('+info.unit+')')}</title><text data-axis-heading="true" x="${labelX}" y="${top-15}" text-anchor="${anchor}" fill="${color}" font-size="10" font-weight="600">${escape(info.short)}</text>${dots}`;
  }
  function tickLabel(value,step,u){
    return `<tspan data-axis-value="true">${escape(fmt(value,step))}</tspan>${u?`<tspan data-axis-unit-label="true" dx="2" font-size="9">${escape(u)}</tspan>`:''}`;
  }
  // Conservative CSS-independent estimates reserve a column for the whole label.
  function textWidth(t,ascii=7.5,wide=12){return Array.from(String(t)).reduce((w,c)=>w+(/[^\x00-\x7f]/.test(c)?wide:ascii),0);}

  function axisAttrs(a,plan){
    const info=axisInfo(a,plan);
    return `data-axis-members="${info.ids.map(escape).join(' ')}" data-axis-position="${info.position}" data-axis-key="${info.key}" data-axis-unit="${escape(info.unit)}" data-axis-location="${info.location}" tabindex="0" role="group" aria-label="${escape(info.location+' · '+info.ids.join(', ')+' ('+info.unit+')')}"`;
  }
  function layout(plan){
    // Reserve independent columns based on actual label lengths, including units.
    const widths={};
    plan.axes.forEach(a=>{
      const info=axisInfo(a,plan);
      const headingWidth=info.shared?40+a.members.length*9:textWidth(info.short,7,11);
      const tickWidths=a.ticks.map(v=>textWidth(fmt(v,a.step))+(info.unit?2+textWidth(info.unit,6,10):0));
      widths[a.position]=Math.max(52,Math.ceil(Math.max(headingWidth,...tickWidths)+22));
    });
    return {widths,left:12+(widths['inner-left']||0)+(widths['outer-left']||0),right:Math.max(34,12+(widths['inner-right']||0)+(widths['outer-right']||0))};
  }
  function axisMarkup(plan,{left,pw,top,ph,colors,widths}){
    let grid='',labels='';
    // Draw horizontal grid once (the primary left axis). Other axes have their own ticks.
    plan.axes.forEach(a=>{
      const loc=a.position,isLeft=loc.endsWith('left');
      const xx=isLeft?left-10-(loc==='outer-left'?widths['inner-left']:0):left+pw+10+(loc==='outer-right'?widths['inner-right']:0);
      const anchor=isLeft?'end':'start';
      const color=a.members.length>1?'#475569':colors[a.colorIndex%colors.length];
      labels+=`<g ${axisAttrs(a,plan)}>${axisHeader(a,plan,xx,top,anchor,colors)}`;
      a.ticks.forEach(t=>{
        const yy=top+ph-(t*a.displayFactor-a.range[0])/(a.range[1]-a.range[0])*ph;
        const zero=t===0;
        if(loc==='inner-left')grid+=`<line x1="${left}" y1="${yy}" x2="${left+pw}" y2="${yy}" stroke="${zero?'#9babc3':'#e6ecf5'}" ${zero?'stroke-dasharray="4 4"':''}/>`;
        labels+=`<text data-axis-tick="${t}" x="${xx}" y="${yy+4}" text-anchor="${anchor}" fill="${color}" font-size="12" font-weight="${zero?'700':'400'}">${tickLabel(t,a.step,unit(a,plan))}</text>`;
      });
      labels+='</g>';
    });
    return grid+labels;
  }
  const API=Object.freeze({version:'V4.30.7.6.2',plan,niceScale,maxObservationGap,fmt,tickLabel,layout,axisMarkup,axisInfo,axisHeader,axisAttrs});
  root.MarketLensSmartAxes=API;
  // The base inline script renders before external assets load; refresh when ready.
  if(typeof renderCompare==='function'){
    try{renderCompare();}catch(err){console.warn('Smart Y-axis initial refresh skipped',err)}
  }
})(typeof window!=='undefined'?window:globalThis);
