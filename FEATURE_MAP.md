# 기능과 구현 대응표

기획서(서비스 정의·원칙·구성)의 각 항목이 어느 코드에서 구현되고 어느 테스트로 검증되는지 정리한 표입니다.
"상태"는 실제로 확인한 범위만 적었습니다.

## 1. 서비스 정의

| 기획 항목 | 구현 위치 | 검증 | 상태 |
|---|---|---|---|
| 입력: 지역(시/구) | `core/tools.py` `_norm_gu` ('마포', '서울 마포구' 등 정규화) | `test_region_name_normalization` | 완료 |
| 입력: 업종 | `_norm_industry` (카페·치킨·편의점 별칭) | `test_input_validation[UNSUPPORTED_INDUSTRY]` | 완료 |
| 입력: 예산(만원) | `_norm_budget` (100~1,000,000) | `test_input_validation[INVALID_INPUT*]` | 완료 |
| 입력: 경험(선택) | `_norm_experience`, 위험 메모에 반영(점수에는 미반영) | `test_input_validation` (잘못된 값 거절) | 완료 |
| 출력: 후보 2~3곳 비교 | `compare_regions` (직접 지정 또는 구 내 상위 자동 선정) | 시나리오 S1~S4, S6 | 완료 |
| 출력: 항목별 점수 | `core/scoring.py` `score_table` (6개 항목 백분위) | `test_scores_in_range_and_items_complete` | 완료 |
| 출력: 추천/비추천 | `_verdict` (추천·조건부·비추천·판단 보류) | 시나리오 S4 (추천·비추천 함께) | 완료 |
| 출력: 근거 | 항목별 `raw_value`·`raw_desc`·`source`, 리포트 "근거 수치" 표 | 시나리오 리포트 해시 | 완료 |
| 출력: 계약 전 확인할 점 | `get_risk_notes` (데이터 기반 메모 + 확인 목록) | 시나리오 `risk_count` | 완료 |

## 2. 원칙

| 원칙 | 구현 | 검증 | 상태 |
|---|---|---|---|
| 숫자는 코드가 계산 | 점수·순위·판정·메모 모두 `core`에서 계산 | 전체 시나리오 | 완료 |
| LLM은 해석만, 없는 수치 금지 | `core/llm.py`: 리포트에 없는 숫자가 나오면 해석을 버림 | `test_llm_number_guard` | 로직 완료, **실제 API 호출 미검증** |
| 점수는 상대 순위라고 명시 | `config.DISCLAIMER` → 리포트·화면·MCP 응답 `meta` | `test_full_report_twice_identical_and_json`, `test_run_success_matches_core` | 완료 |
| 같은 입력이면 같은 결과 | 난수 없음, 정렬 기준 고정, 반올림 고정 | `test_scenario_twice_identical_and_matches_expected` (캐시를 비운 뒤 재계산까지 비교) | 완료 |
| 외부 API 없이 고정 데이터로 동작 | `core/data.py`는 `data/build`만 읽음 | 소켓 연결을 막은 상태에서 전체 시나리오 실행 | 완료 |
| 데이터 없는 항목은 중립 50 + "데이터 없음" | `score_table` | `test_missing_rent_is_neutral_50_with_flag` (성동구 비용) | 완료 |
| 샘플 데이터 플래그 | 항목별 `is_sample` (현재 샘플 항목 없음), 화면 경고 | 화면 함수 `_notice` | 완료 (해당 항목 없음) |
| 지원하지 않는 조합은 명확히 거절 | `UNSUPPORTED_REGION` / `UNSUPPORTED_INDUSTRY` | 시나리오 S5, `test_mcp_unsupported_region_is_clear_error` | 완료 |
| 같은 추정매출을 공유하는 배후지 처리 | 자동 선정에서 한 곳만, 직접 지정 시 경고 | 시나리오 S6, `test_shared_sales_twins_*` | 완료 |

## 3. 구성

| 층 | 파일 | 검증 | 상태 |
|---|---|---|---|
| 로직(core) | `core/` (UI·네트워크 의존 없음) | `tests/test_scenarios.py` | 완료 |
| 도구(MCP) | `mcp_server.py` (stdio, streamable-http) | `tests/test_mcp.py`: 도구 목록, core와 결과 동일, stdio·HTTP 실제 프로세스 | 완료 |
| 화면(Gradio) | `app.py` | `tests/test_app.py`, 브라우저 수동 확인(마포구 카페, 성동구 치킨) | 완료 |
| 데이터 가공 | `scripts/build_data.py` | 재실행 시 `data/build` 바이트 단위 동일 (수동 확인, 원본 필요) | 완료 |
| 재현 환경 | `uv.lock`, `.python-version`, `requirements.txt` | GitHub Actions (Ubuntu·Windows) | 워크플로 작성, **첫 실행은 push 후 확인 필요** |

## 4. 하지 않은 것 (기획 범위 밖)

전국 지원, 실시간 데이터, 지도 시각화, 유동인구, 실제 매물 시세, 사용자 계정·저장 기능.
