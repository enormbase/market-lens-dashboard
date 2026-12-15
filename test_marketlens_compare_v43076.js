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
