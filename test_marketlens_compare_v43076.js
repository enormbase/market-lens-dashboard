/* Offline compare planner tests. Run: node --test test_marketlens_compare_v43076.js */
'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
require('./assets/compare_smart_axes.js');
const A=globalThis.MarketLensSmartAxes;
const ids=['a','b','c','d'];
const byId=Object.fromEntries(ids.map(id=>[id,{unit:'%'}]));
const meta=(key,factor=1,dimension='ratio')=>({autoCommonAxis:true,needsMetadataReview:false,axisGroup:key,baseUnit:'unit',toBaseMultiplier:factor,unitDimension:dimension});
const planner=(keys,values=keys.map(()=>[1,2]),factors=keys.map(()=>1))=>A.plan(ids.slice(0,keys.length),byId,values,{get:id=>meta(keys[ids.indexOf(id)],factors[ids.indexOf(id)])});
for(let n=1;n<=4;n++)test(`${n} independent axes`,()=>{
 const p=planner(ids.slice(0,n));assert.equal(p.distinctAxes,n);assert.equal(new Set(p.axes.map(a=>a.position)).size,n);
 assert.equal(p.axes.filter(a=>a.position.endsWith('left')).length,Math.ceil(n/2));
 assert.equal(p.axes.filter(a=>a.position.endsWith('right')).length,Math.floor(n/2));
});
test('four comparable rates share axis',()=>assert.equal(planner(['r','r','r','r']).distinctAxes,1));
test('same unit does not imply same semantic group',()=>assert.equal(planner(['r','inflation','labor','r']).distinctAxes,3));
test('scale separation checks all group members',()=>assert.equal(planner(['r','r','r'],[[10],[1],[100]]).distinctAxes,2));
test('conversion and labels use matching units',()=>{const p=planner(['r','r'],[[1,2],[1000,2000]],[1000,1]);assert.equal(p.distinctAxes,1);assert.deepEqual(p.converted,[[1000,2000],[1000,2000]]);assert.equal(p.axes[0].displayFactor,1000);});
test('unknown metadata stays independent',()=>assert.equal(A.plan(ids,byId,ids.map(()=>[1,2]),{get:()=>null}).distinctAxes,4));
test('fifth axis not accepted',()=>assert.equal(A.plan([...ids,'e'],byId,Array(5).fill([1]),null),null));
for(const [name,values,includeZero,zeroExpected] of [
 ['crossing zero',[-.5,4.1],false,true],['negative only',[-4,-3.7],false,false],['positive only',[4.82,4.85],false,false],['zero endpoint',[0,4],false,true],['all zero',[0,0],false,true],['constant positive',[4.85,4.85],false,false],['small mixed',[-.0000002,.0000003],false,true],['empty',[null],false,true],['percentage positive',[10,12],true,true],['percentage negative',[-10,-12],true,true],['large values',[1e8,1.1e8],false,false]]){
 test(`nice ticks: ${name}`,()=>{const r=A.niceScale(values,includeZero);assert.equal(r.ticks.includes(0),zeroExpected);assert.ok(r.range[1]>r.range[0]);assert.ok(r.ticks.length>=2&&r.ticks.length<=9);for(const v of values.filter(Number.isFinite))assert.ok(v>=r.range[0]-1e-12&&v<=r.range[1]+1e-12);for(let i=1;i<r.ticks.length;i++)assert.ok(Math.abs(r.ticks[i]-r.ticks[i-1]-r.step)<=Math.max(1e-12,r.step*1e-7));assert.equal(new Set(r.ticks.map(t=>A.fmt(t,r.step))).size,r.ticks.length);});
}
test('nulls preserved and input unchanged',()=>{const v=[[1,null,2],[null,3,4]];const before=JSON.stringify(v);const p=planner(['r','r'],v);assert.equal(JSON.stringify(v),before);assert.equal(p.converted[0][1],null);});
test('axis markup labels each axis and a single grid',()=>{const p=planner(ids);const l=A.layout(p);const m=A.axisMarkup(p,{left:l.left,pw:400,top:25,ph:290,colors:['a','b','c','d'],widths:l.widths});assert.equal((m.match(/data-axis-position=/g)||[]).length,4);assert.equal((m.match(/<line/g)||[]).length,p.axes.find(a=>a.position==='inner-left').ticks.length);});
test('regular observation gaps permitted, long gaps remain breaks',()=>{const v=['2026-01-01','2026-01-02','2026-01-05','2026-01-06','2026-02-12'].map(date=>({date,value:1}));const n=A.maxObservationGap(v);assert.ok(n>=3*86400000&&n<30*86400000);});

// V4.30.7.6.1: axis identity is independent of series order and shared color.
test('axis keys match physical slots and shared membership',()=>{
 const p=planner(['r','other','r','flow']);const slots={'inner-left':'A','inner-right':'B','outer-left':'C','outer-right':'D'};
 for(const a of p.axes){const v=A.axisInfo(a,p);assert.equal(v.key,slots[a.position]);assert.deepEqual(v.ids,a.members.map(i=>p.ids[i]));assert.equal(v.shared,a.members.length>1);}
 assert.equal(p.axes[p.axisOf[0]],p.axes[p.axisOf[2]]);
});
test('shared header has neutral text and each member color',()=>{
 const p=planner(['r','other','r']);const a=p.axes[p.axisOf[0]],colors=['#1766df','#b56800','#087e67'];
 const m=A.axisHeader(a,p,80,48,'end',colors);assert.match(m,/공통축/);assert.match(m,/#475569/);assert.match(m,/data-axis-swatch="a"[^>]*fill="#1766df"/);assert.match(m,/data-axis-swatch="c"[^>]*fill="#087e67"/);assert.doesNotMatch(m,/data-axis-swatch="b"/);
});
test('independent axis abbreviation matches line color without swatch',()=>{
 const p=planner(['r','other']);const a=p.axes[p.axisOf[1]];const m=A.axisHeader(a,p,80,48,'start',['#1766df','#b56800']);assert.equal((m.match(/#b56800/g)||[]).length,1);assert.doesNotMatch(m,/<rect|<circle|data-axis-swatch/);assert.match(m,/>b<\/text>/);assert.match(A.axisAttrs(a,p),/data-axis-key=/);
});
test('percent axis uses percent even for currency pair',()=>{
 const p={ids:['USDKRW'],percent:true},a={members:[0],unit:'%',position:'inner-left',label:'A',colorIndex:0};assert.equal(A.axisInfo(a,p).unit,'%');
});

// V4.30.7.6.2: simplify visible labels without changing the planner.
test('tick value and small adjacent unit rendered separately',()=>{
 for(const u of ['%','pt','억원','원/USD','USD/주']){const m=A.tickLabel(1350,.5,u);assert.match(m,/<tspan data-axis-value="true">1,350<\/tspan>/);assert.ok(m.endsWith(`<tspan data-axis-unit-label="true" dx="2" font-size="9">${u}</tspan>`));}
 assert.match(A.tickLabel(0,.25,'%'),/>0<\/tspan>/);assert.doesNotMatch(A.tickLabel(1,1,''),/data-axis-unit-label/);
});
test('axis heading contains only abbreviation, no visible key or unit',()=>{
 const p={ids:['KR_SEMI']},a={members:[0],unit:'%',position:'inner-left',label:'A',colorIndex:0};const h=A.axisHeader(a,p,80,34,'end',['#087e67']);assert.match(h,/data-axis-heading="true"[^>]*>KR_SEMI<\/text>/);assert.equal((h.match(/<text /g)||[]).length,1);assert.doesNotMatch(h,/<rect|<circle|>A ·/);
});
test('shared heading uses dots only, no bars or visible A-D',()=>{const p=planner(['r','r','r','r']);const h=A.axisHeader(p.axes[0],p,80,34,'end',['a','b','c','d']);assert.equal((h.match(/<circle /g)||[]).length,4);assert.doesNotMatch(h,/<rect|>A ·/);assert.match(h,/>공통축<\/text>/);});
test('layout reserves room for longer displayed units and abbreviation',()=>{const a={members:[0],unit:'억원',position:'inner-left',label:'A',colorIndex:0,ticks:[123456789,123456790],step:1};const p={ids:['LONG_METRIC_NAME'],axes:[a]};assert.ok(A.layout(p).widths['inner-left']>=115);});
