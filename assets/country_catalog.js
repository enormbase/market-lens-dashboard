/* ML_V42442B_COUNTRY_CATALOG: keep the site's original renderer and metric registry. */
(function(){
  'use strict';
  // The original inline script owns D / BY_ID / renderSectors. Fail closed if
  // the page structure ever changes: never replace the indicator registry.
  if(typeof D==='undefined'||typeof BY_ID==='undefined'||
     typeof renderSectors!=='function'||typeof metricRow!=='function'||
     typeof categories==='undefined'||typeof sectorIndex==='undefined'||
     typeof region==='undefined'||typeof countryNames==='undefined'||
     typeof flags==='undefined'){
    console.warn('Market Lens country catalog: original renderer unavailable; no changes made.');
    return;
  }
  const geoFixes=[
    ['HSI','주식·금융시장','CN','HK'],
    ['SXXP','주식·금융시장','EA','EU'],
    ['BUND10','금리·채권·신용시장','EA','DE']
  ];
  if(!geoFixes.every(([id,cat,old,next])=>{
    const d=BY_ID[id]; return d&&d.cat===cat&&(d.region===old||d.region===next);
  })){
    console.warn('Market Lens country catalog: region metadata differs; leaving the original view unchanged.');
    return;
  }
  // Correct *specific* markets rather than falsely claiming Hong Kong is
  // mainland China or that German Bunds cover the entire euro area.
  for(const [id,,old,next] of geoFixes){
    if(BY_ID[id].region===old)BY_ID[id].region=next;
  }
  Object.assign(countryNames,{KR:'한국',US:'미국',JP:'일본',EA:'유로존',CN:'중국',
    AU:'호주',DE:'독일',HK:'홍콩',EU:'유럽',GLOBAL:'글로벌'});
  Object.assign(flags,{KR:'🇰🇷',US:'🇺🇸',JP:'🇯🇵',EA:'🇪🇺',CN:'🇨🇳',
    AU:'🇦🇺',DE:'🇩🇪',HK:'🇭🇰',EU:'🇪🇺',GLOBAL:'🌐'});

  const css=document.createElement('style');
  css.id='ml-v42442b-country-style';
  css.textContent=`
    #catalog-list.ml-catalog-grouped{display:block}
    #catalog-list .ml-catalog-country{padding:8px 0 16px;border-bottom:1px solid #e9eef5}
    #catalog-list .ml-catalog-country + .ml-catalog-country{padding-top:19px}
    #catalog-list .ml-catalog-country:last-of-type{border-bottom:0;padding-bottom:0}
    #catalog-list .ml-catalog-country-heading{display:flex;align-items:center;gap:8px;
      font-size:14px;letter-spacing:-.15px;color:#2b4267;font-weight:800;margin:0 0 9px}
    #catalog-list .ml-catalog-country-heading small{font-size:11px;color:#98a6b9;font-weight:600}
    #catalog-list .ml-catalog-country-rows{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:25px}
    @media(max-width:960px){#catalog-list .ml-catalog-country-rows{grid-template-columns:1fr}}
  `;
  document.head.appendChild(css);

  const order=['KR','US','JP','EA','CN','AU','DE','HK','EU','GLOBAL'];
  let lastSector=sectorIndex;
  const originalRender=renderSectors;
  function validRegions(cat){
    const set=new Set(D.filter(d=>d.cat===cat).map(d=>d.region));
    return Array.from(set).sort((a,b)=>{
      const ai=order.indexOf(a),bi=order.indexOf(b);
      return (ai<0?100:ai)-(bi<0?100:bi)||a.localeCompare(b);
    });
  }
  function option(value,label){
    const el=document.createElement('option');el.value=value;el.textContent=label;return el;
  }
  renderSectors=function mlRenderSectorsWithCountries(){
    const cat=categories[sectorIndex];
    const select=document.getElementById('region-filter');
    const list=document.getElementById('catalog-list');
    if(!cat||!select||!list){originalRender();return;}
    if(lastSector!==sectorIndex){region='all';lastSector=sectorIndex;}
    const available=validRegions(cat);
    if(region!=='all'&&!available.includes(region))region='all';
    // Make each field's dropdown from actual registered indicator regions.
    const opts=[option('all','전체 국가'),...available.map(code=>
      option(code,(flags[code]||'🌐')+' '+(countryNames[code]||code)))];
    select.replaceChildren(...opts);
    select.value=region;
    // Delegate all calculation, formatting, chart and count work to the
    // unchanged original function. Only rearrange its completed DOM rows.
    originalRender();
    const filtered=D.filter(d=>d.cat===cat&&(region==='all'||d.region===region));
    const rows=Array.from(list.children).filter(n=>n.matches('button.metric-row'));
    if(rows.length!==filtered.length){
      console.warn('Market Lens grouping skipped: original row count differs',rows.length,filtered.length);
      list.classList.remove('ml-catalog-grouped');
      return;
    }
    if(!filtered.length){list.classList.remove('ml-catalog-grouped');return;}
    const byCode=new Map();
    for(let i=0;i<filtered.length;i++){
      const code=filtered[i].region;
      if(!byCode.has(code))byCode.set(code,[]);
      byCode.get(code).push(rows[i]);
    }
    const fragment=document.createDocumentFragment();
    for(const code of available){
      const items=byCode.get(code);if(!items||!items.length)continue;
      const section=document.createElement('section');section.className='ml-catalog-country';
      const heading=document.createElement('h3');heading.className='ml-catalog-country-heading';
      const mark=document.createElement('span');mark.textContent=flags[code]||'🌐';
      const title=document.createElement('span');title.textContent=countryNames[code]||code;
      const count=document.createElement('small');count.textContent=items.length+'개 지표';
      heading.append(mark,title,count);
      const grid=document.createElement('div');grid.className='ml-catalog-country-rows';
      grid.append(...items);section.append(heading,grid);fragment.appendChild(section);
    }
    list.replaceChildren(fragment);
    list.classList.add('ml-catalog-grouped');
    // yield_analysis.js observes #catalog-list and appends its *separate*
    // official spread/curve rows later; never re-register them in D.
  };
  renderSectors();
})();
