# 상권배송 · 후보 상권 비교 에이전트

**미래물류단** · 2026 Be My Agent 출품작

임대 계약 전에 후보 상권 2~3곳을 같은 기준으로 비교하는 도구입니다. 대상은 예비 창업자입니다.

- **입력:** 지역(서울 25개 자치구), 업종 11개(카페·치킨·편의점·한식·중식·분식·호프·주점·제과점·패스트푸드·미용실·네일숍), 예산(만원), 경험(선택)
- **출력:** 후보 2~3곳 비교, 6개 항목 점수, 추천·조건부·비추천 판정, 근거 수치, 계약 전 확인할 점
- **원칙:**
  - 숫자는 코드가 고정 데이터로 계산합니다. LLM은 그 숫자를 해석만 하고, 없는 수치는 만들지 않습니다.
  - 점수는 성공 확률이 아니라 **서울 전체 같은 업종 상권배후지 안의 상대 순위(0~100)**입니다.

## 구성

| 층 | 파일 | 역할 |
|---|---|---|
| 로직 | `core/` | 점수 계산, 조회, 리포트. UI·네트워크 없음 |
| 도구 | `mcp_server.py` | core의 5개 함수를 MCP 도구로 노출 |
| 화면 | `app.py` | Gradio 입력·결과 화면 |
| 데이터 | `data/build/` | 가공 데이터(읽기 전용). `scripts/build_data.py`로 재생성 |

리포트에는 점수 외에 상권 환경 참고 지표(상권변화지표·집객시설·아파트·공실률, 점수 미반영)도 함께 나옵니다. 출처·기준일·한계는 [DATA_NOTES.md](DATA_NOTES.md)에 적었습니다.

| 문서 | 내용 |
|---|---|
| [docs/SUBMISSION_SUMMARY.md](docs/SUBMISSION_SUMMARY.md) | 심사 기준 5개별 근거를 담은 한 장 요약 |
| [docs/PROPOSAL_DRAFT.md](docs/PROPOSAL_DRAFT.md) | 기획(제안)서 원고와 테스트 시나리오 9개 |
| [docs/RIGHTS_AND_LICENSES.md](docs/RIGHTS_AND_LICENSES.md) | 외부 데이터·라이브러리·서비스의 권리와 이용 조건 |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 시연 영상 대본(5분 이내) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 구성도, 요청 처리 흐름, 데이터 파이프라인 |
| [FEATURE_MAP.md](FEATURE_MAP.md) | 기획 항목별 구현 위치와 검증 테스트 |

## 실행

```powershell
uv sync
```

```powershell
uv run python app.py
```
→ http://127.0.0.1:7860

```powershell
uv run python mcp_server.py
```
→ MCP stdio 서버. `--http`를 붙이면 http://127.0.0.1:8000/mcp (streamable-http)로 뜹니다. 주소와 포트는 `MCP_HOST`, `MCP_PORT` 환경변수로 바꿀 수 있습니다(포트가 1~65535 정수가 아니면 시작하지 않음). 상태 확인은 `GET /health`(토큰 없이 접근 가능, 데이터 버전만 응답)입니다.

```powershell
uv run python -m pytest
```

CI: GitHub Actions가 push마다 Ubuntu와 Windows에서 pytest를 실행하고, `requirements.txt`가 `uv.lock`과 일치하는지와 알려진 취약점(`pip-audit`)을 검사합니다 (`.github/workflows/test.yml`, 읽기 전용 권한, 액션은 커밋 해시로 고정). Dependabot이 매주 `uv.lock`과 GitHub 액션의 업데이트를 확인합니다 (`.github/dependabot.yml`). Dependabot PR을 병합한 뒤에는 아래 명령으로 `requirements.txt`를 다시 내보내야 main의 일치 검사가 통과합니다.

로그: 화면과 MCP 서버는 호출마다 한 줄(함수, 지역, 업종, 예산 구간, 결과 코드, 걸린 시간)을 stderr에 남깁니다. 정확한 예산이나 자유 입력은 남기지 않습니다. 수준은 `LOG_LEVEL`(기본 INFO)로 바꿉니다.

배포 플랫폼이 pip를 쓰는 경우를 위해 실행용 의존성을 `requirements.txt`로 내보내 두었습니다(빌드·테스트 도구 제외). 의존성을 바꾼 뒤에는 다시 내보냅니다.

```powershell
uv export --no-default-groups --group llm --no-hashes --no-emit-project --format requirements-txt -o requirements.txt
```

## Be My Agent Builder 배포 (공모전 운영 엔드포인트)

Builder는 카드형 플로우 편집기이므로, **MCP 서버를 Builder가 이 저장소의 `Dockerfile`로 빌드해 띄우고(Git 소스 빌드)**, Builder의 에이전트 카드가 그 도구를 부르는 구성으로 올립니다. 등록 값, 에이전트 지시문, Playground 확인 입력, Endpoint 호출 방법은 [docs/BUILDER_SETUP.md](docs/BUILDER_SETUP.md)에 있습니다.

- 컨테이너는 `MCP_PLATFORM=1`(플랫폼 모드)로 `0.0.0.0:8000`에서 Streamable HTTP를 엽니다. 외부 접근 인증은 Builder 게이트웨이(워크스페이스 API 키)가 맡고, 서버는 세션 없이(stateless) 동작하며 요청 본문을 64KB로 제한합니다.
- 이미지에는 `.dockerignore` 허용 목록에 있는 것(`core/`, `data/build/`, `mcp_server.py`, `requirements.txt`)만 들어갑니다. `.env`와 원본 데이터는 들어가지 않습니다.

## 배포 체크리스트 (Gradio 화면을 따로 띄울 때)

빌더 플랫폼 가이드(2026-12-04 공개 예정)를 보고 맞출 항목입니다.

| 항목 | 값 |
|---|---|
| 설치 | `pip install -r requirements.txt` (또는 `uv sync --locked`) |
| 화면 시작 명령 | `python app.py` |
| 화면 주소·포트 | 플랫폼이 `PORT`를 주면 자동으로 `0.0.0.0:PORT`에 엽니다. 직접 정하려면 `GRADIO_SERVER_NAME`, `GRADIO_SERVER_PORT` |
| MCP 서버(필요 시) | `python mcp_server.py --http`, `MCP_HOST`·`MCP_PORT`. 외부 주소로 열려면 `MCP_ALLOWED_HOSTS`와 32자 이상 `MCP_AUTH_TOKEN` 필수. 상태 확인 `GET /health` |
| 비밀 값(플랫폼 비밀 설정에 등록) | `LLM_API_KEY`, `MCP_AUTH_TOKEN`(MCP를 외부에 열 때) |
| 일반 설정 | `LLM_ENABLED=1`, `LLM_PROVIDER`, `LLM_MODEL`, `LLM_MAX_CALLS_PER_HOUR`, `LLM_MAX_CALLS_PER_SESSION` (AI 해석을 쓸 때만) |
| 함께 올려야 하는 파일 | `core/`, `app.py`, `mcp_server.py`, `assets/`(로고·파비콘), `data/build/`(Parquet 6개 + `meta.json`), `requirements.txt`. `data/raw/`는 필요 없음 |
| 외부 네트워크 | 핵심 기능은 필요 없음. AI 해석을 켜면 제공자 API(api.openai.com 또는 api.anthropic.com)만 사용 |
| 배포 후 확인 | 예시 버튼 "마포구 · 카페 · 3,000만원" → 마포역 4번 63.8 추천이 나오면 데이터와 계산이 정상입니다 |

MCP 클라이언트(예: Claude Desktop) 설정 예시:

```json
{
  "mcpServers": {
    "sangwon-agent": {
      "command": "uv",
      "args": ["--directory", "E:/market-area", "run", "python", "mcp_server.py"]
    }
  }
}
```

## MCP 도구

| 도구 | 하는 일 |
|---|---|
| `search_regions` | 지원 범위, 구 안의 상권배후지 목록 |
| `analyze_region` | 1곳의 6개 항목 점수·판정·근거·예산 대비 임대료 |
| `compare_regions` | 2~3곳 비교(직접 지정하거나, 구 안에서 상위 곳 자동 선정) |
| `get_risk_notes` | 데이터 기반 위험 메모와 계약 전 확인 목록 |
| `create_report` | Markdown 리포트(LLM 없이 템플릿으로 생성) |

모든 도구는 읽기 전용이고, 같은 입력이면 같은 결과를 돌려줍니다. 지원하지 않는 지역·업종은 `UNSUPPORTED_REGION` / `UNSUPPORTED_INDUSTRY` 오류로 응답합니다. 예상하지 못한 내부 오류는 내부 경로를 숨긴 `INTERNAL_ERROR`로 돌려주고, 자세한 내용은 서버 로그(stderr)에만 남깁니다.

## 보안 설정

| 대상 | 기본 동작 | 외부 공개 시 |
|---|---|---|
| MCP stdio | 로컬 프로세스 간 통신만 | 해당 없음 |
| MCP HTTP | `127.0.0.1`에서만 열림, SDK의 호스트 검사(DNS rebinding 방지) 켜짐 | `MCP_HOST`를 외부 주소로 바꾸면 `MCP_ALLOWED_HOSTS`와 `MCP_AUTH_TOKEN`(**32자 이상**)이 **둘 다 있어야** 시작합니다. 요청마다 `Authorization: Bearer <토큰>`을 검사합니다. 토큰 생성: `uv run python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| Gradio 화면 | `127.0.0.1`, `share` 링크 없음, 사용 통계 전송 끔. 화면 글꼴(IBM Plex Sans KR)은 브라우저가 Google Fonts에서 불러옵니다(실패하면 시스템 글꼴로 표시). 화면 이벤트는 API로 열지 않음(`api_visibility="private"`). AI 해석은 서버에 보관한 분석 결과(`gr.State`)로만 생성 | `GRADIO_SERVER_NAME=0.0.0.0` (배포 플랫폼 설정). 대기열 최대 64건, 분석 동시 4건·AI 해석 동시 2건으로 제한 |
| LLM 해석 | **꺼짐** (`LLM_ENABLED=0`), 제공자 공식 API 주소로 고정 | 켜면 시간당 서버 전체 `LLM_MAX_CALLS_PER_HOUR`회(기본 20), 화면 접속자 1명당 `LLM_MAX_CALLS_PER_SESSION`회(기본 5)로 제한, 응답 길이 1,000토큰 제한. 한도 값이 잘못되면 기본값을 씁니다 |

키와 토큰은 `.env`(저장소 제외)나 배포 플랫폼의 비밀 값에만 넣습니다. 변수 이름은 `.env.example`에 있습니다.

## LLM 해석 (선택)

> 검증 상태: **OpenAI**(`gpt-5.4-mini`)로 실제 호출해 리포트 해석이 생성되고 숫자 검사를 통과하는 것을 확인했습니다(2026-11-28). **Anthropic** 경로는 키가 없어 실제 호출은 확인하지 못했고, 설정 점검·흐름만 테스트했습니다.

`.env.example`을 `.env`로 복사하고 아래를 채우면 화면의 "AI 해석 덧붙이기"가 켜집니다.

| 변수 | 설명 |
|---|---|
| `LLM_ENABLED` | `1`이어야 켜짐 (기본 꺼짐) |
| `LLM_PROVIDER` | `anthropic` 또는 `openai`. 비우면 키 접두어로 판단 |
| `LLM_API_KEY` | 선택한 제공자의 키. 키 형식과 제공자가 맞지 않으면 호출 전에 막음 |
| `LLM_MODEL` | Anthropic은 기본 `claude-opus-5-5`, OpenAI는 **필수** |

- LLM 호출은 `core/llm.py` 한 파일에만 있습니다.
- 같은 리포트에는 같은 해석을 돌려주도록 서버 프로세스 안에서 캐시합니다(다시 호출하지 않고 한도도 쓰지 않음). 서버를 다시 시작하면 문장이 달라질 수 있어 화면에 "참고용"이라고 표시합니다. 점수·순위·판정은 항상 같습니다.
- API 주소는 제공자 공식 주소로 고정합니다. 다른 프로그램이 설정한 `ANTHROPIC_BASE_URL`, `OPENAI_BASE_URL`, `OPENAI_API_KEY`는 읽지 않습니다.
- 리포트에 없는 숫자가 들어간 해석은 자동으로 버립니다.
- 키가 없어도 모든 기능이 동작합니다.
- MCP 도구는 LLM을 부르지 않습니다. 호출하는 쪽의 모델이 해석을 맡습니다.

## 지원하지 않는 것

전국 단위, 실시간 데이터, 지도 시각화, 실제 매물 시세(보증금·권리금)는 지원하지 않습니다.
