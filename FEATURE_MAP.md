# 기능과 구현 대응표

기획서(서비스 정의·원칙·구성)의 각 항목이 어느 코드에서 구현되고 어느 테스트로 검증되는지 정리한 표입니다.
"상태"는 실제로 확인한 범위만 적었습니다.

## 1. 서비스 정의

| 기획 항목 | 구현 위치 | 검증 | 상태 |
|---|---|---|---|
| 입력: 지역(시/구) | `core/tools.py` `_norm_gu` ('마포', '서울 마포구' 등 정규화) | `test_region_name_normalization` | 완료 |
| 지원 지역 확대 | 서울 25개 자치구 전체(`config.SUPPORTED_GU`), 서울 밖 입력은 `UNSUPPORTED_REGION` | `test_all_seoul_districts_supported`, `test_every_district_gives_full_comparison`, 시나리오 S5·S8 | 완료 |
| 입력: 업종 | `_norm_industry`: 11개 업종과 별칭('중국집', '빵집', '네일' 등). 업종별 가정 면적·확인 목록(`DEFAULT_AREA_M2`, `CHECKLIST_INDUSTRY`) | `test_input_validation[UNSUPPORTED_INDUSTRY]`, `test_every_industry_has_config_and_full_report`, `test_every_district_gives_full_comparison`(25개 구 × 11개 업종), 시나리오 S9 | 완료 |
| 입력: 예산(만원) | `_norm_budget` (100~1,000,000) | `test_input_validation[INVALID_INPUT*]` | 완료 |
| 입력: 경험(선택) | `_norm_experience`, 위험 메모에 반영(점수에는 미반영) | `test_input_validation` (잘못된 값 거절) | 완료 |
| 출력: 후보 2~3곳 비교 | `compare_regions` (직접 지정 또는 구 내 상위 자동 선정) | 시나리오 S1~S4, S6 | 완료 |
| 출력: 항목별 점수 | `core/scoring.py` `score_table` (6개 항목 백분위) | `test_scores_in_range_and_items_complete` | 완료 |
| 출력: 추천/비추천 | `_verdict` (추천·조건부·비추천·판단 보류) | 시나리오 S4 (추천·비추천 함께) | 완료 |
| 출력: 근거 | 항목별 `raw_value`·`raw_desc`·`source`, 리포트 "근거 수치" 표 | 시나리오 리포트 해시 | 완료 |
| 출력: 계약 전 확인할 점 | `get_risk_notes` (데이터 기반 메모 + 확인 목록) | 시나리오 `risk_count` | 완료 |
| 상권 환경 참고 지표 | 상권변화지표(행정동)·집객시설·아파트 2025년 4분기와 소규모 상가 공실률(자치구 평균)을 `context.parquet`로 가공, 리포트 '상권 환경' 표와 결과 JSON `context`에 표시(`used_in_score: false`), 결측은 "데이터 없음" | `test_context_is_reference_only_and_complete`, `test_context_in_report_with_missing_marked`, `test_vacancy_is_gu_average_reference`, 기존 시나리오 점수·판정 불변 | 완료 |

## 2. 원칙

| 원칙 | 구현 | 검증 | 상태 |
|---|---|---|---|
| 숫자는 코드가 계산 | 점수·순위·판정·메모 모두 `core`에서 계산 | 전체 시나리오 | 완료 |
| LLM은 해석만, 없는 수치 금지 | `core/llm.py`: 리포트에 없는 숫자가 나오면 해석을 버림 | `test_llm_number_guard`, `tests/test_llm.py`(Anthropic·OpenAI 가짜 클라이언트로 호출 코드 실행), OpenAI 실제 호출 1회 | 완료 (OpenAI 실제 확인, Anthropic은 실제 호출 미확인) |
| 모델·키 교체 가능 | `LLM_PROVIDER`(anthropic/openai), `LLM_MODEL`, `LLM_API_KEY` 환경변수 | `test_llm_provider_inferred_from_key`, `test_llm_rejects_key_provider_mismatch_before_any_call` | 완료 |
| 점수는 상대 순위라고 명시 | `config.DISCLAIMER` → 리포트·화면·MCP 응답 `meta` | `test_full_report_twice_identical_and_json`, `test_run_success_matches_core` | 완료 |
| 같은 입력이면 같은 결과 | 난수 없음, 정렬 기준 고정, 반올림 고정 | `test_scenario_twice_identical_and_matches_expected` (캐시를 비운 뒤 재계산까지 비교) | 완료 |
| 외부 API 없이 고정 데이터로 동작 | `core/data.py`는 `data/build`만 읽음 | 소켓 연결을 막은 상태에서 전체 시나리오 실행 | 완료 |
| 데이터 없는 항목은 중립 50 + "데이터 없음" | `score_table` | `test_missing_rent_is_neutral_50_with_flag` (성동구 비용) | 완료 |
| 결측 항목의 판정 영향 표시 | 데이터 없는 항목이 0~100 중 어떤 값이냐에 따라 판정이 바뀌면 총점 범위와 경고를 표시(점수 규칙은 그대로) | `test_missing_item_verdict_range_is_reported`, 시나리오 S7 | 완료 |
| 샘플 데이터 플래그 | 항목별 `is_sample` (현재 샘플 항목 없음), 화면 경고 | 화면 함수 `_notice` | 완료 (해당 항목 없음) |
| 지원하지 않는 조합은 명확히 거절 | `UNSUPPORTED_REGION` / `UNSUPPORTED_INDUSTRY` | 시나리오 S5, `test_mcp_unsupported_region_is_clear_error` | 완료 |
| 같은 추정매출을 공유하는 배후지 처리 | 자동 선정에서 한 곳만, 직접 지정 시 경고 | 시나리오 S6, `test_shared_sales_twins_*` | 완료 |
| 가중치·판정 기준 근거 | `scripts/analyze_weights.py` → `docs/weights_analysis.md` (±5 민감도, 총점 분포) | 생성 문서 | 완료 |
| AI 해석 재현성 | `core/llm.py` 프로세스 내 캐시(같은 리포트 → 같은 해석, 호출 한도 미사용), "참고용" 안내 | `tests/test_llm.py` | 완료 |
| 소표본·극단값 완화 | 안정성 2년치(2024~2025), 성장성은 기준연도 매출 하위 10% 미만 제외 | 시나리오 기대값, 화면 "데이터 현황" 탭 | 완료 |
| 예상 못한 오류도 JSON으로 | 공개 함수 공통 `_safe` → `INTERNAL_ERROR`(내부 경로 숨김) | `test_unexpected_error_returns_internal_error` | 완료 |
| 잘못된 데이터로 시작하지 않음 | `core.validate_data()`를 앱·MCP 서버 시작 시 호출 | `test_data_validation_passes` | 완료 |

## 2-1. 보안

| 항목 | 구현 | 검증 | 상태 |
|---|---|---|---|
| MCP HTTP 외부 공개 보호 | 외부 주소는 허용 호스트 + Bearer 토큰(32자 이상) 필수, 없으면 시작 거부 | `test_http_refuses_public_bind_without_allowed_hosts_and_token`, `test_http_refuses_short_token_on_public_bind`, `test_http_bearer_token_required_when_set` | 완료 |
| LLM 비용 남용 방지 | `LLM_ENABLED` 기본 꺼짐, 시간당 호출 한도(서버 전체 + 접속 세션별), 잘못된 한도 값은 기본값, 응답 길이 제한 | `test_llm_off_unless_enabled`, `test_llm_hourly_quota`, `test_llm_session_quota_does_not_use_global`, `test_llm_bad_limit_falls_back_to_default`, `test_run_llm_passes_session_to_quota` | 완료 |
| CI·의존성 | Actions 읽기 전용 권한, 작업 시간 제한·이전 실행 자동 취소, `pip-audit`, requirements↔lock 일치 검사, Dependabot | 로컬 `pip-audit`: 알려진 취약점 없음(2026-11-28) | 완료 (CI 실행은 push 후 확인) |
| 이용 안내(면책) | `config.USAGE_NOTICE` → 리포트 5절, 화면 하단, MCP 응답 `meta.usage_notice` | `test_full_report_twice_identical_and_json` | 완료 |
| 화면 API 위조 방지 | 화면 이벤트 비공개, AI 해석은 서버 `gr.State`의 분석 결과로만 생성(브라우저가 보낸 값 무시) | `test_ui_events_not_callable_as_api`, `test_run_llm_ignores_missing_state` | 완료 |
| MCP 입력 크기 | `area_codes` 스키마 2~3개, 지역·업종 문자열 20자 제한. 오류 메시지에 되돌려 주는 입력값은 30자까지(`_echo`) | `test_mcp_schema_limits_area_codes`, `test_error_message_echo_is_truncated` | 완료 |
| LLM 호출 기록 | 제공자·모델·결과·캐시·시간만 로그(내용·키 없음) | 수동 확인 | 완료 |
| 비밀 값 관리 | `.env`(저장소 제외), `.env.example`에는 이름만 | 저장소 검색(키 없음) | 완료 |
| 공공데이터 이용 조건 표기 | `DATA_NOTES.md` 0절: 원본 전체의 데이터셋 페이지 링크와 이용 조건(모두 "이용허락범위 제한 없음") | 데이터셋 페이지 직접 확인(2026-12-01) | 완료 |

## 2-2. 화면·운영

| 항목 | 구현 | 검증 | 상태 |
|---|---|---|---|
| 화면 테마 "물류 네이비" | 네이비 머리말(로고·이름·팀), 주황 강조 버튼, IBM Plex Sans KR, 후보 카드(판정 색 배지, 모든 화면 크기), 예시 버튼 칩, 밝은/어두운 테마 (`app.THEME`, `APP_CSS`, `launch_kwargs`). 후보 비교 표는 "후보 비교 표" 탭으로 이동 | `test_navy_theme_and_styles`, `test_candidate_cards_in_chart_html`, 브라우저 확인(밝게·어둡게·휴대폰) | 완료 |
| 상권 변화 한눈에 보기 | 후보 비교 표와 휴대폰 카드에 "상권 변화(참고)" 등급 표시 | `test_summary_table_is_compact_for_mobile` | 완료 |
| 점수 시각화 | 후보별 6개 항목 막대그래프(HTML, 밝은/어두운 테마), 점수 표 색 구분(50점 중립, 높음 파랑·낮음 주황) | `test_run_success_matches_core`, `test_score_cell_colors`, 브라우저 확인 | 완료 |
| 휴대폰 화면 | 640px 이하에서는 후보 비교 표 대신 후보 카드(순위·이름·행정동·총점·판정·구 내 순위·임대료 부담) 표시 | `test_mobile_cards_in_chart_html`, 브라우저 375px·데스크톱·어두운 테마 확인 | 완료 |
| AI 해석 2단계 표시 | 분석 결과를 먼저 보여 주고 AI 해석은 이어서 채움(진행 문구 표시) | `test_run_shows_llm_placeholder_then_llm_step_reports_status` | 완료 |
| 호출 로그 | 공개 함수마다 한 줄 로그(예산은 구간만) | 수동 확인 | 완료 |
| 상태 확인 | MCP HTTP `GET /health` (토큰 예외 경로) | `test_health_is_public_but_mcp_still_needs_token` | 완료 |
| AI 실패 안내 | AI 해석이 실패하면 기술 상태 대신 쉬운 안내문(`llm.user_message`)과 "점수·리포트는 그대로 유효"를 표시. 기술 상태는 결과 JSON `status`와 로그에만 | `test_user_message_is_plain`, `test_run_llm_ignores_missing_state` | 완료 |
| 업종 데이터 부족 안내 | 매출 데이터가 있는 배후지가 60% 미만인 업종(현재 네일숍)은 비교 결과에 안내 | `test_low_coverage_industry_warning_only_for_nail` | 완료 |
| 화면 사용성·접근성 | 면적 입력 10~1000㎡ 제한, 예시 버튼도 AI 해석 체크를 따름, 막대그래프 내용을 화면 낭독기용 문장으로 제공 | `test_area_input_limited_in_ui`, `test_example_click_runs_analysis_then_llm_step`, `test_example_respects_llm_checkbox`, `test_chart_has_text_summary_for_screen_readers` | 완료 |
| 동시 접속 대비 | 화면 대기열 최대 64건, 분석 동시 4건·AI 해석 동시 2건, 잘못된 포트 값이면 시작 거부 | `test_queue_and_concurrency_limits`, `test_int_and_port_settings` | 완료 (부하 시험은 안 함) |
| Be My Agent Builder 배포 | `Dockerfile`(Git 소스 빌드), `.dockerignore` 허용 목록, MCP 플랫폼 모드(`MCP_PLATFORM=1`: stateless, 호스트 검사 끔, 본문 64KB), Agent 지시문·확인 입력(`docs/BUILDER_SETUP.md`) | `test_platform_mode_serves_tools_behind_gateway`, `test_dockerfile_matches_builder_requirements`, 컨테이너 파일만으로 서버 기동 확인 | 코드 완료, **Builder 등록·검수·배포는 사용자 진행** |
| 배포 플랫폼 포트 | `config.app_bind`: `PORT`가 있으면 `0.0.0.0:PORT`, 명시 설정(`GRADIO_SERVER_*`) 우선. README "배포 체크리스트" | `test_app_bind_respects_platform_port` | 완료 (빌더 가이드 확인 후 조정) |

## 3. 구성

그림과 처리 흐름은 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)에 있습니다.

| 층 | 파일 | 검증 | 상태 |
|---|---|---|---|
| 로직(core) | `core/` (UI·네트워크 의존 없음) | `tests/test_scenarios.py` | 완료 |
| 도구(MCP) | `mcp_server.py` (stdio, streamable-http) | `tests/test_mcp.py`: 도구 목록, core와 결과 동일, stdio·HTTP 실제 프로세스 | 완료 |
| 화면(Gradio) | `app.py`: 분석 탭(예시 입력 버튼, 상권배후지 설명, 처리 단계 표시), 작동 방식 탭, 데이터 현황 탭(읽기 전용) | `tests/test_app.py`(예시 결과 = 시나리오 기대값), 브라우저 수동 확인 | 완료 |
| 데이터 가공 | `scripts/build_data.py` | 재실행 시 `data/build` 바이트 단위 동일 (수동 확인, 원본 필요) | 완료 |
| 재현 환경 | `uv.lock`, `.python-version`, `requirements.txt` | GitHub Actions (Ubuntu·Windows) | 완료 (이전 push에서 통과. 이번 변경분은 push 후 확인) |

## 4. 하지 않은 것 (기획 범위 밖)

전국 지원, 실시간 데이터, 지도 시각화, 실제 매물 시세, 사용자 계정·저장 기능.
