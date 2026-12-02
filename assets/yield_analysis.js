/* Market Lens V4.9 - independent yield spread / yield curve analysis.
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
function open(section){state.section=section;prevOverflow.value=document.body.style.overflow;root.classList.add('open');document.body.style.overflow='hidden';render();load().then(render)}
function addLauncher(){const sectors=document.getElementById('sectors');if(!sectors)return;
  const box=document.createElement('div');box.id='ml-rate-tools';box.hidden=true;
  box.innerHTML=`<div class="ml-tool-top"><div><div class="ml-tool-title">국채금리 심화 분석</div><div class="ml-tool-sub">기존 지표 목록과 별도로 제공되는 분석 도구입니다. 추가 만기 금리는 곡선 분석에서만 사용합니다.</div></div></div><div class="ml-tool-grid"><button type="button" class="ml-tool-btn" data-analysis="spread"><strong>↗ 장단기 금리차</strong><span>미국 10년−2년 / 10년−3개월 · 0bp 기준선 · 금리 역전 이력</span></button><button type="button" class="ml-tool-btn" data-analysis="curve"><strong>⌁ 국채 수익률곡선</strong><span>미국 · 한국 · 일본 만기별 금리 · 현재/과거 곡선 비교</span></button></div>`;
  const catalog=sectors.querySelector('.catalog-card');if(!catalog)return;catalog.insertAdjacentElement('afterend',box);
  box.addEventListener('click',e=>{const b=e.target.closest('button[data-analysis]');if(b)open(b.dataset.analysis)});
  const heading=document.getElementById('catalog-heading');
  const refresh=()=>{box.hidden=!heading||heading.textContent.trim()!=='금리·채권·신용시장'};
  if(heading)new MutationObserver(refresh).observe(heading,{subtree:true,childList:true,characterData:true});
  if(document.getElementById('sector-tabs'))document.getElementById('sector-tabs').addEventListener('click',()=>requestAnimationFrame(refresh));
  refresh();
}
function bar(){return `<div class="ml-tabs"><button type="button" data-section="spread" aria-pressed="${state.section==='spread'}">장단기 금리차</button><button type="button" data-section="curve" aria-pressed="${state.section==='curve'}">국채 수익률곡선</button></div>`}
function options(values,current,attr){return `<div class="ml-options">${values.map(([v,label])=>`<button type="button" ${attr}="${v}" aria-pressed="${v===current}">${label}</button>`).join('')}</div>`}
function pending(title,body){return `<div class="ml-pending"><b>${safe(title)}</b><div style="margin-top:7px">${body}</div></div>`}
function fetchJson(url){return fetch(url+'?t='+Date.now(),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error(`HTTP ${r.status}`);return r.json()})}
function validateYield(obj,id){if(obj?.series!==id||!Array.isArray(obj.points)||obj.points.length<30)throw Error(`${id} 데이터 형식 오류`);
 const arr=obj.points.filter(p=>/^\d{4}-\d{2}-\d{2}$/.test(p.date)&&Number.isFinite(p.value)&&p.value>=0&&p.value<=30).sort((a,b)=>a.date.localeCompare(b.date));
 if(arr.length<30)throw Error(`${id}: 공식 관측치 부족`);return arr}
function validateCurve(data,country){const tenors=TENORS[country];if(!data||data.country!==country||!Array.isArray(data.snapshots)||!Array.isArray(data.tenors)||tenors.some(t=>!data.tenors.includes(t)))throw Error('공식 국가별 수익률곡선 파일의 구성 불일치');
 const snapshots=data.snapshots.filter(s=>/^\d{4}-\d{2}-\d{2}$/.test(s.date)&&tenors.every(t=>Number.isFinite(s.rates?.[t])&&s.rates[t]>=-5&&s.rates[t]<=30)).sort((a,b)=>a.date.localeCompare(b.date));
 if(snapshots.length<2)throw Error('같은 관측일에 확인된 만기별 금리가 부족합니다.');return {...data,snapshots}}
let activeLoad=null;
async function load(){if(activeLoad)return activeLoad;
 activeLoad=(async()=>{const requests=[];
  Object.entries(YIELD_FILES).forEach(([id,path])=>requests.push(fetchJson('data/'+path).then(v=>{state.yields[id]=validateYield(v,id)}).catch(err=>{console.warn('국채금리 연동 미확인:',id,err)})));
  for(const c of ['US','KR','JP'])requests.push(fetchJson('data/curve_'+c.toLowerCase()+'.json').then(v=>{state.curves[c]=validateCurve(v,c)}).catch(err=>{console.info(c,'수익률곡선 데이터 준비 중:',err.message)}));
  await Promise.all(requests);state.loaded=true;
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
function renderSpread(){const all=commonSpread(state.spread);if(all.length<2)return pending('공식 금리차 계산 대기','미국 10년물과 단기물 공식 JSON의 동일 관측일 자료가 필요해. 지금은 가상 금리차를 생성하지 않아.');
 const last=all.at(-1),prev=all.at(-2),cutoff=isoFromTS(dateTS(last.date)-PERIODS[state.period]*864e5);let arr=all.filter(p=>p.date>=cutoff);if(arr.length<2)arr=all.slice(-2);
 const delta=last.bp-prev.bp,chgLong=(last.long-prev.long)*100,chgShort=(last.short-prev.short)*100;
 const summary=last.bp<0?'현재 단기금리가 장기금리보다 높은 역전 상태야.':last.bp>0?'현재 장기금리가 단기금리보다 높은 상태야.':'현재 두 만기의 금리가 같아.';
 return `${options([['2Y','10년 − 2년'],['3M','10년 − 3개월']],state.spread,'data-spread')}
 <p class="ml-panel-subhead">같은 날짜에 발표된 국채금리를 뺀 값이야. 금리차가 음수면 해당 두 만기의 금리 구조가 역전된 상태야.</p>
 <div class="ml-kpi-row"><div class="ml-kpi"><div class="ml-kpi-label">현재 장단기 금리차 · ${last.date}</div><div class="ml-kpi-big ${tone(last.bp)}">${signed(last.bp)}<small> bp</small></div><div class="ml-kpi-detail">10년 ${fmt(last.long)}% − ${state.spread==='2Y'?'2년':'3개월'} ${fmt(last.short)}% = ${signed(last.bp/100,2)}%p</div></div>
 <div class="ml-kpi"><div class="ml-kpi-label">직전 공통 관측일 대비 · ${prev.date}</div><div class="ml-kpi-big ${tone(delta)}">${signed(delta)}<small> bp</small></div><div class="ml-kpi-detail">10년물 ${signed(chgLong)}bp · ${state.spread==='2Y'?'2년물':'3개월물'} ${signed(chgShort)}bp</div></div></div>
 <div class="ml-chart-box"><div class="ml-chart-head"><div class="ml-chart-title">금리차 추이 · 0bp가 역전 기준선</div><div class="ml-chart-caption">출처: 미국 연준 H.15 / FRED</div></div>${options(Object.keys(PERIODS).map(p=>[p,p]),state.period,'data-period')}
 <div class="ml-chart-wrap" id="ml-spread-plot">${svgLineGraph(arr,{key:'bp',zero:true,aria:'공식 금리차 일별 관측 추이'})}<div class="ml-chart-tip"></div></div><div class="ml-curve-note">색이 옅게 표시된 0bp 아래 영역은 금리 역전 구간이야. 마우스를 움직이면 해당 거래일의 금리차와 구성 금리를 확인할 수 있어.</div></div>
 <div class="ml-analysis-section"><h3>현재 금리차는 무엇을 뜻할까요?</h3><p>${summary} 10년−${state.spread==='2Y'?'2년':'3개월'} 금리차는 현재 ${signed(last.bp)}bp야. 단, 양수라고 경기 호황이 확정되는 것도, 음수라고 경기침체가 확정되는 것도 아니야.</p><div class="ml-formula"><b>금리차 변화의 원인</b><br>${signed(delta)}bp = 장기금리 변화 ${signed(chgLong)}bp − 단기금리 변화 ${signed(chgShort)}bp<br>금리차 확대·축소가 어느 쪽 금리에서 비롯됐는지 확인해 봐.</div></div>
 <div class="ml-analysis-section"><h3>함께 해석하면 좋은 정보</h3><p>${state.spread==='2Y'?'2년물은 시장의 향후 통화정책 경로 기대에 민감하고, 10년물에는 장기 금리 기대와 기간프리미엄이 함께 반영돼.':'3개월물은 현재 단기 정책금리의 영향을 크게 받아. 뉴욕연은의 경기침체 확률 모형에서도 10년−3개월 금리차를 사용해.'} 정확한 해석을 위해 Fed 정책금리와 두 만기의 금리를 함께 확인하자.</p><p class="ml-curve-note">두 만기 모두 동일 관측일만 결합했으며, 단위 bp는 금리 차이의 변화량이야. 금리 자체의 상대 변동률(%)과 구분해야 해.</p></div>`}
function curveBaseline(rows){const last=rows.at(-1);if(state.baseline==='1D')return rows.length>1?rows.at(-2):null;const days={'1W':7,'1M':31,'3M':92,'1Y':366}[state.baseline]||7,target=isoFromTS(dateTS(last.date)-days*864e5);
 return rows.filter(r=>r.date<=target).at(-1)||null}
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
 if(!c)return countries+(country==='KR'?pending('한국 수익률곡선 — 공식 자료 연결 준비','국고채 1·2·3·5·10·20·30·50년물의 동일 기준·동일 관측일 자료를 확인한 뒤 제공할 거야. 실제 일별 수익률이 연결되기 전에는 숫자나 곡선을 만들지 않아.'):
 pending(country==='JP'?'일본 재무성 자료 연결 대기':'미국 11개 만기 연결 대기',country==='JP'?'일본 재무성(JGB) CSV 수집기를 실행해 data/curve_jp.json을 배포하면 곡선이 활성화돼.':'FRED H.15의 기존 5개 만기와 추가 6개 만기를 검증해 data/curve_us.json을 배포하면 곡선이 활성화돼.'));
 const now=c.snapshots.at(-1),baseline=curveBaseline(c.snapshots),tenors=TENORS[country],prior=baseline||null;
 const tabs=options([['1D','전일'],['1W','1주 전'],['1M','1개월 전'],['3M','3개월 전'],['1Y','1년 전']],state.baseline,'data-baseline');
 const lines=tenors.map(t=>{const a=now.rates[t],b=prior?.rates?.[t],bp=b!=null?Math.round((a-b)*1000)/10:null;return `<tr><td>${t}</td><td>${fmt(a)}%</td><td>${b==null?'—':fmt(b)+'%'}</td><td class="${bp==null?'ml-muted':tone(bp)}">${bp==null?'—':signed(bp)+'bp'}</td></tr>`}).join('');
 return countries+`<p class="ml-panel-subhead">동일 날짜에 관측된 여러 만기의 국채금리를 연결한 곡선이야. 가로축은 날짜가 아니라 만기야.</p>
 <div class="ml-kpi-row"><div class="ml-kpi"><div class="ml-kpi-label">최근 공통 관측일</div><div class="ml-kpi-big" style="font-size:25px">${now.date}</div><div class="ml-kpi-detail">${TNAME[country]} · ${tenors.length}개 만기 · 실제 공식 관측치</div></div><div class="ml-kpi"><div class="ml-kpi-label">비교 관측일</div><div class="ml-kpi-big" style="font-size:25px">${prior?prior.date:'없음'}</div><div class="ml-kpi-detail">기준일은 선택 시점 이전의 공통 관측일을 사용</div></div></div>
 <div class="ml-chart-box"><div class="ml-chart-head"><div class="ml-chart-title">현재 vs 과거 수익률곡선</div><div class="ml-chart-caption">공식 관측일 ${now.date}</div></div>${tabs}<div class="ml-chart-wrap" id="ml-curve-plot">${svgCurve(now,prior,tenors)}<div class="ml-chart-tip"></div></div><div class="ml-legend"><span><i></i>현재 (${now.date})</span><span><i style="background:repeating-linear-gradient(90deg,#9eabc0 0 6px,transparent 6px 10px)"></i>비교 (${prior?prior.date:'없음'})</span></div><div class="ml-curve-note">만기는 읽기 쉽도록 가로축에 균등한 간격으로 표시했어. 두 관측치 사이를 선으로 연결하지만, 별도로 표시되지 않은 만기의 금리를 추정해 제시하는 것은 아니야.</div></div>
 <div class="ml-analysis-section"><h3>만기별 금리 비교표</h3><table class="ml-mini-table"><thead><tr><th>만기</th><th>최근 관측일</th><th>비교 관측일</th><th>변화</th></tr></thead><tbody>${lines}</tbody></table></div>
 <div class="ml-analysis-section"><h3>이 차트는 어떻게 읽나요?</h3><p>같은 날짜에서 오른쪽으로 갈수록 만기가 길어져. 현재(실선)와 과거(점선)의 높이 차이는 각 만기의 금리 변화를 보여줘. 단기와 장기 중 어느 쪽이 더 많이 움직였는지에 따라 곡선의 기울기가 달라져.</p><p>수익률곡선의 모양만으로 경기 방향이 확정되는 것은 아니야. 기대 정책금리, 기간프리미엄, 국채 수급 등을 함께 확인하는 게 좋아.</p><p><a class="ml-source-link" href="${safe(c.source_url||'#')}" target="_blank" rel="noopener noreferrer">공식 데이터 출처 확인 ↗</a><span class="ml-muted" style="font-size:11px"> · ${safe(c.source||'공식 관측치')}</span></p></div>`}
function mountCurveHover(){const wrap=document.querySelector('#ml-curve-plot'),tip=wrap?.querySelector('.ml-chart-tip'),svg=wrap?.querySelector('svg');if(!wrap||!svg||!tip)return;
 const data=state.curves[state.country],now=data.snapshots.at(-1),base=curveBaseline(data.snapshots);
 svg.querySelectorAll('rect[data-index]').forEach(rect=>{rect.addEventListener('pointermove',e=>{const i=Number(rect.getAttribute('data-index')),t=TENORS[state.country][i],a=now.rates[t],b=base?.rates[t];
 tip.innerHTML=`<b>${t} 만기</b>현재 ${fmt(a)}%<br>과거 ${b==null?'—':fmt(b)+'%'}<br>변화 ${b==null?'—':signed(Math.round((a-b)*1000)/10)+'bp'}`;tip.style.display='block';
 const box=wrap.getBoundingClientRect();tip.style.left=Math.max(3,Math.min(box.width-160,e.clientX-box.left+10))+'px';
 });rect.addEventListener('pointerleave',()=>tip.style.display='none')})}
function render(){if(!root.classList.contains('open'))return;
 let content=bar();if(!state.loaded){content+='<div class="ml-loading">공식 금리 파일을 확인하는 중…</div>'}else content+=state.section==='spread'?renderSpread():renderCurve();
 html('#ml-analysis-content',content);
 document.querySelectorAll('#ml-analysis-content button[data-section]').forEach(b=>b.addEventListener('click',()=>{state.section=b.dataset.section;render()}));
 ['spread','period','country','baseline'].forEach(attr=>document.querySelectorAll(`#ml-analysis-content button[data-${attr}]`).forEach(b=>b.addEventListener('click',()=>{state[attr]=b.dataset[attr];render()})));
 if(state.section==='spread'){const arr=commonSpread(state.spread);if(arr.length>=2){const last=arr.at(-1),from=isoFromTS(dateTS(last.date)-PERIODS[state.period]*864e5);mountSpreadHover(arr.filter(p=>p.date>=from))}}
 else if(state.curves[state.country])mountCurveHover();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',addLauncher);else addLauncher();
})();
