/* Market Lens V4.18.3 - metric metadata, derived from the EXISTING D/BY_ID SSOT.
   This file does NOT change compare chart axes or source data. Dynamic official
   connectors remain the authoritative source for live status and values. */
(function(){
  'use strict';
  const APP_VERSION='V4.18.3';
  // Metadata overrides are characteristics, NOT a duplicate list of metrics.
  // Unrecognized future indicator units or economic meanings require review.
  const INTEREST_IDS=new Set('BOK FED BOJ SOFR EFFR TONA TONAR CALL_KR CD91 UST3M UST2 UST5 UST10 UST30 KTB2 KTB3 KTB5 KTB10 KTB30 JGB2 JGB5 JGB10 JGB30 PBOC LPR1 LPR5 ECB BUND2 BUND10 DR007 CGB1 CGB10'.split(' '));
  const UNEMP_IDS=new Set('KR_UNEMP US_UNEMP CN_UNEMP JP_UNEMP EA_UNEMP'.split(' '));
  const EMP_RATE_IDS=new Set('KR_EMP_RATE'.split(' '));
  const INFLATION_IDS=new Set('KR_CPI KR_CORE KR_PPI KR_IMPORT US_CPI US_CORE US_PCE US_CORE_PCE CN_CPI CN_CORE CN_PPI JP_CPI JP_CORE EA_HICP EA_CORE'.split(' '));
  const WAGE_IDS=new Set('US_WAGE JP_WAGE'.split(' '));
  const GROWTH_IDS=new Set('KR_GDP US_GDP US_GDPNOW CN_GDP JP_GDP EA_GDP'.split(' '));
  const MONEY_GROWTH_IDS=new Set('KR_M2 US_M2 CN_M2 CN_TSF KR_HCREDIT KR_CORP'.split(' '));
  const EMP_CHANGE_IDS=new Set('KR_EMP US_NFP'.split(' '));
  const MONEY_BALANCE_IDS=new Set('FED_ASSETS TGA RRP RESERVES'.split(' '));
  const EQUITY_FLOW_IDS=new Set('KR_FOREIGN KR_PERSONAL KR_INSTITUTION KQ_FOREIGN KQ_PERSONAL KQ_INSTITUTION'.split(' '));
  const CLAIMS_IDS=new Set('US_CLAIMS'.split(' '));
  const SOURCE={
    FED:'FRED/Fed',BOK:'BOK ECOS',BOJ:'BIS (BOJ reported)',
    SOFR:'New York Fed',EFFR:'New York Fed',TONA:'Bank of Japan',
    CD91:'BOK ECOS',CALL_KR:'BOK ECOS',
    UST3M:'Fed H.15/FRED',UST2:'Fed H.15/FRED',UST5:'Fed H.15/FRED',
    UST10:'Fed H.15/FRED',UST30:'Fed H.15/FRED',
    JGB2:'Japan MoF',JGB5:'Japan MoF',JGB10:'Japan MoF',JGB30:'Japan MoF',
    KTB2:'BOK ECOS',KTB3:'BOK ECOS',KTB5:'BOK ECOS',KTB10:'BOK ECOS',KTB30:'BOK ECOS'
  };
  // Special analyses are NOT regular comparable single-series indicators.
  const ANALYSES=Object.freeze([
    Object.freeze({id:'CURVE_US',name:'미국 국채 수익률곡선',sourceFile:'data/curve_us.json',compareEnabled:false}),
    Object.freeze({id:'CURVE_JP',name:'일본 국채 수익률곡선',sourceFile:'data/curve_jp.json',compareEnabled:false}),
    Object.freeze({id:'CURVE_KR',name:'한국 국고채 수익률곡선',sourceFile:'data/curve_kr.json',compareEnabled:false}),
    Object.freeze({id:'US_10Y_2Y_SPREAD',name:'미국 10년-2년 금리차',compareEnabled:false}),
    Object.freeze({id:'US_10Y_3M_SPREAD',name:'미국 10년-3개월 금리차',compareEnabled:false})
  ]);
  function unitInfo(d){
    const u=String(d.unit||'').trim(),id=String(d.id||'');
    if(u==='%')return {dimension:'ratio',baseUnit:'%',multiplier:1,currency:null};
    if(u==='pt')return {dimension:'index_points',baseUnit:'pt',multiplier:1,currency:null};
    if(u==='만 명')return {dimension:'persons',baseUnit:'명',multiplier:10000,currency:null};
    if(u==='명')return {dimension:'persons',baseUnit:'명',multiplier:1,currency:null};
    if(u==='만 건')return {dimension:'counts',baseUnit:'건',multiplier:10000,currency:null};
    if(u==='건')return {dimension:'counts',baseUnit:'건',multiplier:1,currency:null};
    if(u==='억원')return {dimension:'money',baseUnit:'KRW',multiplier:100000000,currency:'KRW'};
    if(u==='조 원')return {dimension:'money',baseUnit:'KRW',multiplier:1e12,currency:'KRW'};
    if(u==='원')return {dimension:id==='USDKRW'?'fx':'money',baseUnit:'KRW',multiplier:1,currency:'KRW'};
    if(u==='조 달러')return {dimension:'money',baseUnit:'USD',multiplier:1e12,currency:'USD'};
    if(u==='십억 달러')return {dimension:'money',baseUnit:'USD',multiplier:1e9,currency:'USD'};
    if(u==='달러')return {dimension:id==='EURUSD'?'fx':'money',baseUnit:'USD',multiplier:1,currency:'USD'};
    if(u==='엔'||u==='위안')return {dimension:'fx',baseUnit:u==='엔'?'JPY':'CNY',multiplier:1,currency:u==='엔'?'JPY':'CNY'};
    if(/^USD\//.test(u))return {dimension:'commodity_price',baseUnit:u,multiplier:1,currency:'USD'};
    return {dimension:'unknown',baseUnit:u||'unknown',multiplier:null,currency:null};
  }
  function family(d,unit){
    const id=String(d.id||'');
    if(INTEREST_IDS.has(id)||d.cat==='금리·채권·신용시장'&&unit.baseUnit==='%')
      return {semantic:'interest_rate',basis:'level',comparable:true};
    if(UNEMP_IDS.has(id))return {semantic:'unemployment_rate',basis:'labor_force_share',comparable:true};
    if(EMP_RATE_IDS.has(id))return {semantic:'employment_rate',basis:'population_share',comparable:true};
    if(INFLATION_IDS.has(id))return {semantic:'inflation_rate',basis:'yoy_or_specific_definition_check',comparable:true};
    if(WAGE_IDS.has(id))return {semantic:'wage_growth',basis:'yoy',comparable:true};
    if(GROWTH_IDS.has(id))return {semantic:'gdp_growth',basis:id==='US_GDP'?'qoq_annualized':id==='CN_GDP'?'yoy':id==='US_GDPNOW'?'nowcast_annualized':'qoq_or_verify',comparable:false};
    if(MONEY_GROWTH_IDS.has(id))return {semantic:'money_or_credit_growth',basis:'yoy_or_verify',comparable:false};
    if(EMP_CHANGE_IDS.has(id))return {semantic:'employment_change',basis:id==='KR_EMP'?'yoy':id==='US_NFP'?'mom':'unknown',comparable:false};
    if(CLAIMS_IDS.has(id))return {semantic:'jobless_claims',basis:'weekly_new_claims',comparable:true};
    if(EQUITY_FLOW_IDS.has(id))return {semantic:'equity_net_flow',basis:'daily_net_purchase',comparable:true};
    if(MONEY_BALANCE_IDS.has(id))return {semantic:'us_dollar_liquidity_balance',basis:'level',comparable:true};
    if(unit.dimension==='fx')return {semantic:'fx_'+id,basis:'quoted_currency_pair',comparable:false};
    if(unit.dimension==='commodity_price')return {semantic:'commodity_'+id,basis:'price_per_physical_unit',comparable:false};
    if(unit.dimension==='index_points')return {semantic:'index_'+id,basis:'index_base_varies',comparable:false};
    if(unit.dimension==='money')return {semantic:'money_'+id,basis:'level_or_quoted_price_verify',comparable:false};
    if(unit.baseUnit==='%')return {semantic:'unclassified_percent_'+id,basis:'definition_needs_review',comparable:false};
    return {semantic:'unclassified_'+id,basis:'needs_review',comparable:false};
  }
  function build(d){
    const u=unitInfo(d),f=family(d,u);
    const real=Boolean(d.real && Array.isArray(d.series) && d.series.length>=2);
    const status=real?'official':'demo_or_unavailable';
    const review=u.dimension==='unknown'||f.semantic.startsWith('unclassified_')||f.basis.includes('verify')||f.basis.includes('check');
    // A shared axis is only *recommended* when semantic, denominator, currency
    // and measurement basis are genuinely comparable. The future chart engine
    // must also check magnitude and avoid hidden independent scales.
    const axisGroup=f.comparable?
      [f.semantic,u.baseUnit,f.basis].join('|'):'single|'+String(d.id||'');
    return Object.freeze({id:String(d.id),name:String(d.name),category:String(d.cat||''),region:String(d.region||''),
      status,source:real?(SOURCE[d.id]||'공식 연결 (출처 상세 화면 확인)'):'공식 미연동/시연',
      observationDate:real?(d.asOf||null):null,
      rawUnit:String(d.unit||''),baseUnit:u.baseUnit,unitDimension:u.dimension,
      toBaseMultiplier:u.multiplier,currency:u.currency,valueKind:String(d.kind||''),
      semanticFamily:f.semantic,measureBasis:f.basis,frequency:String(d.freq||''),
      axisGroup,autoCommonAxis:f.comparable,needsMetadataReview:review,
      compareEnabled:d.compareEnabled!==false && !(/수익률\s*곡선|장\s*단기\s*금리차/.test(String(d.name||'')))});
  }
  function metrics(){
    if(typeof D==='undefined'||!Array.isArray(D))return [];
    return D.filter(d=>d&&d.id).map(build);
  }
  function byId(id){return metrics().find(d=>d.id===id)||null;}
  function groupSelection(ids){
    const chosen=(ids||[]).map(byId).filter(Boolean);
    const groups=new Map();for(const d of chosen){if(!groups.has(d.axisGroup))groups.set(d.axisGroup,[]);groups.get(d.axisGroup).push(d.id)}
    return {count:chosen.length,groups:[...groups].map(([axisKey,ids])=>({axisKey,ids})),
      recommended:groups.size<=1?'shared_axis':groups.size===2?'left_right_axes':'multi_axis_or_stacked',
      note:'메타데이터 제안값이며 실제 비교차트 Y축 엔진은 별도 버전에서 적용'};
  }
  function summary(){const rows=metrics();return {total:rows.length,official:rows.filter(x=>x.status==='official').length,
    demoOrUnavailable:rows.filter(x=>x.status!=='official').length,
    reviewNeeded:rows.filter(x=>x.needsMetadataReview).map(x=>x.id),
    analyses:ANALYSES.length};}
  window.MarketLensRegistry=Object.freeze({version:APP_VERSION,all:metrics,get:byId,
    analyses:()=>ANALYSES.slice(),groupSelection,summary});
  // All calls query the existing D array; async connectors and future add(...) entries
  // appear automatically. A new unknown unit is explicitly marked for review.
  console.info('Market Lens metric registry ready',APP_VERSION,summary());
})();
