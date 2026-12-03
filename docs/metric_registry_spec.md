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
