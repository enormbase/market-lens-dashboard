# 마켓렌즈 지표등록부 — V4.18.3

## 설계 원칙

**지표 목록의 유일한 등록 원천은 기존 `index.html`의 `D`와 `BY_ID`입니다.** 새로운 JSON 목록에 지표를 이중 등록하지 않습니다. `assets/metric_registry.js`는 `D`의 현재 상태를 읽어 메타데이터를 계산하는 계층입니다. 기존 공식 데이터 로더가 지표를 나중에 추가하거나 `real=true`로 바꿔도 `all()`에 반영됩니다.

이번 버전은 분류 기반만 만들며 **비교차트 Y축 자체는 변경하지 않습니다**. 기존의 3개 선택 제한, 비교 자격, 원값/%변동, 미국·한국·일본 실데이터 수집을 그대로 유지합니다.

## 브라우저 개발자 콘솔에서 확인

```javascript
MarketLensRegistry.summary()                 // 등록 수, 공식 데이터, 추가 검토 대상
MarketLensRegistry.all()                     // 모든 현재 등록 지표와 메타데이터
MarketLensRegistry.get('JGB10')              // 일본 국채 10년
MarketLensRegistry.groupSelection(['JGB2','JGB5','JGB10'])
MarketLensRegistry.groupSelection(['UST10','US_CLAIMS','FED_ASSETS'])
MarketLensRegistry.analyses()                // 비교에서 제외된 수익률곡선·스프레드
```

## 지표별 메타데이터

- `id`, `name`, `category`, `region`: 기존 목록과 동기화
- `status`, `observationDate`, `source`: 실제 공식 관측치가 연결된 상태인지 / 원자료 정보 (시연값을 공식으로 오인하지 말 것)
- `rawUnit`, `baseUnit`, `unitDimension`, `toBaseMultiplier`, `currency`: 단위 표준화. 예: 만 건은 10000건, 십억 달러는 10억 USD
- `valueKind`, `semanticFamily`, `measureBasis`: 값의 형태·경제적 의미·전월 대비/전년 대비 등 기준
- `frequency`: 실제 `d.freq` 값. 미래에는 별도로 `sourceFrequency`와 `displayFrequency` 구분 가능
- `axisGroup`, `autoCommonAxis`: 공통 Y축 사용 가능한 그룹의 메타데이터 권고
- `compareEnabled`: 사용자 비교 선택 가능 여부의 참고값 (실제 비교 자격은 기존 `mlCompareEligible`가 최종 결정)
- `needsMetadataReview`: 단위/산식/원천 정의가 불확실한 경우 true

## Y축 원칙 (다음 개발 단계)

1. `unitDimension`뿐 아니라 `semanticFamily`, `measureBasis`, `currency`까지 일치하는 지표라면 공통 Y축을 우선 검토
2. 같은 단위라도 규모 차이가 매우 크면 별도 축/정규화 안내
3. 서로 다른 단위 2종이면 좌우 독립축 허용
4. **세 종류의 축도 하나의 차트에 그릴 수 있지만**, 각각 별개의 눈금이며 직접 높낮이를 비교할 수 없다는 안내 필요. 사용자가 `겹쳐 보기/분리 보기`를 전환할 수 있도록 설계
5. 원값/상대변동/기준일 100은 다른 변환 방식. 시작값 0 또는 음수면 변동률 변환을 막고 이유 표시
6. 날짜/주기가 다른 자료는 마지막 관측일을 명확하게 표시하고 보간 시 원자료와 구분

## 새 지표 추가 규칙

기존 `add(id, ...)` 또는 공통 등록 경로에 새 지표를 추가한다. 등록부는 자동 감지한다. 그러나 새 지표의 경제적 의미를 자동 확정하지는 않는다. **`needsMetadataReview=true`가 나타나면 전문가 검토 후 `metric_registry.js`의 분류·단위 규칙에 추가**한다. 공식 수집과 데이터 품질 검사는 별도 단계로 확인한다.

수익률곡선과 장단기 스프레드는 여러 시계열을 조합하는 분석 항목이므로 별도 `analyses()`로 관리하고 일반 비교 대상에서 제외한다.

## V4.18.3a — 28개 기존 지표 정의 검토

본 절은 `index.html`의 기존 `add(...)` 지표명·설명·단위를 근거로 정리한 **시연용 카탈로그 정의**입니다.
**이 작업은 실제 공식 원자료의 계절조정·전월/전년 대비·연율화 정의를 검증했다는 뜻이 아닙니다.**
분류 규칙을 지정하되 확실하지 않은 기준은 `needsMetadataReview`로 계속 남깁니다.
변경 파일은 `assets/metric_registry.js`와 이 문서뿐입니다. 차트 Y축·자료 수집기·D/BY_ID는 불변입니다.

| ID | 기존 지표명 | 기준 단위 | 메타데이터 | 비교 그룹 | 현재 정의 | 후속 확인사항 |
|---|---|---|---|---|---|---|
| `KR_GDP` | 실질 GDP 성장률 | % | `real_gdp_growth` / `qoq_annualization_unconfirmed` | 독립축 권장 | 원자료 기준 미확정 | 전분기 대비는 명시됨. 연율화·계절조정·원천 시계열 확인 필요 |
| `KR_IP` | 전산업생산 | % | `all_industry_production_change` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전월 대비/전년 동기 대비 및 원자료 정의 미확정 |
| `KR_RETAIL` | 소매판매 | % | `retail_sales_change` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전월 대비/전년 동기 대비 및 물량/금액 기준 미확정 |
| `KR_SEMI` | 반도체 수출 증가율 | % | `semiconductor_export_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전년 동월/전월 대비 및 금액/물량 기준 미확정 |
| `US_RETAIL` | 소매판매 | % | `retail_sales_change` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전월 대비/전년 동기 대비 기준 미확정 |
| `CN_IP` | 산업생산 증가율 | % | `industrial_production_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전년 동월/전월 대비 기준 미확정 |
| `JP_GDP` | 실질 GDP 성장률 | % | `real_gdp_growth` / `qoq_nonannualized` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 현재 카탈로그에 전분기 대비·비연율화 명시; 원자료 계절조정 확인 필요 |
| `EA_GDP` | 실질 GDP 성장률 | % | `real_gdp_growth` / `qoq_nonannualized` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 현재 카탈로그에 전분기 대비·비연율화 명시; 원자료 계절조정 확인 필요 |
| `KR_CPI` | CPI 상승률 | % | `headline_cpi_inflation` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름 |
| `KR_CORE` | 근원 CPI 상승률 | % | `core_cpi_inflation` / `period_and_exclusion_unconfirmed` | 독립축 권장 | 원자료 기준 미확정 | 기준 기간과 근원 CPI 제외 범위 확인 필요 |
| `KR_PPI` | 생산자물가 상승률 | % | `producer_price_inflation` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전년 동월/전월 대비 기준 미확정 |
| `KR_IMPORT` | 수입물가 상승률 | % | `import_price_inflation` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전년 동월/전월 대비 기준 미확정 |
| `US_CPI` | CPI 상승률 | % | `headline_cpi_inflation` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름 |
| `US_CORE` | Core CPI 상승률 | % | `core_cpi_ex_food_energy` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 식품·에너지 제외는 명시됨. 전년 동월/전월 대비 미확정 |
| `US_PCE` | Core PCE 상승률 | % | `core_pce_inflation` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | ID는 US_PCE인데 실제 이름은 Core PCE. 향후 Headline PCE와 구분 및 재명명 필요 |
| `CN_CPI` | CPI 상승률 | % | `headline_cpi_inflation` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름 |
| `JP_CPI` | CPI 상승률 | % | `headline_cpi_inflation` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 전년 동월 대비라고 카탈로그에 명시; 국가별 CPI 바스켓은 다름 |
| `JP_CORE` | Core CPI 상승률 | % | `japan_core_cpi_ex_fresh_food` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 신선식품 제외와 다른 국가 근원 CPI의 차이 명시. 기준 기간 미확정 |
| `EA_HICP` | HICP 상승률 | % | `headline_hicp_inflation` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | 전년 동월 대비라고 카탈로그에 명시; CPI와 HICP를 별도 그룹으로 유지 |
| `EA_CORE` | Core HICP 상승률 | % | `core_hicp_inflation` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 제외 범위는 명시됨. 전년 동월/전월 대비 기준 미확정 |
| `KR_M2` | M2 증가율 | % | `broad_money_m2_growth` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | M2 잔액이 아닌 전년 동월 대비 증가율로 현재 정의됨 |
| `KR_HCREDIT` | 가계신용 증가율 | % | `household_credit_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 분기 데이터 증가율의 전분기/전년 동기 대비 기준 미확정 |
| `KR_CORP` | 기업대출 증가율 | % | `business_loans_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 전월/전년 동월 대비 및 원자료 신용 범위 미확정 |
| `US_M2` | M2 증가율 | % | `broad_money_m2_growth` / `yoy` | 확인된 조건에서 공통축 후보 | 카탈로그에 기준 명시 | M2 잔액이 아닌 전년 동월 대비 증가율로 현재 정의됨; 국가간 M2 구성 차이 주의 |
| `CN_M2` | M2 증가율 | % | `broad_money_m2_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | 증가율 기준 기간 미확정; 국가간 M2 구성 차이 주의 |
| `CN_TSF` | TSF 잔액 증가율 | % | `total_social_financing_stock_growth` / `period_unspecified` | 독립축 권장 | 원자료 기준 미확정 | TSF 잔액 증가율: 증가율 기준 기간과 잔액 정의 확인 필요 |
| `SAMSUNG` | 삼성전자 | 원 | `single_stock_price` / `per_share_spot` | 독립축 권장 | 카탈로그에 기준 명시 | 개별 주식 1주당 원화 가격. 시연값이며 투자 판단용 실데이터 아님 |
| `NVIDIA` | NVIDIA | 달러 | `single_stock_price` / `per_share_spot` | 독립축 권장 | 카탈로그에 기준 명시 | 개별 주식 1주당 달러 가격. 시연값이며 투자 판단용 실데이터 아님 |

### 중요한 구분과 향후 연동 시 검증 사항

- `US_PCE`는 현재 지표명이 **미국 Core PCE 상승률**입니다. 일반 PCE(headline)와 혼용하지 않습니다. 실제 데이터 연동 전 고유 ID 정비가 필요합니다.
- `KR_M2`, `US_M2`는 현재 **M2 잔액이 아니라 증가율(%)**입니다. 실제 원자료 금액을 수집할 경우 다른 지표 ID와 단위로 관리해야 합니다.
- 일본 Core CPI는 **신선식품 제외**, 미국 Core CPI는 **식품·에너지 제외**로 정의가 다르므로 같은 Core CPI 그룹으로 강제 통합하지 않습니다.
- 삼성전자·NVIDIA는 **원/주, USD/주** 단위를 가진 개별 주식의 시연값입니다. M2·GDP 같은 총금액과 혼용하지 않습니다.
- 지표 등록 원천은 **D/BY_ID 하나**입니다. `REFINED_BY_ID`는 28개 ID에 붙이는 분류 오버라이드일 뿐 지표 목록이 아닙니다.
- 이후 새로운 지표는 `D`에 추가하면 자동 인식됩니다. 정의가 명확하지 않으면 무조건 검토 대상으로 남기고 공통축을 자동으로 적용하지 않습니다.
- 공식 지표 연동 시에는 표본·계절조정·발표 빈도·기간 기준·단위·최근 관측일을 원자료로 대조한 뒤 분류를 확정합니다.

### 브라우저 검사 명령

```javascript
MarketLensRegistry.summary() // refinedCount, refinedReviewNeeded, reviewNeeded
MarketLensRegistry.get('US_PCE')  // 현재 Core PCE, 별도 검토
MarketLensRegistry.get('SAMSUNG') // KRW/share, 시연값
MarketLensRegistry.groupSelection(['KR_M2','US_M2'])
MarketLensRegistry.groupSelection(['JGB2','JGB5','JGB10'])
```
