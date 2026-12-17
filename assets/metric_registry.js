/* Market Lens V4.18.3 - metric metadata, derived from the EXISTING D/BY_ID SSOT.
   This file does NOT change compare chart axes or source data. Dynamic official
   connectors remain the authoritative source for live status and values. */
(function(){
  'use strict';
  const APP_VERSION='V4.18.3a';
  // Metadata overrides are characteristics, NOT a duplicate list of metrics.
  // Unrecognized future indicator units or economic meanings require review.
/* Market Lens V4.18.3a - catalog-backed definition refinements; NOT a second metric list */
  // These 28 ID-keyed *overrides* are not a second source of indicator rows.
  // Explicit means explicitly defined in today's prototype catalog only.
  // It does NOT mean the eventual official series' methodology was verified.
  const REFINED_BY_ID=Object.freeze({
  "KR_GDP": {
    "label": "실질 GDP 성장률",
    "unit": "%",
    "semantic": "real_gdp_growth",
    "basis": "qoq_annualization_unconfirmed",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전분기 대비는 명시됨. 연율화·계절조정·원천 시계열 확인 필요"
  },
  "KR_IP": {
    "label": "전산업생산",
    "unit": "%",
    "semantic": "all_industry_production_change",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전월 대비/전년 동기 대비 및 원자료 정의 미확정"
  },
  "KR_RETAIL": {
    "label": "소매판매",
    "unit": "%",
    "semantic": "retail_sales_change",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전월 대비/전년 동기 대비 및 물량/금액 기준 미확정"
  },
  "KR_SEMI": {
    "label": "반도체 수출 증가율",
    "unit": "%",
    "semantic": "semiconductor_export_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전년 동월/전월 대비 및 금액/물량 기준 미확정"
  },
  "US_RETAIL": {
    "label": "소매판매",
    "unit": "%",
    "semantic": "retail_sales_change",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전월 대비/전년 동기 대비 기준 미확정"
  },
  "CN_IP": {
    "label": "산업생산 증가율",
    "unit": "%",
    "semantic": "industrial_production_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전년 동월/전월 대비 기준 미확정"
  },
  "JP_GDP": {
    "label": "실질 GDP 성장률",
    "unit": "%",
    "semantic": "real_gdp_growth",
    "basis": "qoq_nonannualized",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "현재 카탈로그에 전분기 대비·비연율화 명시; 원자료 계절조정 확인 필요"
  },
  "EA_GDP": {
    "label": "실질 GDP 성장률",
    "unit": "%",
    "semantic": "real_gdp_growth",
    "basis": "qoq_nonannualized",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "현재 카탈로그에 전분기 대비·비연율화 명시; 원자료 계절조정 확인 필요"
  },
  "KR_CPI": {
    "label": "CPI 상승률",
    "unit": "%",
    "semantic": "headline_cpi_inflation",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름"
  },
  "KR_CORE": {
    "label": "근원 CPI 상승률",
    "unit": "%",
    "semantic": "core_cpi_inflation",
    "basis": "period_and_exclusion_unconfirmed",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "기준 기간과 근원 CPI 제외 범위 확인 필요"
  },
  "KR_PPI": {
    "label": "생산자물가 상승률",
    "unit": "%",
    "semantic": "producer_price_inflation",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전년 동월/전월 대비 기준 미확정"
  },
  "KR_IMPORT": {
    "label": "수입물가 상승률",
    "unit": "%",
    "semantic": "import_price_inflation",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전년 동월/전월 대비 기준 미확정"
  },
  "US_CPI": {
    "label": "CPI 상승률",
    "unit": "%",
    "semantic": "headline_cpi_inflation",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름"
  },
  "US_CORE": {
    "label": "Core CPI 상승률",
    "unit": "%",
    "semantic": "core_cpi_ex_food_energy",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "식품·에너지 제외는 명시됨. 전년 동월/전월 대비 미확정"
  },
  "US_PCE": {
    "label": "Core PCE 상승률",
    "unit": "%",
    "semantic": "core_pce_inflation",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "ID는 US_PCE인데 실제 이름은 Core PCE. 향후 Headline PCE와 구분 및 재명명 필요"
  },
  "CN_CPI": {
    "label": "CPI 상승률",
    "unit": "%",
    "semantic": "headline_cpi_inflation",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름"
  },
  "JP_CPI": {
    "label": "CPI 상승률",
    "unit": "%",
    "semantic": "headline_cpi_inflation",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름"
  },
  "JP_CORE": {
    "label": "Core CPI 상승률",
    "unit": "%",
    "semantic": "japan_core_cpi_ex_fresh_food",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "신선식품 제외와 다른 국가 근원 CPI의 차이 명시. 기준 기간 미확정"
  },
  "EA_HICP": {
    "label": "HICP 상승률",
    "unit": "%",
    "semantic": "headline_hicp_inflation",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "전년 동월 대비라고 카탈로그에 명시; CPI와 HICP를 별도 그룹으로 유지"
  },
  "EA_CORE": {
    "label": "Core HICP 상승률",
    "unit": "%",
    "semantic": "core_hicp_inflation",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "제외 범위는 명시됨. 전년 동월/전월 대비 기준 미확정"
  },
  "KR_M2": {
    "label": "M2 증가율",
    "unit": "%",
    "semantic": "broad_money_m2_growth",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "M2 잔액이 아닌 전년 동월 대비 증가율로 현재 정의됨"
  },
  "KR_HCREDIT": {
    "label": "가계신용 증가율",
    "unit": "%",
    "semantic": "household_credit_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "분기 데이터 증가율의 전분기/전년 동기 대비 기준 미확정"
  },
  "KR_CORP": {
    "label": "기업대출 증가율",
    "unit": "%",
    "semantic": "business_loans_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "전월/전년 동월 대비 및 원자료 신용 범위 미확정"
  },
  "US_M2": {
    "label": "M2 증가율",
    "unit": "%",
    "semantic": "broad_money_m2_growth",
    "basis": "yoy",
    "comparable": true,
    "basisKnown": true,
    "reviewNote": "M2 잔액이 아닌 전년 동월 대비 증가율로 현재 정의됨; 국가간 M2 구성 차이 주의"
  },
  "CN_M2": {
    "label": "M2 증가율",
    "unit": "%",
    "semantic": "broad_money_m2_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "증가율 기준 기간 미확정; 국가간 M2 구성 차이 주의"
  },
  "CN_TSF": {
    "label": "TSF 잔액 증가율",
    "unit": "%",
    "semantic": "total_social_financing_stock_growth",
    "basis": "period_unspecified",
    "comparable": false,
    "basisKnown": false,
    "reviewNote": "TSF 잔액 증가율: 증가율 기준 기간과 잔액 정의 확인 필요"
  },
  "SAMSUNG": {
    "label": "삼성전자",
    "unit": "원",
    "semantic": "single_stock_price",
    "basis": "per_share_spot",
    "comparable": false,
    "basisKnown": true,
    "reviewNote": "개별 주식 1주당 원화 가격. 시연값이며 투자 판단용 실데이터 아님"
  },
  "NVIDIA": {
    "label": "NVIDIA",
    "unit": "달러",
    "semantic": "single_stock_price",
    "basis": "per_share_spot",
    "comparable": false,
    "basisKnown": true,
    "reviewNote": "개별 주식 1주당 달러 가격. 시연값이며 투자 판단용 실데이터 아님"
  }
});
  const INTEREST_IDS=new Set('BOK FED BOJ RBA SOFR EFFR TONA TONAR CALL_KR CD91 UST3M UST2 UST5 UST10 UST30 KTB2 KTB3 KTB5 KTB10 KTB30 JGB2 JGB5 JGB10 JGB30 PBOC PBOC_ON LPR1 LPR5 ECB BUND2 BUND10 DR007 CGB1 CGB10'.split(' '));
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
    FED:'FRED/Fed',BOK:'BOK ECOS',BOJ:'BIS (BOJ reported)',RBA:'Reserve Bank of Australia',ECB:'ECB Data Portal',ESTR:'ECB Data Portal',BUND10:'Deutsche Bundesbank',
    SOFR:'New York Fed',EFFR:'New York Fed',TONA:'Bank of Japan',PBOC:'PBOC 공식 공고 (과거 7일물)',PBOC_ON:'PBOC 공식 공고 (현행 익일물)',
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
    // Individual quoted stocks are price PER SHARE, not money aggregates.
    if(id==='SAMSUNG' && u==='원')return {dimension:'equity_price',baseUnit:'KRW/share',multiplier:1,currency:'KRW'};
    if(id==='NVIDIA' && u==='달러')return {dimension:'equity_price',baseUnit:'USD/share',multiplier:1,currency:'USD'};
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
    const specified=REFINED_BY_ID[id];
    if(specified){
      // Fail closed: prototype ID has changed meaning or unit.
      const conforms=String(d.unit||'')===specified.unit && String(d.name||'').includes(specified.label);
      return conforms?
        {semantic:specified.semantic,basis:specified.basis,comparable:specified.comparable}:
        {semantic:'unclassified_'+id,basis:'catalog_definition_changed_needs_review',comparable:false};
    }
    if(INTEREST_IDS.has(id)||d.cat==='금리·채권·신용시장'&&unit.baseUnit==='%')
      return {semantic:'interest_rate',basis:'level',comparable:true};
    if(UNEMP_IDS.has(id))return {semantic:'unemployment_rate',basis:'labor_force_share',comparable:true};
    if(EMP_RATE_IDS.has(id))return {semantic:'employment_rate',basis:'population_share',comparable:true};
    if(INFLATION_IDS.has(id))return {semantic:'inflation_rate_unverified',basis:'source_definition_needs_review',comparable:false};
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
    const refined=REFINED_BY_ID[String(d.id||'')]||null;
    const catalogMatch=refined ?
      String(d.unit||'')===refined.unit && String(d.name||'').includes(refined.label):null;
    const real=Boolean(d.real && Array.isArray(d.series) && d.series.length>=2);
    const status=real?'official':'demo_or_unavailable';
    const review=u.dimension==='unknown'||f.semantic.startsWith('unclassified_')||
      f.basis.includes('verify')||f.basis.includes('check')||f.basis.includes('review')||
      Boolean(refined&&(!catalogMatch||!refined.basisKnown));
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
      definitionStatus:refined?(catalogMatch?(refined.basisKnown?'catalog_explicit':'catalog_partial'):'catalog_conflict'):'derived_rule',
      metadataReviewReason:review?(refined?(catalogMatch?refined.reviewNote:'기존 지표 이름 또는 단위 변경: 재분류 필요'):'기존 자동분류 규칙 또는 원천 정의 검토 필요'):null,
      metadataDefinitionSource:refined?'현재 index.html 지표 설명(공식 원자료 검증 전)':'기본 자동 분류 규칙',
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
      refinedCount:rows.filter(x=>x.definitionStatus==='catalog_explicit'||x.definitionStatus==='catalog_partial').length,
      refinedReviewNeeded:rows.filter(x=>(x.definitionStatus==='catalog_partial'||x.definitionStatus==='catalog_conflict')).map(x=>x.id),
    analyses:ANALYSES.length};}
  window.MarketLensRegistry=Object.freeze({version:APP_VERSION,all:metrics,get:byId,
    analyses:()=>ANALYSES.slice(),groupSelection,summary});
  // All calls query the existing D array; async connectors and future add(...) entries
  // appear automatically. A new unknown unit is explicitly marked for review.
  console.info('Market Lens metric registry ready',APP_VERSION,summary());
})();
