# 구성과 처리 흐름

이 문서는 상권배송(후보 상권 비교 에이전트)이 **어떤 부품으로 이루어져 있고, 요청 하나를 어떤 순서로 처리하는지** 설명합니다.
기능별 구현 위치와 검증 테스트는 [FEATURE_MAP.md](../FEATURE_MAP.md), 데이터 출처와 한계는 [DATA_NOTES.md](../DATA_NOTES.md)에 있습니다.

## 1. 전체 구성

```mermaid
flowchart LR
    subgraph RAW["공공데이터 원본 (data/raw, 저장소 제외)"]
        R1["서울시 상권분석서비스<br/>추정매출·점포·인구·영역(SHP)"]
        R2["한국부동산원<br/>지역별 임대료"]
        R3["소상공인 상가정보<br/>점포 위치"]
        R4["상권변화지표·집객시설·아파트<br/>소규모 상가 공실률<br/>(참고 지표)"]
    end
    B["scripts/build_data.py<br/>한 번만 실행"]
    D[("data/build<br/>Parquet 6개 + meta.json<br/>저장소에 포함")]
    subgraph CORE["core/ (네트워크 없음)"]
        C1["점수 계산<br/>scoring.py"]
        C2["조회·비교·위험 메모<br/>tools.py"]
        C3["리포트 템플릿<br/>report.py"]
    end
    L["core/llm.py<br/>AI 해석 (선택)"]
    M["mcp_server.py<br/>MCP 도구 5개"]
    G["app.py<br/>Gradio 화면"]
    U1(["예비 창업자<br/>(브라우저)"])
    U2(["MCP 클라이언트<br/>(다른 에이전트)"])
    API[["OpenAI / Anthropic API"]]

    R1 & R2 & R3 & R4 --> B --> D --> C1 --> C2 --> C3
    C2 --> M --> U2
    C3 --> G --> U1
    G -. "AI 해석을 켰을 때만" .-> L -.-> API
```

| 층 | 파일 | 하는 일 | 하지 않는 일 |
|---|---|---|---|
| 데이터 가공 | `scripts/build_data.py` | 원본을 읽어 배후지 × 업종 지표표를 만듦 | 실행 중에는 쓰이지 않음 (미리 만들어 둠) |
| 로직 | `core/` | 점수, 비교, 판정, 위험 메모, 리포트 | 네트워크 호출, 화면 처리 |
| 도구 | `mcp_server.py` | core 함수 5개를 MCP 도구로 노출 (stdio / HTTP) | 계산 (core를 그대로 호출) |
| 화면 | `app.py` | 입력을 받고 결과를 표·그래프·리포트로 보여 줌 | 계산 (core를 그대로 호출) |
| AI 해석 | `core/llm.py` | 완성된 리포트를 3~5문장으로 풀어 씀 | 숫자 계산, 점수·판정 변경 |

화면과 MCP는 **같은 core 함수**를 부르므로 결과가 같습니다(`tests/test_mcp.py`의 `test_mcp_result_equals_core`).

## 2. 요청 하나의 처리 흐름

입력 "마포구 · 카페 · 예산 3,000만원"이 결과가 되기까지의 순서입니다.

```mermaid
sequenceDiagram
    actor U as 이용자
    participant G as 화면 / MCP
    participant T as core.tools
    participant S as core.scoring
    participant R as core.report
    participant L as core.llm (선택)

    U->>G: 지역, 업종, 예산, 경험
    G->>T: create_report(...)
    T->>T: ① 입력 검증 (지원 범위·예산 범위)
    T->>S: ② 업종 점수표 요청
    S-->>T: 서울 1,071개 배후지의 6개 항목 백분위·총점
    T->>T: ③ 후보 선정: 구 안 총점 상위 3곳<br/>(매출 없음·결측 2개 이상 제외, 같은 매출 공유 배후지는 1곳만)
    T->>T: ④ 판정 (60점 이상 추천 / 40~60 조건부 / 40 미만 비추천)<br/>⑤ 예산 대비 임대료, 위험 메모, 계약 전 확인 목록
    T->>R: ⑥ 리포트 작성 (템플릿)
    R-->>G: 비교 결과 + Markdown 리포트
    G-->>U: 표·그래프·리포트 표시 (여기까지 AI 없음)
    opt AI 해석을 켰을 때
        G->>L: 리포트 전달
        L->>L: ⑦ 한도 확인 (서버 전체·접속자별), 캐시 확인
        L->>L: ⑧ 해석 생성 후 숫자 검사<br/>(리포트에 없는 숫자가 있으면 버림)
        L-->>G: 해석 문장 또는 "AI 해석 없음: 이유"
    end
```

- ①~⑥은 고정 데이터만 쓰므로 **같은 입력이면 언제나 같은 결과**입니다. 시나리오 9개로 매번 확인합니다(`tests/test_scenarios.py`).
- 잘못된 입력은 ①에서 `UNSUPPORTED_REGION` 같은 오류 코드와 고치는 방법으로 거절합니다.
- ⑦~⑧은 선택입니다. 실패해도 ①~⑥의 결과는 그대로 보입니다.

## 3. 데이터 파이프라인

```mermaid
flowchart TD
    A["원본 파일 읽기<br/>파일명이 깨져 있어도 헤더로 종류 판별, 인코딩 자동 감지"]
    B["열 위치·이름 검증<br/>다르면 즉시 실패"]
    C["공간 매핑<br/>점포 좌표 → 배후지 영역(SHP, EPSG:5181)<br/>임대료 상권 → 자치구 (rent_area_mapping.csv)"]
    D["배후지 × 업종 지표 계산<br/>수요·경쟁·점포당 매출·폐업 비율(2024~2025)·성장률(2023→2025)"]
    E["Parquet 저장 + meta.json<br/>원본 SHA-256, 빌드 버전"]
    A --> B --> C --> D --> E
```

| 단계 | 결과 | 재현성 |
|---|---|---|
| 가공 | `areas`, `metrics`, `sales_yearly`, `rent_areas`, `rent_gu`, `context`(참고 지표) (Parquet) | 같은 원본이면 **바이트 단위로 같은 파일** |
| 점수 | 실행할 때 `metrics`에서 업종별 서울 전체 백분위 계산 | 같은 데이터면 같은 점수 |
| 검증 | 시작 시 `meta.json`·필수 열·지원 지역 데이터 확인, 문제 있으면 시작하지 않음 | `core.validate_data()` |

원본 파일은 저장소에 넣지 않고, 가공 결과만 넣습니다. 그래서 원본 없이도 실행과 테스트가 됩니다.

## 4. 코드와 AI의 역할 분담

| 일 | 담당 | 이유 |
|---|---|---|
| 점수, 순위, 판정, 임대료 계산 | **코드** | 같은 입력에 같은 결과가 나와야 함 |
| 후보 선정, 위험 메모, 확인 목록 | **코드** | 규칙이 문서와 테스트로 고정됨 |
| 리포트 문장 | **코드(템플릿)** | AI 없이도 완전한 결과 |
| 결과를 쉬운 말로 풀어 쓰기 | **AI (선택)** | 리포트 숫자만 인용 가능. 어기면 자동 폐기 |

AI는 기본으로 꺼져 있습니다. 켜도 점수·순위·판정은 바뀌지 않습니다.

## 5. MCP 도구

| 도구 | 입력 | 출력 | 언제 쓰나 |
|---|---|---|---|
| `search_regions` | 구, 업종 | 지원 범위, 배후지 목록(코드·이름·행정동) | 비교할 곳을 고르기 전 |
| `analyze_region` | 배후지 코드, 업종, (예산, 면적) | 1곳의 6개 항목 점수·판정·근거·예산 확인 | 한 곳을 자세히 볼 때 |
| `compare_regions` | 구, 업종, (예산, 배후지 2~3곳, 면적) | 후보 비교, 순위, 판정 | 후보끼리 비교할 때 |
| `get_risk_notes` | 배후지 코드, 업종, (예산, 경험, 면적) | 위험 메모, 계약 전 확인 목록 | 계약 전 점검 |
| `create_report` | 구, 업종, (예산, 경험, 배후지, 면적) | Markdown 리포트 | 결과를 문서로 받을 때 |

모든 도구는 읽기 전용(`readOnlyHint`)이고 결과를 구조화된 JSON으로 돌려줍니다. MCP에서는 AI 해석을 부르지 않습니다. 해석은 MCP를 부르는 쪽의 모델이 하면 됩니다.

## 6. 신뢰·안전 장치

| 위험 | 장치 |
|---|---|
| 지어낸 숫자 | AI 해석에 리포트에 없는 숫자가 있으면 폐기 |
| 결과가 매번 다름 | 고정 데이터, 시나리오 재실행 테스트, 동점 시 배후지 코드 순 정렬 |
| 데이터 결측·소표본 | 결측 항목은 50점 + "데이터 없음", 표본 적으면 "표본 적음", 매출 없으면 "판단 보류". 결측 항목이 판정을 바꿀 수 있으면 총점 범위와 경고 표시 |
| 비용 남용 | AI 기본 꺼짐, 시간당 호출 한도(서버 전체·접속자별), 응답 길이 제한, 캐시 |
| 외부 공개 시 무단 사용 | MCP HTTP는 허용 호스트와 32자 이상 토큰이 있어야 외부로 열림, 화면 이벤트는 API로 열지 않음 |
| 요청 폭주 | 화면 대기열 최대 64건, 분석 동시 4건·AI 해석 동시 2건 |
| 키 노출 | 키는 `.env`나 배포 플랫폼 비밀 값에만, 로그에는 내용·키를 남기지 않음 |

## 7. 배포 구성 (Be My Agent Builder)

```mermaid
flowchart LR
    U(["심사위원·이용자<br/>운영 Endpoint 호출"]) --> A["Builder Agent<br/>채팅 입력 → 에이전트 → 채팅 출력"]
    A -- "도구 호출" --> M["MCP 서버 컨테이너<br/>(이 저장소 Dockerfile, Git 소스 빌드)<br/>core + data/build"]
    A -. "모델" .-> L[["Builder Model Connectors"]]
```

| 구성 | 내용 |
|---|---|
| MCP 서버 | Builder가 `Dockerfile`로 빌드해 띄움. `MCP_PLATFORM=1`: `0.0.0.0:8000`, Streamable HTTP, stateless, 요청 본문 64KB 제한, 외부 인증은 Builder 게이트웨이 |
| Agent | 에이전트 카드 + MCP 도구 카드(도구 5개). 지시문은 [BUILDER_SETUP.md](BUILDER_SETUP.md) 3절 |
| 숫자의 출처 | 점수·순위·판정·금액은 모두 MCP 서버의 core가 계산. Builder 모델은 도구를 고르고 결과를 설명만 함 |
| 운영 Endpoint | Agent 릴리즈 주소 + `/agent/v1/run`, `x-api-key` 헤더 |

컨테이너와 같은 파일만 둔 폴더에서 플랫폼 모드로 띄워 `/health`와 도구 목록을 확인했고, 게이트웨이처럼 임의의 Host로 도구를 부르는 경우는 `test_platform_mode_serves_tools_behind_gateway`로 매번 확인합니다. Docker 이미지 빌드 자체는 Builder에서 처음 확인됩니다.
