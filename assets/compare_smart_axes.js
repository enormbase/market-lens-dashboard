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
    if(!Array.isArray(ids)||!ids.length||ids.length>3||!Array.isArray(rawDatasets)||ids.length!==rawDatasets.length)return null;
    const axes=[],axisOf=[],factors=[],converted=[];
    ids.forEach((id,i)=>{
      const info=getInfo(id,byId,registry);
      if(!info)throw Error('Unknown compare ID: '+id);
      const values=(rawDatasets[i]||[]).map(v=>typeof v==='number'&&Number.isFinite(v)?v*info.factor:null);
      const magnitude=medianMagnitude(rawDatasets[i]||[],info.factor);
      // Same semantic group, but widely different scales: avoid flattening one series.
      let idx=axes.findIndex(a=>a.key===info.key && (
        magnitude===null||a.magnitude===null||
        Math.max(magnitude,a.magnitude)/Math.max(Math.min(magnitude,a.magnitude),1e-12)<=30));
      if(idx<0){idx=axes.length;axes.push({key:info.key,unit:info.unit,displayFactor:info.displayFactor,
        dimension:info.dimension,
        members:[],magnitude,range:[0,1],colorIndex:i,review:info.needsReview});}
      axes[idx].members.push(i);axisOf.push(idx);factors.push(info.factor);converted.push(values);
    });
    // Prefer ratio/interest-rate axes on the right when mixing dimensions.
    // Selecting metrics in a different order should not swap their Y-axis sides.
    if(axes.length===1){axes[0].position='inner-left';}
    else if(axes.length>=2){
      const ratio=axes.findIndex(a=>a.dimension==='ratio');
      const right=ratio>=0?ratio:axes.length-1;
      const others=axes.map((_,i)=>i).filter(i=>i!==right);
      others.forEach((i,j)=>{axes[i].position=j===0?'inner-left':'outer-left';});
      axes[right].position='right';
    }
    axes.forEach(a=>{
      const good=a.members.flatMap(i=>converted[i].filter(v=>v!==null&&Number.isFinite(v)));
      if(!good.length){a.range=[-1,1];return;}
      const mi=Math.min(...good),ma=Math.max(...good);
      const span=ma-mi || Math.max(Math.abs(ma),1)*.07;
      a.range=[mi-span*.15,ma+span*.15];
    });
    return {axes,axisOf,factors,converted,distinctAxes:axes.length,ids:ids.slice(),
      shared:axes.length===1 && ids.length>1,
      note:axes.length===1?'공통 Y축':axes.length+'개 독립 Y축 · 선의 높이나 교차점으로 서로 다른 단위의 크기를 비교할 수 없습니다.'};
  }
  function fmt(value,range){
    const size=Math.abs((range[1]-range[0])||1);
    const digits=size>=100?0:size>=10?1:size>=1?2:size>=.1?3:4;
    return Number(value).toLocaleString('ko-KR',{maximumFractionDigits:digits,minimumFractionDigits:0});
  }
  // Called once per horizontal gridline; independently labeled axes have a single shared SVG plot.
  function axisTickMarkup(plan,q,layout){
    const {left,pw,top,ph,colors}=layout;
    const yy=top+ph*q/5;
    let parts='';
    plan.axes.forEach((a,k)=>{
      const value=a.range[1]-(a.range[1]-a.range[0])*q/5;
      const display=value/(a.displayFactor||1);
      const loc=a.position|| (k===0?'inner-left':'right');
      const xx=loc==='inner-left'?left-10:loc==='outer-left'?left-94:left+pw+12;
      const anchor=loc==='right'?'start':'end';
      const color=plan.shared?'#52647d':colors[a.colorIndex%colors.length];
      const text=fmt(display,[a.range[0]/a.displayFactor,a.range[1]/a.displayFactor]);
      parts+=`<text x="${xx}" y="${yy+4}" text-anchor="${anchor}" fill="${color}" font-size="11">${text}</text>`;
      if(q===0){
        const ux=loc==='inner-left'?left-10:loc==='outer-left'?left-94:left+pw+12;

    const displayUnit=(root.MarketLensCompareReadability&&typeof root.MarketLensCompareReadability.axisUnit==='function')
      ?root.MarketLensCompareReadability.axisUnit(a,plan.ids||[]):a.unit;
    const safeUnit=String(displayUnit).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        parts+=`<text x="${ux}" y="${top-9}" text-anchor="${anchor}" fill="${color}" font-size="10" font-weight="700">${safeUnit}</text>`;
      }
    });
    return parts;
  }
  const API=Object.freeze({version:'V4.18.4',plan,axisTickMarkup});
  root.MarketLensSmartAxes=API;
  // The base inline script renders before external assets load; refresh when ready.
  if(typeof renderCompare==='function'){
    try{renderCompare();}catch(err){console.warn('Smart Y-axis initial refresh skipped',err)}
  }
})(typeof window!=='undefined'?window:globalThis);
