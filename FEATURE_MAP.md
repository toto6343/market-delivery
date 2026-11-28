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
| LLM은 해석만, 없는 수치 금지 | `core/llm.py`: 리포트에 없는 숫자가 나오면 해석을 버림 | `test_llm_number_guard`, `test_llm_interpret_flow_with_fake_provider`, OpenAI 실제 호출 1회 | 완료 (OpenAI 실제 확인, Anthropic은 실제 호출 미확인) |
| 모델·키 교체 가능 | `LLM_PROVIDER`(anthropic/openai), `LLM_MODEL`, `LLM_API_KEY` 환경변수 | `test_llm_provider_inferred_from_key`, `test_llm_rejects_key_provider_mismatch_before_any_call` | 완료 |
| 점수는 상대 순위라고 명시 | `config.DISCLAIMER` → 리포트·화면·MCP 응답 `meta` | `test_full_report_twice_identical_and_json`, `test_run_success_matches_core` | 완료 |
| 같은 입력이면 같은 결과 | 난수 없음, 정렬 기준 고정, 반올림 고정 | `test_scenario_twice_identical_and_matches_expected` (캐시를 비운 뒤 재계산까지 비교) | 완료 |
| 외부 API 없이 고정 데이터로 동작 | `core/data.py`는 `data/build`만 읽음 | 소켓 연결을 막은 상태에서 전체 시나리오 실행 | 완료 |
| 데이터 없는 항목은 중립 50 + "데이터 없음" | `score_table` | `test_missing_rent_is_neutral_50_with_flag` (성동구 비용) | 완료 |
| 샘플 데이터 플래그 | 항목별 `is_sample` (현재 샘플 항목 없음), 화면 경고 | 화면 함수 `_notice` | 완료 (해당 항목 없음) |
| 지원하지 않는 조합은 명확히 거절 | `UNSUPPORTED_REGION` / `UNSUPPORTED_INDUSTRY` | 시나리오 S5, `test_mcp_unsupported_region_is_clear_error` | 완료 |
| 같은 추정매출을 공유하는 배후지 처리 | 자동 선정에서 한 곳만, 직접 지정 시 경고 | 시나리오 S6, `test_shared_sales_twins_*` | 완료 |
| 소표본·극단값 완화 | 안정성 2년치(2024~2025), 성장성은 기준연도 매출 하위 10% 미만 제외 | 시나리오 기대값, 화면 "데이터 현황" 탭 | 완료 |
| 예상 못한 오류도 JSON으로 | 공개 함수 공통 `_safe` → `INTERNAL_ERROR`(내부 경로 숨김) | `test_unexpected_error_returns_internal_error` | 완료 |
| 잘못된 데이터로 시작하지 않음 | `core.validate_data()`를 앱·MCP 서버 시작 시 호출 | `test_data_validation_passes` | 완료 |

## 2-1. 보안

| 항목 | 구현 | 검증 | 상태 |
|---|---|---|---|
| MCP HTTP 외부 공개 보호 | 외부 주소는 허용 호스트 + Bearer 토큰 필수, 없으면 시작 거부 | `test_http_refuses_public_bind_without_allowed_hosts_and_token`, `test_http_bearer_token_required_when_set` | 완료 |
| LLM 비용 남용 방지 | `LLM_ENABLED` 기본 꺼짐, 시간당 호출 한도, 응답 길이 제한 | `test_llm_off_unless_enabled`, `test_llm_hourly_quota` | 완료 |
| 비밀 값 관리 | `.env`(저장소 제외), `.env.example`에는 이름만 | 저장소 검색(키 없음) | 완료 |
| 공공데이터 이용 조건 표기 | `DATA_NOTES.md` 0절 | — | **확인 필요(사용자)** |

## 3. 구성

| 층 | 파일 | 검증 | 상태 |
|---|---|---|---|
| 로직(core) | `core/` (UI·네트워크 의존 없음) | `tests/test_scenarios.py` | 완료 |
| 도구(MCP) | `mcp_server.py` (stdio, streamable-http) | `tests/test_mcp.py`: 도구 목록, core와 결과 동일, stdio·HTTP 실제 프로세스 | 완료 |
| 화면(Gradio) | `app.py`: 분석 탭(예시 입력 버튼, 상권배후지 설명), 데이터 현황 탭(읽기 전용) | `tests/test_app.py`(예시 결과 = 시나리오 기대값), 브라우저 수동 확인 | 완료 |
| 데이터 가공 | `scripts/build_data.py` | 재실행 시 `data/build` 바이트 단위 동일 (수동 확인, 원본 필요) | 완료 |
| 재현 환경 | `uv.lock`, `.python-version`, `requirements.txt` | GitHub Actions (Ubuntu·Windows) | 워크플로 작성, **첫 실행은 push 후 확인 필요** |

## 4. 하지 않은 것 (기획 범위 밖)

전국 지원, 실시간 데이터, 지도 시각화, 유동인구, 실제 매물 시세, 사용자 계정·저장 기능.
