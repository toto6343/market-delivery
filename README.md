# 상권 비교 에이전트

임대 계약 전에 후보 상권 2~3곳을 같은 기준으로 비교하는 도구입니다. 대상은 예비 창업자입니다.

- **입력:** 지역(서울 성동구·마포구·강남구), 업종(카페·치킨·편의점), 예산(만원), 경험(선택)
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

출처·기준일·한계는 [DATA_NOTES.md](DATA_NOTES.md)에 적었습니다.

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
→ MCP stdio 서버. `--http`를 붙이면 http://127.0.0.1:8000/mcp (streamable-http)로 뜹니다.

```powershell
uv run python -m pytest
```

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

모든 도구는 읽기 전용이고, 같은 입력이면 같은 결과를 돌려줍니다. 지원하지 않는 지역·업종은 `UNSUPPORTED_REGION` / `UNSUPPORTED_INDUSTRY` 오류로 응답합니다.

## LLM 해석 (선택)

`.env.example`을 `.env`로 복사하고 `LLM_API_KEY`(필요하면 `LLM_MODEL`도)를 넣으면, 화면의 "AI 해석 덧붙이기"가 켜집니다.

- LLM 호출은 `core/llm.py` 한 파일에만 있습니다.
- 리포트에 없는 숫자가 들어간 해석은 자동으로 버립니다.
- 키가 없어도 모든 기능이 동작합니다.
- MCP 도구는 LLM을 부르지 않습니다. 호출하는 쪽의 모델이 해석을 맡습니다.

## 지원하지 않는 것

전국 단위, 실시간 데이터, 지도 시각화, 유동인구, 실제 매물 시세(보증금·권리금)는 지원하지 않습니다.
