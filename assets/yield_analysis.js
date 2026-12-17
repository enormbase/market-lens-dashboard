/* Market Lens V4.10 - independent yield spread / yield curve analysis.
   No sample rates are displayed as official data. Requires verified JSON. */
(()=>{'use strict';
const TENORS={US:['1M','3M','6M','1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y'],KR:['1Y','2Y','3Y','5Y','10Y','20Y','30Y','50Y'],JP:['1Y','2Y','3Y','5Y','7Y','10Y','20Y','30Y','40Y']};
const TNAME={US:'미국',KR:'한국',JP:'일본'};
const YIELD_FILES={UST3M:'us3m.json',UST2:'us2y.json',UST10:'us10y.json'};
const PERIODS={'1M':31,'3M':92,'6M':184,'1Y':366,'3Y':1096,'5Y':1828};
const state={section:'spread',spread:'2Y',period:'5Y',country:'US',baseline:'1D',loaded:false,yields:{},curves:{},error:null};
const dateTS=d=>Date.parse(d+'T00:00:00Z');
const isoFromTS=ms=>new Date(ms).toISOString().slice(0,10);
const fmt=(n,d=2)=>Number(n).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d});
const signed=(n,d=1)=>(n>0?'+':'')+fmt(n,d);
const tone=n=>n<0?'ml-neg':n>0?'ml-pos':'ml-muted';
const safe=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const html=(sel,markup)=>{const e=document.querySelector(sel);if(e)e.innerHTML=markup};
const root=document.createElement('div');root.id='ml-analysis-cover';root.innerHTML=`<div class="ml-analysis-dialog" role="dialog" aria-modal="true" aria-labelledby="ml-dialog-title"><div class="ml-analysis-head"><div><div class="ml-analysis-kicker">MARKET LENS / 금리·채권·신용시장</div><h2 id="ml-dialog-title">국채 금리 분석</h2><p>공식 관측치 기반 · 만기 구조와 금리차를 함께 살펴보세요</p></div><button type="button" class="ml-analysis-close" aria-label="닫기">×</button></div><div class="ml-analysis-body" id="ml-analysis-content"></div></div>`;
document.body.appendChild(root);
root.addEventListener('click',e=>{if(e.target===root||e.target.closest('.ml-analysis-close'))close()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&root.classList.contains('open'))close()});
const prevOverflow={value:''};
function close(){root.classList.remove('open');document.body.style.overflow=prevOverflow.value}
function open(section){openAnalysis(section)}
function openAnalysis(section,choice){
 state.section=section;
 if(section==='spread'&&choice)state.spread=choice;
 if(section==='curve'&&choice)state.country=choice;
 prevOverflow.value=document.body.style.overflow;
 root.classList.add('open');document.body.style.overflow='hidden';
 root.querySelector('.ml-analysis-dialog').scrollTop=0;
 render();load().then(()=>{render();refreshAnalysisRows()});
}
function miniSVG(data){
 if(!data||data.length<2)return '<span class="ml-v410-nochart">—</span>';
 const vals=data.map(Number).filter(Number.isFinite);if(vals.length<2)return '<span class="ml-v410-nochart">—</span>';
 let min=Math.min(...vals),max=Math.max(...vals),range=Math.max(0.001,max-min);
 const d=vals.map((v,i)=>(i?'L':'M')+(2+i*94/(vals.length-1)).toFixed(1)+','+(27-(v-min)/range*23).toFixed(1)).join(' ');
 return `<svg viewBox="0 0 98 32" aria-hidden="true"><path d="${d}" fill="none" stroke="#286cb8" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}
function mlListDay(v){const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v||''));if(!m)return String(v||'');const day=Number(m[2])+'월 '+Number(m[3])+'일';return Number(m[1])===new Date().getFullYear()?day:Number(m[1])+'년 '+day;}
function analysisNotice(type,key){const files=type==='spread'?['us10y.json',key==='2Y'?'us2y.json':'us3m.json']:['curve_'+key.toLowerCase()+'.json'];return files.map(officialFile=>window.mlOfficialDataNotice?.({real:true,officialFile})||'').find(Boolean)||'';}
function analysisItem(type,key){
 const spread=type==='spread',names={spread:{'2Y':'미국 국채 10년−2년','3M':'미국 국채 10년−3개월'},curve:{US:'미국 국채 수익률곡선',KR:'한국 국채 수익률곡선',JP:'일본 국채 수익률곡선'}};
 const name=names[type][key];let value='공식 연동 중',change='상세 보기',sub='관측치 확인 중',spark='';
 if(spread){const a=commonSpread(key);if(a.length>=2){const last=a.at(-1),prev=a.at(-2);value=signed(last.bp)+'bp';change=signed(Math.round((last.bp-prev.bp)*10)/10)+'bp';sub='🇺🇸 미국 · '+mlListDay(last.date)+' 기준 · 이전 관측 대비';spark=miniSVG(a.slice(-60).map(p=>p.bp))}}
 else{const c=state.curves[key],tenors=TENORS[key];if(c?.snapshots?.length){const now=c.snapshots.at(-1);value=tenors.length+'개 만기';change='곡선 보기';sub=({US:'🇺🇸',KR:'🇰🇷',JP:'🇯🇵'})[key]+' '+TNAME[key]+' · '+mlListDay(now.date)+' 기준';spark=miniSVG(tenors.map(t=>now.rates[t]));}}
 if(!spark)spark=miniSVG(null);
 return `<button type="button" class="metric-row ml-v410-analysis-row" data-v410-type="${type}" data-v410-key="${key}" title="${name} 상세 분석 열기"><span class="metric-name">${name}<span class="metric-sub">${sub}</span>${typeof window.mlRefreshBadge==='function' && sub.includes(' 기준') ? (analysisNotice(type,key)||window.mlRefreshBadge({id:type==='spread'?'SPREAD_US':'CURVE_'+key,officialFile:type==='spread'?(window.mlOfficialSnapshot.retained('us10y.json')?'us10y.json':(key==='2Y'?'us2y.json':'us3m.json')):'curve_'+key.toLowerCase()+'.json',region:type==='spread'?'US':key,real:true,name:name})) : ''}</span><span class="row-mini ml-v410-mini">${spark}</span><span class="metric-value">${value}</span><span class="metric-chg ml-v410-link">${change}</span></button>`;
}
function refreshAnalysisRows(){
 const page=document.getElementById('sectors'),listing=document.getElementById('catalog-list'),heading=document.getElementById('catalog-heading');
 if(!page||!listing||!heading)return;
 // All five are supplementary analysis entries; never add them to the D data source.
 const eligible=heading.textContent.trim()==='금리·채권·신용시장';
 const old=document.getElementById('ml-v410-analysis-groups');if(old)old.remove();
 // The old V4.9 standalone launcher, if any, is no longer needed.
 const oldLauncher=document.getElementById('ml-rate-tools');if(oldLauncher)oldLauncher.remove();
 if(!eligible)return;
 const selected=document.getElementById('region-filter')?.value||'all';
 const spreads=(selected==='all'||selected==='GLOBAL'||selected==='US')?['2Y','3M']:[];
 const curves=selected==='all'||selected==='GLOBAL'?['US','KR','JP']:selected==='US'||selected==='KR'||selected==='JP'?[selected]:[];
 if(!spreads.length&&!curves.length)return;
 const empty=listing.querySelector('.empty');if(empty)empty.remove();
 const groups=document.createElement('div');groups.id='ml-v410-analysis-groups';groups.className='ml-v410-groups';
 if(spreads.length)groups.innerHTML+=`<div class="ml-v410-group"><div class="ml-v410-group-head"><b>장단기 금리차</b><span>비교 탭 제외 · 전용 분석</span></div>${spreads.map(k=>analysisItem('spread',k)).join('')}</div>`;
 if(curves.length)groups.innerHTML+=`<div class="ml-v410-group"><div class="ml-v410-group-head"><b>국채 수익률곡선</b><span>여러 만기 · 현재와 과거 비교</span></div>${curves.map(k=>analysisItem('curve',k)).join('')}</div>`;
 listing.appendChild(groups);
 const count=document.getElementById('catalog-count');if(count){
  const original=count.textContent.replace(/ · 분석 \d+개\s*\(비교 제외\)/g,'');
  count.textContent=original+` · 분석 ${spreads.length+curves.length}개 (비교 제외)`;
 }
}
let scheduledCatalogRefresh=false;
function scheduleAnalysisRows(){
 if(scheduledCatalogRefresh)return;scheduledCatalogRefresh=true;
 requestAnimationFrame(()=>{scheduledCatalogRefresh=false;refreshAnalysisRows();if(document.getElementById('catalog-heading')?.textContent.trim()==='금리·채권·신용시장'&&!state.loaded)load().then(refreshAnalysisRows)});
}
function addLauncher(){
 const listing=document.getElementById('catalog-list');if(!listing)return;
 // Observe the normal catalog renderer, not analysis child mutations.
 new MutationObserver(records=>{
  if(records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&n.id!=='ml-v410-analysis-groups')))scheduleAnalysisRows();
 }).observe(listing,{childList:true});
 const heading=document.getElementById('catalog-heading');if(heading)new MutationObserver(scheduleAnalysisRows).observe(heading,{childList:true,characterData:true,subtree:true});
 const select=document.getElementById('region-filter');if(select)select.addEventListener('change',scheduleAnalysisRows);
 document.getElementById('sector-tabs')?.addEventListener('click',scheduleAnalysisRows);
 document.getElementById('sectors')?.addEventListener('click',e=>{
  const button=e.target.closest('button[data-v410-type]');
  if(button)openAnalysis(button.dataset.v410Type,button.dataset.v410Key);
 });
 scheduleAnalysisRows();
}
function bar(){return `<div class="ml-tabs"><button type="button" data-section="spread" aria-pressed="${state.section==='spread'}">장단기 금리차</button><button type="button" data-section="curve" aria-pressed="${state.section==='curve'}">국채 수익률곡선</button></div>`}
function options(values,current,attr){return `<div class="ml-options">${values.map(([v,label])=>`<button type="button" ${attr}="${v}" aria-pressed="${v===current}">${label}</button>`).join('')}</div>`}
function pending(title,body){return `<div class="ml-pending"><b>${safe(title)}</b><div style="margin-top:7px">${body}</div></div>`}
function fetchJson(url){return window.mlOfficialFetch(url+'?t='+Date.now(),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error(`HTTP ${r.status}`);return r.json()})}
function validateYield(obj,id){if(obj?.series!==id||!Array.isArray(obj.points)||obj.points.length<30)throw Error(`${id} 데이터 형식 오류`);
 const arr=obj.points.filter(p=>/^\d{4}-\d{2}-\d{2}$/.test(p.date)&&Number.isFinite(p.value)&&p.value>=0&&p.value<=30).sort((a,b)=>a.date.localeCompare(b.date));
 if(arr.length!==obj.points.length||arr.length<30)throw Error(`${id}: 공식 관측치 부족`);return arr}
function validateCurve(data,country){const tenors=TENORS[country];if(!data||data.country!==country||!Array.isArray(data.snapshots)||!Array.isArray(data.tenors)||tenors.some(t=>!data.tenors.includes(t)))throw Error('공식 국가별 수익률곡선 파일의 구성 불일치');
 const snapshots=data.snapshots.filter(s=>/^\d{4}-\d{2}-\d{2}$/.test(s.date)&&tenors.every(t=>Number.isFinite(s.rates?.[t])&&s.rates[t]>=-5&&s.rates[t]<=30)).sort((a,b)=>a.date.localeCompare(b.date));
 if(snapshots.length!==data.snapshots.length||snapshots.length<2)throw Error('같은 관측일에 확인된 만기별 금리가 부족합니다.');return {...data,snapshots}}
let activeLoad=null;
async function load(){if(activeLoad)return activeLoad;
 activeLoad=(async()=>{const requests=[];
  Object.entries(YIELD_FILES).forEach(([id,path])=>requests.push(fetchJson('data/'+path).then(v=>{state.yields[id]=validateYield(v,id)}).catch(err=>{console.warn('국채금리 연동 미확인:',id,err)})));
  for(const c of ['US','KR','JP'])requests.push(fetchJson('data/curve_'+c.toLowerCase()+'.json').then(v=>{state.curves[c]=validateCurve(v,c)}).catch(err=>{console.info(c,'수익률곡선 데이터 준비 중:',err.message)}));
  await Promise.all(requests);state.loaded=true;refreshAnalysisRows();
 })();return activeLoad}
function commonSpread(short){const a=state.yields.UST10,b=state.yields[short==='2Y'?'UST2':'UST3M'];if(!a||!b)return [];
 const bmap=new Map(b.map(p=>[p.date,p.value]));
 return a.filter(p=>bmap.has(p.date)).map(p=>({date:p.date,long:p.value,short:bmap.get(p.date),bp:Math.round((p.value-bmap.get(p.date))*1000)/10}));}
function svgLineGraph(points,opts){const W=880,H=300,L=65,R=850,T=22,B=254,plotW=R-L,plotH=B-T;
 const vals=points.map(p=>p[opts.key]);let lo=Math.min(...vals,opts.zero?0:Infinity),hi=Math.max(...vals,opts.zero?0:-Infinity);
 const range=Math.max(10,hi-lo),pad=range*.13;lo-=pad;hi+=pad;
 const y=v=>T+(hi-v)/(hi-lo)*plotH;
 const begin=dateTS(points[0].date),end=dateTS(points.at(-1).date),xd=Math.max(1,end-begin),x=p=>L+(dateTS(p.date)-begin)/xd*plotW;
 let grid='';for(let i=0;i<5;i++){const v=hi-(hi-lo)*i/4,yy=y(v);grid+=`<line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#e9eff7"/><text x="${L-10}" y="${yy+4}" text-anchor="end" fill="#8b9bb1" font-size="11">${fmt(v,0)}bp</text>`}
 for(let i=0;i<=5;i++){const ratio=i/5,xx=L+ratio*plotW,ts=begin+(end-begin)*ratio;grid+=`<text x="${xx}" y="${H-16}" text-anchor="middle" fill="#8394a9" font-size="11">${isoFromTS(ts).slice(2,10)}</text>`}
 let zero='';if(opts.zero){const yy=y(0);zero=`<rect x="${L}" y="${yy}" width="${plotW}" height="${Math.max(0,B-yy)}" fill="#fdf3f4"/><line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#bb6675" stroke-width="1.3" stroke-dasharray="5 5"/><text x="${R-4}" y="${yy-6}" text-anchor="end" fill="#b26373" font-size="10">0bp / 역전 기준선</text>`}
 const path=points.map((p,i)=>(i?'L':'M')+x(p).toFixed(2)+','+y(p[opts.key]).toFixed(2)).join(' ');
 return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${opts.aria}">${zero}${grid}<path d="${path}" fill="none" stroke="#2469ae" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="${x(points.at(-1))}" cy="${y(points.at(-1)[opts.key])}" r="4.5" fill="#2469ae" stroke="white" stroke-width="2"/><line class="ml-hover-line" x1="${R}" y1="${T}" x2="${R}" y2="${B}" stroke="#46678f" stroke-dasharray="4 4" style="display:none"/><circle class="ml-hover-dot" cx="${R}" cy="${T}" r="4.5" fill="#2469ae" stroke="white" stroke-width="2" style="display:none"/></svg>`}
function mountSpreadHover(points){const wrap=document.querySelector('#ml-spread-plot'),svg=wrap?.querySelector('svg'),tip=wrap?.querySelector('.ml-chart-tip');if(!svg||!tip)return;
 const W=880,L=65,R=850,T=22,B=254;const start=dateTS(points[0].date),end=dateTS(points.at(-1).date);
 const min=Math.min(0,...points.map(p=>p.bp)),max=Math.max(0,...points.map(p=>p.bp)),range=Math.max(10,max-min),lo=min-range*.13,hi=max+range*.13;
 const x=p=>L+(dateTS(p.date)-start)/Math.max(1,end-start)*(R-L),y=p=>T+(hi-p.bp)/(hi-lo)*(B-T);
 svg.addEventListener('pointermove',e=>{const rect=svg.getBoundingClientRect();const xx=(e.clientX-rect.left)/rect.width*W,ts=start+Math.max(0,Math.min(1,(xx-L)/(R-L)))*(end-start);
 let low=0,high=points.length-1;while(low<high){const mid=(low+high)>>1;if(dateTS(points[mid].date)<ts)low=mid+1;else high=mid}
 const k=low>0&&Math.abs(dateTS(points[low-1].date)-ts)<Math.abs(dateTS(points[low].date)-ts)?low-1:low,p=points[k];
 const vx=x(p),vy=y(p);svg.querySelector('.ml-hover-line').setAttribute('x1',vx);svg.querySelector('.ml-hover-line').setAttribute('x2',vx);
 svg.querySelector('.ml-hover-dot').setAttribute('cx',vx);svg.querySelector('.ml-hover-dot').setAttribute('cy',vy);
 svg.querySelector('.ml-hover-line').style.display='';svg.querySelector('.ml-hover-dot').style.display='';
 tip.style.display='block';tip.style.left=Math.min(rect.width-170,Math.max(2,e.clientX-rect.left+9))+'px';
 tip.innerHTML=`<b>${p.date}</b>금리차 ${signed(p.bp)}bp<br>10년 ${fmt(p.long)}%<br>${state.spread==='2Y'?'2년':'3개월'} ${fmt(p.short)}%`;
 });svg.addEventListener('pointerleave',()=>{tip.style.display='none';svg.querySelector('.ml-hover-line').style.display='none';svg.querySelector('.ml-hover-dot').style.display='none'});
}
function movementText(value){return Math.abs(value)<.05?'거의 변하지 않았고':value>0?`${fmt(value,1)}bp 상승했고`:`${fmt(Math.abs(value),1)}bp 하락했고`}
function spreadExplanation(delta,longChange,shortChange,last,prev){
 const abs=Math.abs(delta),trend=abs<.05?'거의 변하지 않았습니다':delta>0?`${fmt(abs,1)}bp 확대됐습니다`:`${fmt(abs,1)}bp 축소됐습니다`;
 const compare=Math.abs(longChange-shortChange)<.05?'두 만기의 변화폭이 비슷합니다':Math.abs(longChange)>Math.abs(shortChange)?'장기금리의 움직임이 상대적으로 더 컸습니다':'단기금리의 움직임이 상대적으로 더 컸습니다';
 return `<div class="ml-breakdown-head"><h3>금리차가 왜 ${delta>0?'확대':delta<0?'축소':'유지'}됐을까?</h3><span>${prev.date} → ${last.date}</span></div>
 <p>장기금리는 ${movementText(longChange)} 단기금리는 ${movementText(shortChange)} 두 금리의 차이는 <strong>${trend}</strong> ${compare}</p>
 <div class="ml-breakdown-grid"><div><small>10년물 금리 변화</small><b>${signed(longChange,1)}bp</b></div><div><small>${state.spread==='2Y'?'2년물':'3개월물'} 금리 변화</small><b>${signed(shortChange,1)}bp</b></div><div class="ml-breakdown-result"><small>금리차 변화</small><b>${signed(delta,1)}bp</b></div></div>
 <div class="ml-formula">금리차 변화 = 장기금리 변화 − 단기금리 변화<br><strong>${signed(longChange,1)}bp − (${signed(shortChange,1)}bp) = ${signed(delta,1)}bp</strong></div>
 <p class="ml-v410-small">이는 어떤 금리가 금리차 변동에 기여했는지를 보여주는 <strong>산술적 분해</strong>입니다. 연준 정책·물가·경기 등 실제 경제적 원인을 확정하는 분석은 아닙니다.</p>`;
}
function renderSpread(){const all=commonSpread(state.spread);if(all.length<2)return pending('공식 금리차 계산 대기','미국 10년물과 단기물 공식 JSON의 동일 관측일 자료가 필요합니다. 가상 금리차는 생성하지 않습니다.');
 const last=all.at(-1),prev=all.at(-2),cutoff=isoFromTS(dateTS(last.date)-PERIODS[state.period]*864e5);let arr=all.filter(p=>p.date>=cutoff);if(arr.length<2)arr=all.slice(-2);
 const delta=Math.round((last.bp-prev.bp)*10)/10,chgLong=Math.round((last.long-prev.long)*1000)/10,chgShort=Math.round((last.short-prev.short)*1000)/10;
 const summary=last.bp<0?'현재 단기금리가 장기금리보다 높은 역전 상태입니다.':last.bp>0?'현재 장기금리가 단기금리보다 높습니다.':'현재 두 만기의 금리가 같습니다.';
 return `${options([['2Y','10년 − 2년'],['3M','10년 − 3개월']],state.spread,'data-spread')}
 <p class="ml-panel-subhead">동일한 날짜의 미국 국채금리를 비교합니다. 금리차가 음수이면 단기금리가 장기금리보다 높은 <b>역전</b> 상태입니다.</p>
 <div class="ml-kpi-row"><div class="ml-kpi"><div class="ml-kpi-label">최신 장단기 금리차 · ${last.date}</div><div class="ml-kpi-big ${tone(last.bp)}">${signed(last.bp)}<small> bp</small></div><div class="ml-kpi-detail">10년 ${fmt(last.long)}% − ${state.spread==='2Y'?'2년':'3개월'} ${fmt(last.short)}% = ${signed(last.bp/100,2)}%p</div></div>
 <div class="ml-kpi"><div class="ml-kpi-label">직전 공통 관측일 대비 · ${prev.date}</div><div class="ml-kpi-big ${tone(delta)}">${signed(delta)}<small> bp</small></div><div class="ml-kpi-detail">10년물 ${signed(chgLong)}bp · ${state.spread==='2Y'?'2년물':'3개월물'} ${signed(chgShort)}bp</div></div></div>
 <div class="ml-chart-box"><div class="ml-chart-head"><div class="ml-chart-title">금리차 추이 · 0bp가 역전 기준선</div><div class="ml-chart-caption">출처: 미국 연준 H.15 / FRED</div></div>${options(Object.keys(PERIODS).map(p=>[p,p]),state.period,'data-period')}
 <div class="ml-chart-wrap" id="ml-spread-plot">${svgLineGraph(arr,{key:'bp',zero:true,aria:'공식 금리차 일별 관측 추이'})}<div class="ml-chart-tip"></div></div><div class="ml-curve-note">옅은 음영은 0bp 아래의 금리 역전 구간입니다. 마우스로 관측일과 두 만기의 금리를 확인하세요.</div></div>
 <div class="ml-analysis-section"><h3>현재 금리차 해석</h3><p>${summary} 10년−${state.spread==='2Y'?'2년':'3개월'} 금리차는 <b>${signed(last.bp)}bp</b>입니다. 양수나 음수만으로 경기 방향이 확정되지는 않습니다.</p></div>
 <div class="ml-analysis-section ml-breakdown">${spreadExplanation(delta,chgLong,chgShort,last,prev)}</div>
 <div class="ml-analysis-section"><h3>함께 해석하면 좋은 정보</h3><p>${state.spread==='2Y'?'2년물은 향후 통화정책 기대에 민감하고, 10년물은 장기 기대금리와 기간프리미엄 등의 영향을 받습니다.':'3개월물은 현재 단기 정책금리의 영향을 크게 받습니다. 뉴욕연은의 경기침체 확률 모형도 10년−3개월 금리차를 참고합니다.'} Fed 정책금리와 시장 상황을 함께 살펴보세요.</p><p class="ml-curve-note">동일 관측일의 국채금리만 사용합니다. bp는 금리 차이·변화의 단위이며 금리 자체의 상대 변동률(%)과 다릅니다.</p></div>`;
}
function curveBaseline(rows){const last=rows.at(-1);if(state.baseline==='1D')return rows.length>1?rows.at(-2):null;const days={'1W':7,'1M':31,'3M':92,'1Y':366}[state.baseline]||7,target=isoFromTS(dateTS(last.date)-days*864e5);
 return rows.filter(r=>r.date<=target).at(-1)||null}
function bpChange(a,b){return Math.round((a-b)*1000)/10}
function directionText(n){return Math.abs(n)<.05?'거의 변하지 않았습니다':n>0?`${fmt(n,1)}bp 상승했습니다`:`${fmt(Math.abs(n),1)}bp 하락했습니다`}
/* Market Lens V4.21: interpretable yield-curve signals. */
/* Market Lens V4.21.1: full curve distinct from representative spread. */
// A descriptive shape of ALL officially observed maturities, not just 10Y vs 2Y/3Y.
// ±5bp is only a visual/noise tolerance for ADJACENT maturity segments;
// max-to-min <=10bp describes an almost-flat set of observed tenors.
function fullCurveShape4211(now,country){
  const all=TENORS[country]||[];
  const missing=all.filter(t=>now?.rates?.[t]===null||now?.rates?.[t]===undefined||!Number.isFinite(Number(now.rates[t])));
  if(all.length<3||missing.length){return {label:'전체 형태 판단 보류',span:'관측 만기 부족',detail:`공식 만기별 관측값이 일부 없어 전체 곡선 형태를 분류하지 않습니다. (${all.length-missing.length}/${all.length}개 만기)`};}
  const v=all.map(t=>({tenor:t,rate:Number(now.rates[t])}));
  const changes=v.slice(1).map((p,i)=>({from:v[i].tenor,to:p.tenor,bp:bpChange(p.rate,v[i].rate)}));
  const max=Math.max(...v.map(p=>p.rate)),min=Math.min(...v.map(p=>p.rate));
  const range=bpChange(max,min),span=bpChange(v.at(-1).rate,v[0].rate);
  const up=changes.filter(x=>x.bp>5),down=changes.filter(x=>x.bp< -5);
  let label='굴곡·혼합형';
  if(range<=10)label='대체로 평탄형';
  else if(!down.length&&(up.length||span>10))label='전반적 우상향형';
  else if(!up.length&&(down.length||span< -10))label='전반적 우하향형';
  const first=v[0],last=v.at(-1);
  const direction=down.length?`인접 만기 중 금리가 뚜렷하게 낮아지는 구간이 ${down.length}개 있습니다${down.length?`(예: ${down[0].from}→${down[0].to} ${signed(down[0].bp,1)}bp)`:''}.`:'인접 만기의 5bp 초과 하락 구간은 없습니다.';
  const detail=`${all.length}개 공식 만기 전체를 살펴보면 ${label}입니다. 최단 ${first.tenor} ${fmt(first.rate,2)}% → 최장 ${last.tenor} ${fmt(last.rate,2)}% (양 끝 ${signed(span,1)}bp). ${direction}`;
  return {label,span:`${first.tenor} → ${last.tenor} · ${signed(span,1)}bp`,detail};
}

function curveAutoAnalysis(now,prior,country){
  const shortTenor=country==='KR'?'3Y':'2Y',longTenor='10Y';
  const label=`10년−${country==='KR'?'3년':'2년'}`;
  const overall=fullCurveShape4211(now,country);
  const short=Number(now?.rates?.[shortTenor]),long=Number(now?.rates?.[longTenor]);
  if(!Number.isFinite(short)||!Number.isFinite(long))return '<div class="ml-v410-auto"><p>대표 구간의 공식 금리 관측치를 확인할 수 없어 자동 해석을 표시하지 않습니다.</p></div>';
  const spread=bpChange(long,short);
  // Representative pair classification is distinct from the full-curve classification.
  const pairShape=spread>5?'양(+)의 금리차':spread< -5?'역전된 금리차':'거의 평탄한 금리차';
  const pairExplain=spread>5?'10년물 금리가 단기물보다 높습니다.':spread< -5?'10년물 금리가 단기물보다 낮습니다.':'두 만기 금리 차이가 ±5bp 이내입니다.';
  let mode='비교 관측일 없음',english='',changeText='비교할 과거 공통 관측일이 없습니다.',details='',dates='비교 없음';
  let changeGrid='';
  if(prior&&Number.isFinite(Number(prior?.rates?.[shortTenor]))&&Number.isFinite(Number(prior?.rates?.[longTenor]))){
    const oldShort=Number(prior.rates[shortTenor]),oldLong=Number(prior.rates[longTenor]);
    const shortDelta=bpChange(short,oldShort),longDelta=bpChange(long,oldLong);
    const prevSpread=bpChange(oldLong,oldShort),delta=Math.round((spread-prevSpread)*10)/10;
    const eps=.05;
    const widening=delta>eps,narrowing=delta< -eps,steady=!widening&&!narrowing;
    const bothUp=longDelta>eps&&shortDelta>eps,bothDown=longDelta< -eps&&shortDelta< -eps;
    const movesOpposite=(longDelta>eps&&shortDelta< -eps)||(longDelta< -eps&&shortDelta>eps);
    const slope=steady?'대표 금리차 거의 유지':widening?'대표 금리차 확대':'대표 금리차 축소';
    if(steady){mode='기울기 변화 미미';}
    else if(bothDown){mode=widening?'Bull Steepening':'Bull Flattening';english='두 금리 모두 하락';}
    else if(bothUp){mode=widening?'Bear Steepening':'Bear Flattening';english='두 금리 모두 상승';}
    else if(movesOpposite){mode='혼합 변동';english='두 금리의 방향이 반대';}
    else{mode=widening?'Steepening':'Flattening';english='한쪽 금리가 거의 변하지 않거나 움직임이 혼합';}
    let invert='';
    if(prevSpread< -eps&&spread< -eps){invert=widening?'역전 폭이 축소됐습니다.':narrowing?'역전 폭이 확대됐습니다.':'역전 폭이 거의 변하지 않았습니다.';}
    else if(prevSpread>= -eps&&spread< -eps)invert='대표 구간이 음(-)의 금리차로 전환됐습니다.';
    else if(prevSpread< -eps&&spread>= -eps)invert='대표 구간이 역전 상태에서 0bp 이상으로 돌아왔습니다.';
    dates=`${prior.date} → ${now.date}`;
    changeText=`${label} 금리차는 <b>${signed(prevSpread,1)}bp → ${signed(spread,1)}bp</b>로 변했습니다. ${slope}(<b>${signed(delta,1)}bp</b>)입니다. ${invert}`;
    details=`${mode==='혼합 변동'?'두 만기 금리의 방향이 달라 Bull/Bear로 단정하지 않습니다.':english?english+'한 움직임입니다.':''} 금리차 변화는 두 만기 수익률의 변화폭 차이로 계산됩니다.`;
    changeGrid=`<div class="ml-v421-breakdown" aria-label="대표 금리차 변화의 산술적 분해">
       <div><small>10년물 변화</small><b>${signed(longDelta,1)}bp</b></div>
       <div><small>${country==='KR'?'3년물':'2년물'} 변화</small><b>${signed(shortDelta,1)}bp</b></div>
       <div><small>금리차 변화</small><b>${signed(delta,1)}bp</b></div>
     </div>`;
  }
  return `<div class="ml-v410-auto ml-v421-auto ml-v4211-auto" data-ml-v421="curve">
    <div class="ml-v410-auto-title"><h3>현재 수익률곡선 자동 해석</h3><span>공식 관측치 기반 · 전체 만기와 대표 금리차 구분</span></div>
    <div class="ml-v421-summary ml-v4211-summary">
      <div><small>전체 수익률곡선 · ${TENORS[country]?.length||0}개 만기</small><strong>${overall.label}</strong><span>${overall.span}</span></div>
      <div><small>대표 장단기 금리차 · ${label}</small><strong>${pairShape}</strong><span>${signed(spread,1)}bp</span></div>
      <div><small>선택 기간 · 대표 금리차 변화</small><strong>${mode}</strong><span>${dates}</span></div>
    </div>
    <p class="ml-v4211-overall"><b>전체 곡선:</b> ${overall.detail}</p>
    <p><b>대표 구간:</b> ${TNAME[country]} ${label} 금리차는 <b>${signed(spread,1)}bp</b>입니다. ${pairExplain}</p>
    <p><b>선택 기간:</b> ${changeText}</p>${changeGrid}
    ${details?`<p class="ml-v421-detail">${details}</p>`:''}
    <p class="ml-v421-limit">※ 전체 형태는 공식 기록이 있는 <b>모든 만기의 인접 구간</b>과 금리 범위로 분류하며, ±5bp(인접 구간)·10bp(전체 금리 범위)는 설명용 기준입니다. 대표 금리차는 ${label} 두 만기만 계산합니다. 두 분석은 서로 다를 수 있으며, Bull/Bear와 Steepening/Flattening도 대표 구간의 기간별 변화를 뜻합니다. 어느 하나만으로 경기·정책의 원인을 단정하지 않습니다.</p>
  </div>`;
}

function curveFourCases421(){return `<div class="ml-v421-guide">
  <h4>4가지 조합, 숫자로 읽기</h4>
  <p>아래 숫자는 <b>설명용 가상 사례</b>이며 실제 시장 관측값이 아닙니다. 10년물−단기물 금리차의 변화를 비교합니다.</p>
  <div class="ml-v421-guide-grid">
    <div><b>Bull Steepening</b><span>단기 −30bp · 10년 −10bp</span><small>둘 다 하락, 금리차 +20bp</small></div>
    <div><b>Bear Steepening</b><span>단기 +10bp · 10년 +30bp</span><small>둘 다 상승, 금리차 +20bp</small></div>
    <div><b>Bull Flattening</b><span>단기 −10bp · 10년 −30bp</span><small>둘 다 하락, 금리차 −20bp</small></div>
    <div><b>Bear Flattening</b><span>단기 +30bp · 10년 +10bp</span><small>둘 다 상승, 금리차 −20bp</small></div>
  </div><p class="ml-v421-guide-foot">두 만기의 금리 방향이 반대라면 Bull/Bear로 무리하게 묶지 않고 ‘혼합 변동’으로 설명합니다. 역전 구간에서 금리차가 0bp에 가까워지면 ‘역전 폭 축소’라고 함께 표시합니다.</p>
</div>`}

function miniCurveShape(type){const paths={normal:'M8 56 C38 53 59 34 110 12',flat:'M8 37 C36 36 76 35 110 35',inverted:'M8 12 C43 20 73 44 110 55'};
 return `<svg viewBox="0 0 120 72" aria-hidden="true"><path d="M6 8V62H115" fill="none" stroke="#d7dfeb" stroke-width="1"/><path d="${paths[type]}" stroke="${type==='normal'?'#2b7f6b':type==='flat'?'#b28736':'#bd626d'}" stroke-width="3" fill="none" stroke-linecap="round"/></svg>`;
}
function curveEducation(country){return `<details class="ml-v410-education"><summary>수익률곡선의 3가지 형태와 금리 변화 읽는 법 <span>펼쳐 보기</span></summary>
 <div class="ml-v410-shapes"><article>${miniCurveShape('normal')}<b>우상향형</b><p>장기금리가 단기금리보다 높습니다. 예상 단기금리 경로와 기간프리미엄 등이 영향을 줍니다.</p></article><article>${miniCurveShape('flat')}<b>평탄형</b><p>장단기 금리차가 작습니다. 정책 전망 또는 장기채 수급 변화 등 다양한 상황에서 나타납니다.</p></article><article>${miniCurveShape('inverted')}<b>역전형</b><p>단기금리가 장기금리보다 높습니다. 금리 인하 기대·경기 둔화 우려와 연관될 수 있지만 침체가 확정된 것은 아닙니다.</p></article></div>
 <h4>금리가 어느 방향으로, 얼마나 움직였을까?</h4>
 <p class="ml-v410-explain-lead">수익률곡선의 변화는 <b>① 장기금리와 단기금리의 차이</b>, <b>② 두 금리가 오르거나 내린 방향</b>을 나눠 보면 이해하기 쉽습니다.</p>
 <div class="ml-v410-defgrid"><p><b>① Steepening — 장단기 금리차 확대</b>장기금리에서 단기금리를 뺀 값이 더 커진다는 뜻입니다. 장기금리가 더 크게 오르거나, 단기금리가 더 크게 내려도 발생할 수 있어요.<small class="ml-v410-explain-example">예: 10년−2년 금리차가 +0.5%p → +1.0%p</small></p><p><b>② Flattening — 장단기 금리차 축소</b>장기금리에서 단기금리를 뺀 값이 줄어드는 변화입니다. 보통 우상향 곡선에서는 기울기가 완만해져요.<small class="ml-v410-explain-example">예: 10년−2년 금리차가 +1.0%p → +0.5%p</small></p><p><b>③ Bull / Bear — 금리의 상승·하락 방향</b><strong>Bull</strong>은 국채금리가 전반적으로 내리는 움직임, <strong>Bear</strong>는 전반적으로 오르는 움직임을 말합니다. 기존 채권의 가격은 일반적으로 금리와 반대 방향으로 움직여요.<small class="ml-v410-explain-example">예: 금리가 함께 내리면서 금리차가 커지면 Bull Steepening</small></p><p><b>④ 혼합 변동 — 장기·단기금리 방향이 다를 때</b>예를 들어 단기금리는 내려가고 장기금리는 올라갈 수도 있습니다. 이때도 금리차는 계산할 수 있지만, 전체 금리가 한 방향으로 움직였다고 보기 어려우므로 Bull/Bear로 단정하지 않아요.<small class="ml-v410-explain-example">예: 2년물 −5bp, 10년물 +3bp → 금리차 +8bp</small></p></div>
 <p class="ml-v410-explain-caution">※ 이미 장단기 금리가 역전되어 금리차가 음수인 경우에는 주의가 필요합니다. 예를 들어 −1.0%p → −0.5%p는 역전 폭이 줄어든 것이고, −0.5%p → −1.0%p는 역전이 심해진 것입니다. '가팔라짐/평탄해짐'만으로 해석하지 마세요.</p>
 <p class="ml-v410-small">미국 H.15 수익률은 고정만기 국채수익률(CMT)로, 특정 개별 국채 한 종목의 체결 수익률과 동일하지 않을 수 있습니다. 국가별 산출 방식도 서로 다릅니다.</p>
   ${curveFourCases421()}
  </details>`}
function svgCurve(now,base,tenors){const W=880,H=300,L=64,R=851,T=22,B=254,keys=tenors;
 const values=keys.map(t=>now.rates[t]).concat(base?keys.map(t=>base.rates[t]):[]),rawMin=Math.min(...values),rawMax=Math.max(...values),pad=Math.max(.25,(rawMax-rawMin)*.2),lo=rawMin-pad,hi=rawMax+pad;
 const x=i=>L+i*(R-L)/(keys.length-1),y=v=>T+(hi-v)/(hi-lo)*(B-T);
 let grid='';for(let i=0;i<=4;i++){const v=hi-(hi-lo)*i/4,yy=y(v);grid+=`<line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#edf1f6"/><text x="${L-9}" y="${yy+4}" fill="#8393a8" text-anchor="end" font-size="11">${fmt(v,2)}%</text>`}
 keys.forEach((t,i)=>{grid+=`<text x="${x(i)}" y="${H-15}" fill="#7b8da6" text-anchor="middle" font-size="11">${t}</text>`});
 const path=s=>keys.map((t,i)=>(i?'L':'M')+x(i).toFixed(1)+','+y(s.rates[t]).toFixed(1)).join(' ');
 const pathBase=base?`<path d="${path(base)}" fill="none" stroke="#9eabc0" stroke-width="2.5" stroke-dasharray="6 5"/>`:'';
 const dots=keys.map((t,i)=>`<circle cx="${x(i)}" cy="${y(now.rates[t])}" r="3.4" fill="#276bb2" stroke="white" stroke-width="1.3"/>`).join('');
 const areas=keys.map((t,i)=>`<rect data-index="${i}" x="${x(i)-(R-L)/(keys.length-1)/2}" y="${T}" width="${(R-L)/(keys.length-1)}" height="${B-T}" fill="transparent"/>`).join('');
 return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="만기별 국채금리의 현재/과거 곡선 비교">${grid}${pathBase}<path d="${path(now)}" fill="none" stroke="#276bb2" stroke-width="2.8" stroke-linejoin="round"/>${dots}${areas}</svg>`}
function renderCurve(){const country=state.country,c=state.curves[country];
 const countries=options([['US','🇺🇸 미국'],['KR','🇰🇷 한국'],['JP','🇯🇵 일본']],country,'data-country');
 if(!c)return countries+pending(`${TNAME[country]} 공식 곡선 자료 확인 대기`,'같은 관측일에 각 만기의 공식 금리가 모두 확보된 경우에만 표시합니다. 아직 데이터를 임의로 채우지 않습니다.');
 const now=c.snapshots.at(-1),baseline=curveBaseline(c.snapshots),tenors=TENORS[country],prior=baseline||null;
 const tabs=options([['1D','전일'],['1W','1주 전'],['1M','1개월 전'],['3M','3개월 전'],['1Y','1년 전']],state.baseline,'data-baseline');
 const lines=tenors.map(t=>{const a=now.rates[t],b=prior?.rates?.[t],bp=b!=null?bpChange(a,b):null;return `<tr><td>${t}</td><td>${fmt(a)}%</td><td>${b==null?'—':fmt(b)+'%'}</td><td class="${bp==null?'ml-muted':tone(bp)}">${bp==null?'—':signed(bp)+'bp'}</td></tr>`}).join('');
 return countries+`<div class="ml-v410-concept"><strong>수익률곡선(Yield Curve)이란?</strong><p>같은 날짜를 기준으로 <b>잔존만기가 다른 국채의 대표 수익률</b>을 연결한 그래프입니다. 2년물·10년물·30년물은 미래의 금리 예측치가 아니라 <b>각각 그 만기의 국채 금리</b>를 뜻합니다.</p><small>가로축은 만기, 세로축은 금리(%)입니다. 한 만기가 경과함에 따라 변하는 단일 채권을 추적한 차트가 아닙니다.</small></div>
 <div class="ml-kpi-row"><div class="ml-kpi"><div class="ml-kpi-label">최신 공통 관측일</div><div class="ml-kpi-big" style="font-size:25px">${now.date}</div><div class="ml-kpi-detail">${TNAME[country]} · ${tenors.length}개 만기 · 공식 관측치</div></div><div class="ml-kpi"><div class="ml-kpi-label">비교 관측일</div><div class="ml-kpi-big" style="font-size:25px">${prior?prior.date:'없음'}</div><div class="ml-kpi-detail">선택 기간 이전의 실제 공통 관측일을 사용</div></div></div>
 <div class="ml-chart-box"><div class="ml-chart-head"><div class="ml-chart-title">현재 vs 과거 수익률곡선</div><div class="ml-chart-caption">공식 관측일 ${now.date}</div></div>${tabs}<div class="ml-chart-wrap" id="ml-curve-plot">${svgCurve(now,prior,tenors)}<div class="ml-chart-tip"></div></div><div class="ml-legend"><span><i></i>현재 (${now.date})</span><span><i style="background:repeating-linear-gradient(90deg,#9eabc0 0 6px,transparent 6px 10px)"></i>비교 (${prior?prior.date:'없음'})</span></div><div class="ml-curve-note">만기는 보기 쉽게 균등한 간격으로 표시했습니다. 표시되지 않은 만기의 금리를 따로 추정해 제시하지는 않습니다.</div></div>
 ${curveAutoAnalysis(now,prior,country)}
 <div class="ml-analysis-section"><h3>만기별 금리 비교표</h3><table class="ml-mini-table"><thead><tr><th>만기</th><th>최신 관측일</th><th>비교 관측일</th><th>변화</th></tr></thead><tbody>${lines}</tbody></table></div>
 ${curveEducation(country)}
 <div class="ml-analysis-section"><h3>데이터 출처와 해석의 한계</h3><p>실선과 점선의 높이 차이는 같은 만기의 금리가 두 관측일 사이 얼마나 변했는지를 보여줍니다. 국채 수익률곡선만으로 미래 정책금리나 경기 방향을 확정할 수 없습니다.</p><p><a class="ml-source-link" href="${safe(c.source_url||'#')}" target="_blank" rel="noopener noreferrer">공식 데이터 출처 확인 ↗</a><span class="ml-muted" style="font-size:11px"> · ${safe(c.source||'공식 관측치')}</span></p></div>`;
}
function mountCurveHover(){const wrap=document.querySelector('#ml-curve-plot'),tip=wrap?.querySelector('.ml-chart-tip'),svg=wrap?.querySelector('svg');if(!wrap||!svg||!tip)return;
 const data=state.curves[state.country],now=data.snapshots.at(-1),base=curveBaseline(data.snapshots);
 svg.querySelectorAll('rect[data-index]').forEach(rect=>{rect.addEventListener('pointermove',e=>{const i=Number(rect.getAttribute('data-index')),t=TENORS[state.country][i],a=now.rates[t],b=base?.rates[t];
 tip.innerHTML=`<b>${t} 만기</b>현재 ${fmt(a)}%<br>과거 ${b==null?'—':fmt(b)+'%'}<br>변화 ${b==null?'—':signed(Math.round((a-b)*1000)/10)+'bp'}`;tip.style.display='block';
 const box=wrap.getBoundingClientRect();tip.style.left=Math.max(3,Math.min(box.width-160,e.clientX-box.left+10))+'px';
 });rect.addEventListener('pointerleave',()=>tip.style.display='none')})}
function render(){if(!root.classList.contains('open'))return;
 let content=bar();if(!state.loaded){content+='<div class="ml-loading">공식 금리 파일을 확인하는 중…</div>'}else {const spread=state.section==='spread';content+=(spread?commonSpread(state.spread).length>=2:!!state.curves[state.country])?analysisNotice(state.section,spread?state.spread:state.country):'';content+=spread?renderSpread():renderCurve();}
 html('#ml-analysis-content',content);
 document.querySelectorAll('#ml-analysis-content button[data-section]').forEach(b=>b.addEventListener('click',()=>{state.section=b.dataset.section;render()}));
 ['spread','period','country','baseline'].forEach(attr=>document.querySelectorAll(`#ml-analysis-content button[data-${attr}]`).forEach(b=>b.addEventListener('click',()=>{state[attr]=b.dataset[attr];render()})));
 if(state.section==='spread'){const arr=commonSpread(state.spread);if(arr.length>=2){const last=arr.at(-1),from=isoFromTS(dateTS(last.date)-PERIODS[state.period]*864e5);mountSpreadHover(arr.filter(p=>p.date>=from))}}
 else if(state.curves[state.country])mountCurveHover();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addLauncher);else addLauncher();
})();
