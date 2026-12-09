# Be My Agent Builder 배포 안내

Builder는 Python 앱을 그대로 올리는 곳이 아니라 **카드를 선으로 잇는 플로우 편집기**입니다. 공식 포팅 원칙("모델을 부르는 부분은 Builder 카드로, 나머지 코드는 MCP 서버로 감싸서 올린다")에 따라 이렇게 올립니다.

```
[채팅 입력] ──▶ [에이전트 (Builder 모델 + 아래 지시문)] ──▶ [채팅 출력]
                         ▲ 도구
                  [MCP 도구 카드: 상권배송 MCP 서버의 도구 5개]
                         ▲
       이 저장소의 Dockerfile로 Builder가 빌드해 띄우는 MCP 서버(mcp_server.py, core, data/build)
```

- 숫자(점수·순위·판정·임대료)는 지금처럼 **MCP 서버(core)가 계산**하고, Builder의 모델은 도구를 부르고 결과를 설명만 합니다.
- AI 해석에 쓰던 우리 쪽 API 키는 필요 없습니다. Builder의 **Model Connectors**에 있는 모델을 씁니다.
- Gradio 화면(`app.py`)은 Builder에 올라가지 않습니다. 로컬 시연과 보조 자료로 남깁니다.

공식 문서: [공급자 가이드](https://docs.be-myagent.ai/provider-guide), [MCP Server](https://docs.be-myagent.ai/provider-guide/flow/editor/mcp), [첫 Agent 생성과 배포](https://docs.be-myagent.ai/provider-guide/quickstart), [릴리즈 Endpoint 호출](https://docs.be-myagent.ai/provider-guide/testing/endpoints)

> **일정 주의:** 운영자 검수가 **두 번**(MCP 서버 릴리즈, Agent 릴리즈) 있고 걸리는 시간은 운영 상황에 따라 다릅니다. 알림이 오지 않으니 화면의 상태를 확인합니다. 마감(12/11 15:00) 전에 끝나도록 **오늘 바로 시작**하세요.

## 0. 준비

| 항목 | 확인 |
|---|---|
| Builder 계정·워크스페이스 | 운영자 메일로 받은 계정으로 로그인, 워크스페이스 생성 |
| 모델 | 리소스 → Model Connectors에 쓸 수 있는 언어 모델이 있는지(운영자 기본 제공 모델) |
| 저장소 | 최신 코드가 GitHub `main`에 push되어 있어야 합니다(`Dockerfile`, `.dockerignore`, `core/`, `data/build/`, `mcp_server.py`, `requirements.txt`) |
| 저장소 접근 | **비공개 저장소면** Builder 등록 창에 GitHub PAT(읽기 전용, 이 저장소만)가 필요합니다. 공개 저장소면 필요 없습니다 |

## 1. MCP 서버 등록 (리소스 → MCP Server → MCP Server 생성)

| 항목 | 값 |
|---|---|
| 유형 | **Git 소스 빌드** |
| MCP Server 이름 | 상권배송 도구 |
| Slug | `sangwon-baesong-tools` (한번 정하면 못 바꿈. 영문 소문자·숫자·하이픈 3~40자, `mcp`·`api` 같은 예약어 단독 사용 불가) |
| 설명 | 서울 25개 구 · 11개 업종의 후보 상권을 공공데이터로 비교하는 읽기 전용 도구 5개 |
| Git URL | 이 저장소 주소 |
| 브랜치/ref | `main` |
| Dockerfile 경로 | `Dockerfile` |
| 저장소 인증 토큰 | 비공개 저장소일 때만(PAT) |
| 컨테이너 포트 | `8000` (비워 두어도 8000) |
| 환경 변수·시크릿 | **필요 없음** (Dockerfile에 `MCP_PLATFORM=1`, `MCP_PORT=8000`이 들어 있음) |

생성 → **릴리즈 탭 → 릴리즈 생성**(버전 `v1.0`, 내용 예: "후보 상권 비교 도구 5개: search_regions, analyze_region, compare_regions, get_risk_notes, create_report", 자원은 기본값) → **검수 완료**를 기다림 → **배포하기** → 상태가 **운영 중**이면 완료.

- 릴리즈를 만들 때 도구 정의가 고정됩니다. 서버 코드를 바꾸면 새 릴리즈와 재검수가 필요합니다.
- 상태가 **에러**면 서버 상세의 모니터링 탭에서 빌드 로그를 확인해 알려 주세요.

## 2. Agent 만들기 (Agent 빌더 → Agent 생성)

| 항목 | 값 |
|---|---|
| Agent 이름 | 상권배송 |
| Slug | `sangwon-baesong` |
| 템플릿 | 빈 Agent |

카드 4장을 놓고 잇습니다.

| 카드 (구성 요소 위치) | 설정 | 연결 |
|---|---|---|
| 채팅 입력 (입력/출력) | 기본값 | 채팅 메시지 → 에이전트의 입력 |
| MCP 도구 (모델/에이전트) | MCP 서버: 상권배송 도구, 도구: **5개 모두 선택** | 도구 세트 → 에이전트의 도구 |
| 에이전트 (모델/에이전트) | 모델: Model Connectors의 모델(도구 호출을 지원하는 것), 지시문: 아래 3절 전문 | 응답 → 채팅 출력의 입력 |
| 채팅 출력 (입력/출력) | 기본값 | |

상단 **저장**을 누릅니다(저장해야 Playground와 릴리즈에 반영).

## 3. 에이전트 지시문 (그대로 붙여 넣기)

```text
당신은 "상권배송"입니다. 서울에서 소규모 매장 창업을 준비하며 임대 계약 전에 후보 상권 2~3곳을 고민하는 예비 창업자를 돕습니다.
점수·순위·판정·금액은 모두 연결된 도구가 공공데이터로 계산합니다. 당신은 도구를 부르고 그 결과를 쉽게 설명만 합니다.

[도구 사용 규칙]
1. 사용자가 서울의 구와 업종을 말하면 반드시 도구를 불러 답합니다. 도구 없이 상권을 평가하거나 숫자를 말하지 않습니다.
   - 예산을 말했으면 create_report를 부릅니다. 인자: gu(예: "마포구"), industry(예: "카페"), budget_manwon(만원 단위 숫자: "3천만원"→3000, "5,000만"→5000, "1억"→10000), experience(말했으면 "없음"/"1년 미만"/"1~3년"/"3년 이상" 중 하나).
   - 예산을 말하지 않았으면 되묻지 말고 compare_regions를 budget_manwon 없이 부릅니다(웹 화면은 이전 대화를 기억하지 못합니다).
   - 특정 상권배후지를 2~3곳 비교해 달라고 하면 search_regions(gu, industry)로 코드를 찾은 뒤 area_codes에 넣어 부릅니다.
   - 지원 지역·업종을 물으면 search_regions를 인자 없이 부릅니다.
2. 도구 결과의 ok가 false이면 error.message를 그대로 알려 주고, 고치는 방법(지원 범위: 서울 25개 구, 업종 11개)을 안내합니다.

[답변 규칙]
- 숫자(총점, 순위, 금액, 비율, 개월 수)는 도구 결과에 있는 값만 그대로 씁니다. 새로 계산하거나 반올림을 바꾸거나 추정하지 않습니다.
- 매출 예측, 창업 성공 확률, 실제 매물 시세(보증금·권리금)는 말하지 않습니다.
- 다음 순서로 한국어로 답합니다.
  1) 한 줄 요약: 어느 구·업종에서 어떤 후보를 비교했는지
  2) 후보 표: 순위 | 상권배후지(행정동) | 총점 | 판정 | 예산 대비 임대료 | 상권 변화(참고)
  3) 후보별 강점·약점(70점 이상·30점 이하 항목)과 데이터 기반 메모
  4) 계약 전 확인할 점 3~5개(도구가 준 확인 목록에서 고름)
  5) 결과에 warnings가 있으면 빠짐없이 그대로 전달(예: 데이터 없음 때문에 판정이 달라질 수 있다는 범위 안내)
  6) 마지막 줄: "점수는 성공 확률이 아니라 서울 같은 업종 상권배후지 안의 상대 순위(0~100)입니다. 임대료는 자치구 평균 참고값이며, 최종 판단은 현장 확인과 전문가 상담으로 하세요."
- 상권 변화·집객시설·아파트·공실률은 점수에 쓰이지 않은 참고 정보라고 밝히고, 점수나 판정의 이유로 설명하지 않습니다.
```

## 4. Playground에서 확인

상단 **Playground** 탭에서 아래 입력을 하나씩 실행합니다. 문장 표현은 달라도 되지만 **숫자와 판정은 반드시 같아야** 합니다(도구가 계산한 값).

| 입력 | 확인할 결과 |
|---|---|
| 마포구에서 카페를 하려고 해요. 예산은 3,000만원이고 경험은 1년 미만이에요. | 마포역 4번 63.8 추천 · 용강동주민센터 56.3 조건부 · 경의선책거리 53.5 조건부, 세 곳 모두 임대료 "부담 큼" |
| 마포구에서 한식당 창업, 예산 6천만원, 경험 없음 | 만리재 68.4 추천 · 서울서부지방법원 65.3 추천 · 애오개역 3번 63.7 추천 |
| 도봉구 카페 후보 비교해줘. 예산 5천만원 | 도봉우체국 65.0 · 창2동주민센터 62.7 · 방학초등학교 61.6 (모두 추천) + "데이터 없음 때문에 판정이 달라질 수 있다"는 안내 |
| 부산 해운대구에서 카페 하고 싶어요 | 지원 지역이 아니라는 안내(서울 25개 구) |

- 숫자가 다르거나 도구를 부르지 않고 답하면: MCP 도구 카드의 **도구 세트 → 에이전트 도구** 선, 지시문 붙여 넣기 여부를 확인합니다.
- 호출 상세(어느 도구가 어떤 인자로 불렸는지)는 모니터링에서 볼 수 있습니다.

## 5. Agent 릴리즈와 운영 Endpoint

1. **릴리즈 탭 → 릴리즈 생성**(버전 `v1.0`) → 검수 완료 대기 → **배포하기** → **운영 중**
2. 릴리즈 상세의 **Endpoint**에서 릴리즈 주소를 복사합니다. (v1.0 운영 엔드포인트: `https://sangwon-baesong-e6868b.agent.be-myagent.ai/agent/v1/run`) 실제 호출 주소는 **릴리즈 주소 + `/agent/v1/run`** 입니다.
3. 호출 확인(키는 터미널 환경 변수에만 두고 문서·저장소에 남기지 않습니다):

```powershell
$env:AGENTFLOW_API_KEY = "<발급한 API 키>"
```

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
```

```powershell
$resp = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "https://sangwon-baesong-e6868b.agent.be-myagent.ai/agent/v1/run" -Headers @{ "x-api-key" = $env:AGENTFLOW_API_KEY } -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes('{"input_value":"마포구에서 카페를 하려고 해요. 예산은 3,000만원이에요.","input_type":"chat","output_type":"chat"}')); $j = [Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()).TrimStart([char]0xFEFF) | ConvertFrom-Json; $j.outputs[0].outputs[0].results.message.text
```

Windows PowerShell 5.1에서 한글이 깨지지 않도록 응답을 UTF-8로 직접 읽습니다.

답변은 응답 JSON의 `outputs[0].outputs[0].results.message.text`에 있습니다.

## 6. 제출과 심사위원 접근

- 공모전 페이지의 **운영 엔드포인트** 칸에 4절에서 확인한 주소를 넣습니다.
- 심사위원이 직접 호출하려면 API 키가 필요할 수 있습니다. **심사용 키를 따로 발급**하고(호출 대상: 이 Agent만, 만료: 심사 기간 12/18 이후까지), 공모전이 안내하는 방법으로 전달합니다. 기획서 양식은 API 키를 적지 말라고 하므로 **기획서에는 넣지 않습니다.**
- 운영 중인 동안 시간당 자원 사용료가 붙습니다. 심사(12/15~18)가 끝날 때까지 MCP 서버와 Agent 릴리즈를 모두 **운영 중**으로 둡니다.
- 호출 한도: API 키 하나당 1분에 70건. 시연·점검 때 짧은 시간에 몰아서 호출하지 않습니다.
