# 외부 코드·데이터·도구의 권리와 이용 조건

> 공모전 "기타 증빙·설명 자료(PDF)"용 원고입니다. 2026-12-01 기준으로 확인했습니다.
> 팀명: 미래물류단 · 에이전트: 상권배송

## 1. 작품의 성격

- 이 작품은 2026 Be My Agent 공모전을 위해 **새로 만든 작품**입니다. 저장소의 첫 커밋은 2026-11-28입니다.
- 팀이 예전에 만든 같은 이름의 프로젝트(market-area)가 있었지만, **그 코드는 이 작품에 복사하지 않았고, 이전 프로젝트를 다른 공모전에 출품한 적도 없습니다.** 따라서 기존 작품과 개선 부분의 구분은 해당하지 않습니다.
- 개발 도구: 코드 작성·문서 작성·테스트에 **AI 코딩 도구 Claude**(Anthropic, Claude Code)를 사용했습니다. 기획, 데이터 선택, 결과 검토와 최종 판단은 팀이 했습니다.

## 2. 외부 데이터

모든 데이터는 공공데이터이며, 각 데이터셋 페이지에서 이용 조건을 직접 확인했습니다. 모두 **이용허락범위 제한 없음**으로 표기되어 있고, 서울 열린데이터광장 데이터는 제3저작권자가 "없음"입니다. 페이지에 공공누리 유형 번호는 따로 표시되어 있지 않습니다.

| 데이터 | 제공 기관 | 데이터셋 페이지 | 이용 조건 | 이 작품에서의 사용 |
|---|---|---|---|---|
| 서울시 상권분석서비스: 상주인구·직장인구·길단위인구·점포·추정매출·영역 (상권배후지) | 서울신용보증재단 (서울 열린데이터광장) | OA-15583 · OA-15570 · OA-15582 · OA-15578 · OA-15573 · OA-22159 | 이용허락범위 제한 없음, 제3저작권자 없음 | 6개 점수 항목 계산(수요·경쟁·매출·안정성·성장성), 배후지 영역 |
| 서울시 상권분석서비스: 상권변화지표(행정동)·집객시설·아파트 (상권배후지) | 서울신용보증재단 (서울 열린데이터광장) | OA-15575 · OA-15581 · OA-15574 | 이용허락범위 제한 없음, 제3저작권자 없음 | 참고 지표(점수 미반영) |
| 상업용부동산 임대동향조사 지역별 임대료(소규모 상가·집합 상가) | 한국부동산원 (R-ONE, 공공데이터포털) | 공공데이터포털 15069766 · 15069791 | 이용허락범위 제한 없음 | 비용 점수(소규모 상가), 참고(집합 상가) |
| 상업용부동산 임대동향조사 지역별 공실률(소규모 상가) | 한국부동산원 (R-ONE, 공공데이터포털) | 공공데이터포털 15069726 | 이용허락범위 제한 없음 | 참고 지표(점수 미반영) |
| 상가(상권)정보 2026.09 | 소상공인시장진흥공단 (공공데이터포털) | 공공데이터포털 15083033 | 이용허락범위 제한 없음 | 참고 점포 수(점수 미반영) |

데이터셋 페이지 주소
- 서울 열린데이터광장: `https://data.seoul.go.kr/dataList/<ID>/S/1/datasetView.do` (예: OA-15573)
- 공공데이터포털: `https://www.data.go.kr/data/<번호>/fileData.do` (예: 15069766)

**가공과 출처 표시**
- 원본은 수정하지 않고, `scripts/build_data.py`로 배후지 × 업종 지표표를 만들어 씁니다(원본 파일의 SHA-256을 `data/build/meta.json`에 기록).
- 임대료·공실률은 조사 상권을 자치구에 연결해 평균을 냈습니다(연결표 `scripts/rent_area_mapping.csv`는 팀이 작성).
- 출처는 화면("데이터 현황" 탭), 리포트 4절, `DATA_NOTES.md`에 표시합니다.
- 가공 데이터(`data/build`)는 저장소에 포함되고, 원본(`data/raw`)은 포함하지 않습니다.

## 3. 외부 코드 (라이브러리)

이 작품은 아래 오픈소스 라이브러리를 **수정하지 않고 의존성으로 설치해** 사용합니다. 라이브러리 코드를 저장소에 복사해 넣지 않았습니다.

### 직접 사용하는 라이브러리

| 라이브러리 | 용도 | 라이선스 |
|---|---|---|
| Gradio 6.32.0 | 화면 | Apache-2.0 |
| MCP Python SDK (mcp) 2.3.0 | MCP 서버 | MIT |
| pandas 3.1.1 | 데이터 처리 | BSD-3-Clause |
| pyarrow 26.0.1 | Parquet 읽기·쓰기 | Apache-2.0 |
| openai 3.60.0 | AI 해석(선택) | Apache-2.0 |
| anthropic 2.14.0 | AI 해석(선택) | Apache-2.0 |
| pyproj · shapely · pyshp | 데이터 가공 시 공간 매핑(실행에는 불필요) | MIT · BSD-3-Clause · MIT |
| pytest | 테스트(실행에는 불필요) | MIT |

- 실행에 설치되는 전체 패키지(간접 의존성 포함)는 아래 부록에 있습니다. 대부분 MIT·BSD·Apache 계열이고, `certifi`·`orjson`·`tqdm`은 MPL-2.0을 포함합니다. MPL-2.0의 소스 제공 의무는 그 소프트웨어를 배포할 때 생기는데, 이 작품은 해당 패키지를 저장소에 넣어 배포하지 않고 공식 패키지 저장소(PyPI)에서 수정 없이 설치해 쓰므로 추가로 할 일이 없습니다.
- 버전은 `uv.lock`으로 고정했고, 실행용 목록은 `requirements.txt`에 있습니다. 알려진 취약점은 `pip-audit`로 검사합니다(2026-12-01 기준 없음).

## 4. 외부 서비스·모델

| 서비스 | 용도 | 비고 |
|---|---|---|
| Be My Agent Builder (Model Connectors: qwen-gen) | 운영 Agent의 모델(도구 호출과 결과 설명) | 점수·판정·금액은 MCP 서버의 코드가 계산 |
| OpenAI API 또는 Anthropic API | 보조 Gradio 화면의 AI 해석(선택 기능) | 기본 꺼짐. 리포트 내용만 보내고 개인정보는 보내지 않음. 키는 환경변수(비밀 설정)에만 보관 |
| GitHub Actions | 자동 테스트 | 저장소 읽기 전용 권한 |

핵심 기능(점수·판정·리포트·MCP 도구)은 외부 서비스 없이 저장소의 가공 데이터만으로 동작합니다.

## 부록: 실행용 패키지 전체 목록과 라이선스

`requirements.txt`의 패키지와 데이터 가공용 패키지를 설치된 패키지 정보에서 자동으로 뽑았습니다.

| 패키지 | 버전 | 라이선스 |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anthropic | 2.14.0 | Apache Software License |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| audioop-lts | (조건부 설치: 이 환경에는 설치되지 않음) | - |
| brotli | 1.2.1 | MIT |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD License |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| docstring-parser | 0.18.0 | MIT License |
| fastapi | 0.165.0 | MIT |
| filelock | 4.3.2 | MIT |
| fsspec | 2026.9.0 | BSD-3-Clause |
| gradio | 6.32.0 | Apache-2.0 |
| gradio-client | 2.7.2 | Apache-2.0 |
| groovy | 0.1.2 | MIT License |
| h11 | 0.16.0 | MIT License |
| hf-gradio | 0.4.1 | MIT |
| hf-xet | 1.8.0 | Apache-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.16.2 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx2 | 2.16.2 | BSD-3-Clause |
| httpx2-jsfetch | (조건부 설치: 이 환경에는 설치되지 않음) | - |
| huggingface-hub | 2.5.0 | Apache Software License |
| idna | 3.20 | BSD-3-Clause |
| jinja2 | 3.1.6 | BSD License |
| jiter | 0.19.0 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| markdown-it-py | 4.3.0 | MIT License |
| markupsafe | 3.0.4 | BSD-3-Clause |
| mcp | 2.3.0 | MIT License |
| mcp-types | 2.3.0 | MIT License |
| mdurl | 0.1.2 | MIT License |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| openai | 3.60.0 | Apache-2.0 |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pandas | 3.1.1 | BSD-3-Clause |
| pillow | 13.0.0 | MIT-CMU |
| pyarrow | 26.0.1 | Apache-2.0 |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| pydub | 0.25.1 | MIT License |
| pygments | 2.21.0 | BSD-2-Clause |
| pyjwt | 2.15.1 | MIT |
| pyproj | 3.8.0 | MIT |
| pyshp | 3.1.9 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pytz | 2026.6 | MIT License |
| pywin32 | 312 | Python Software Foundation License |
| pyyaml | 6.0.4 | MIT License |
| referencing | 0.37.0 | MIT |
| rich | 15.0.0 | MIT License |
| rpds-py | 2026.9.1 | MIT |
| safehttpx | 0.1.7 | MIT License |
| semantic-version | 2.10.0 | BSD License |
| shapely | 2.2.0 | BSD-3-Clause |
| shellingham | 1.5.4 | ISC License (ISCL) |
| sniffio | 1.3.1 | MIT License; Apache Software License |
| sse-starlette | 3.7.1 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| tomlkit | 0.14.0 | MIT License |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typer | 0.29.3 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |
