"""MCP 서버: core의 5개 함수를 도구로 노출한다. 로직은 core에만 있다.

실행 (stdio):           uv run python mcp_server.py
실행 (streamable-http): uv run python mcp_server.py --http   → http://127.0.0.1:8000/mcp
                        (MCP_HOST, MCP_PORT 환경변수로 변경)
외부 주소(예: 0.0.0.0)로 열 때는 MCP_ALLOWED_HOSTS와 MCP_AUTH_TOKEN이 필수다(없으면 시작하지 않음).

플랫폼 모드 (MCP_PLATFORM=1, Dockerfile이 켬): Be My Agent Builder처럼 관리형 게이트웨이 뒤에서만 쓴다.
    외부 접근 인증은 게이트웨이(워크스페이스 API 키)가 맡으므로 이 서버의 토큰·호스트 검사를 요구하지 않고,
    여러 컨테이너로 늘어나도 되게 세션을 두지 않는다(stateless). 요청 본문은 64KB로 제한한다.
    MCP_AUTH_TOKEN을 따로 주면 플랫폼 모드에서도 토큰을 검사한다.
"""
from __future__ import annotations

import hmac
import logging
import os
import sys
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field

import core
from core import config as C

Gu = Annotated[str, Field(max_length=20, description="서울 자치구(25개 구 모두 지원). 예: '마포구', '마포', '서울 마포구'")]
Industry = Annotated[str, Field(max_length=20, description=f"업종. 지원: {', '.join(C.INDUSTRY_LABEL.values())} ('중국집', '빵집', '네일' 같은 별칭도 가능)")]
AreaCode = Annotated[int, Field(description="상권배후지 코드 (search_regions 결과의 code). 예: 3110579")]
Budget = Annotated[float | None, Field(description=f"창업 예산(만원), {C.BUDGET_MIN_MANWON}~{C.BUDGET_MAX_MANWON:,}")]
AreaM2 = Annotated[float | None, Field(description="예산 확인용 매장 면적(㎡, 10~1000). 생략 시 업종별 가정값 사용")]
Experience = Annotated[Literal["없음", "1년 미만", "1~3년", "3년 이상"] | None, Field(description="창업·업종 경험")]

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

mcp = MCPServer(
    name="sangwon-agent",
    title=f"{C.AGENT_NAME} ({C.AGENT_TAGLINE})",
    version=C.CORE_VERSION,
    instructions=(
        "서울 25개 자치구의 11개 업종(카페·치킨·편의점·한식·중식·분식·호프·주점·제과점·패스트푸드·미용실·네일숍) 후보 상권을 비교합니다. "
        "모든 숫자는 도구가 고정된 공공데이터로 계산합니다. 도구 결과에 없는 수치를 만들지 마세요. "
        "점수는 성공 확률이 아니라 서울 전체 같은 업종 상권배후지 안의 상대 순위(0~100)입니다. "
        "보통 순서: search_regions → compare_regions 또는 create_report → 필요 시 get_risk_notes."
    ),
)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def search_regions(gu: Gu | None = None, industry: Industry | None = None) -> dict[str, Any]:
    """지원 범위를 확인하거나, 구 안의 상권배후지 목록(코드·이름·행정동)을 조회합니다.
    인자 없이 부르면 지원 지역·업종을, gu만 주면 배후지 목록을, industry까지 주면 매출 데이터 유무와 총점을 함께 돌려줍니다."""
    return core.search_regions(gu, industry)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def analyze_region(area_code: AreaCode, industry: Industry, budget_manwon: Budget = None,
                   area_m2: AreaM2 = None) -> dict[str, Any]:
    """상권배후지 1곳의 6개 항목(수요·경쟁·매출·안정성·비용·성장성) 점수, 총점, 판정, 근거 수치, 예산 대비 임대료를 돌려줍니다.
    context 필드에는 상권 환경 참고 지표(상권변화지표·집객시설·아파트·공실률)가 있으며, 점수에는 쓰이지 않았습니다(used_in_score=false)."""
    return core.analyze_region(area_code, industry, budget_manwon, area_m2)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def compare_regions(industry: Industry, gu: Gu | None = None, budget_manwon: Budget = None,
                    area_codes: Annotated[list[int] | None, Field(min_length=2, max_length=3, description="직접 비교할 배후지 코드 2~3개. 생략하면 gu 안의 총점 상위 곳을 고름")] = None,
                    top_n: Annotated[int, Field(ge=2, le=3, description="자동 선정 시 후보 수(2~3)")] = 3,
                    area_m2: AreaM2 = None) -> dict[str, Any]:
    """후보 상권 2~3곳을 비교합니다. area_codes를 주면 그 곳들을, 없으면 gu 안에서 총점 상위 top_n곳을 비교합니다.
    후보마다 점수·판정과 함께 점수 미반영 참고 지표(context)를 돌려줍니다."""
    return core.compare_regions(gu, industry, budget_manwon, area_codes, top_n, area_m2)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def get_risk_notes(area_code: AreaCode, industry: Industry, budget_manwon: Budget = None,
                   experience: Experience = None, area_m2: AreaM2 = None) -> dict[str, Any]:
    """데이터 기반 위험 메모(폐업률·과밀·매출 감소·매출 쏠림·예산 부담 등)와 계약 전 확인 목록을 돌려줍니다."""
    return core.get_risk_notes(area_code, industry, budget_manwon, experience, area_m2)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def create_report(gu: Gu, industry: Industry,
                  budget_manwon: Annotated[float, Field(description="창업 예산(만원)")],
                  experience: Experience = None,
                  area_codes: Annotated[list[int] | None, Field(min_length=2, max_length=3, description="직접 비교할 배후지 코드 2~3개(선택)")] = None,
                  area_m2: AreaM2 = None) -> dict[str, Any]:
    """후보 비교·점수·추천/비추천·근거·상권 환경 참고 지표·계약 전 확인할 점을 담은 Markdown 리포트를 만듭니다(LLM 없이 템플릿으로 생성).
    report_markdown 필드를 그대로 보여 주면 됩니다."""
    return core.create_report(gu, industry, budget_manwon, experience, area_codes, area_m2, use_llm=False)


LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
PUBLIC_PATHS = {"/health"}  # 토큰 없이 열어 두는 경로 (배포 플랫폼의 상태 확인용, 민감 정보 없음)


@mcp.custom_route("/health", methods=["GET"])
async def health(request):
    from starlette.responses import JSONResponse

    try:
        info = core.validate_data()
        return JSONResponse({"status": "ok", "build_version": info["build_version"], "core_version": C.CORE_VERSION})
    except core.DataError:
        return JSONResponse({"status": "error"}, status_code=503)


class BearerTokenMiddleware:
    """HTTP 요청에 Authorization: Bearer <MCP_AUTH_TOKEN>이 없으면 401로 거절하는 ASGI 미들웨어."""

    def __init__(self, app, token: str):
        self.app, self.token = app, token.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("path") not in PUBLIC_PATHS:
            auth = dict(scope.get("headers") or []).get(b"authorization", b"")
            if not hmac.compare_digest(auth, b"Bearer " + self.token):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b'{"error":"unauthorized"}'})
                return
        await self.app(scope, receive, send)


PLATFORM_MAX_BODY = 64 * 1024  # 도구 입력은 수백 바이트면 충분하다


def platform_mode(env=None) -> bool:
    env = os.environ if env is None else env
    return (env.get("MCP_PLATFORM") or "").strip().lower() in ("1", "true", "yes")


def http_app(host: str, env: dict | None = None):
    """streamable-http ASGI 앱을 만든다.
    - 로컬 주소: SDK 기본 DNS rebinding 보호(localhost만 허용)
    - 외부 주소: MCP_ALLOWED_HOSTS(쉼표 구분)와 MCP_AUTH_TOKEN(32자 이상)이 둘 다 있어야 시작한다
    - MCP_AUTH_TOKEN이 있으면 주소와 관계없이 토큰을 검사한다
    """
    env = os.environ if env is None else env
    token = env.get("MCP_AUTH_TOKEN") or None
    if platform_mode(env):
        # 게이트웨이가 넘겨주는 Host 값을 미리 알 수 없으므로 호스트 검사는 끈다(외부 노출은 게이트웨이가 통제)
        app = mcp.streamable_http_app(host=host, stateless_http=True, max_request_body_size=PLATFORM_MAX_BODY,
                                      transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
        return BearerTokenMiddleware(app, token) if token else app
    security = None
    if host not in LOCAL_HOSTS:
        allowed = [h.strip() for h in env.get("MCP_ALLOWED_HOSTS", "").split(",") if h.strip()]
        if not allowed or not token:
            raise SystemExit("외부 주소로 MCP HTTP 서버를 열려면 MCP_ALLOWED_HOSTS와 MCP_AUTH_TOKEN을 모두 설정해야 합니다.")
        if len(token) < C.MCP_TOKEN_MIN_LENGTH:  # 토큰 값은 메시지에 넣지 않는다
            raise SystemExit(f"외부 주소용 MCP_AUTH_TOKEN은 {C.MCP_TOKEN_MIN_LENGTH}자 이상이어야 합니다. "
                             "README의 토큰 생성 명령으로 만드세요.")
        origins = [o.strip() for o in env.get("MCP_ALLOWED_ORIGINS", "").split(",") if o.strip()]
        security = TransportSecuritySettings(enable_dns_rebinding_protection=True,
                                             allowed_hosts=allowed, allowed_origins=origins)
    app = mcp.streamable_http_app(host=host, transport_security=security)
    return BearerTokenMiddleware(app, token) if token else app


def main() -> None:
    # 로그는 stderr로만 (stdio 방식에서 stdout은 MCP 통신 채널)
    logging.basicConfig(stream=sys.stderr, level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        core.validate_data()
    except core.DataError as e:
        print(f"[데이터 오류] {e}", file=sys.stderr)
        raise SystemExit(1)
    if "--http" in sys.argv:
        import uvicorn

        host = os.environ.get("MCP_HOST") or ("0.0.0.0" if platform_mode() else "127.0.0.1")
        uvicorn.run(http_app(host), host=host, port=C.port_setting("MCP_PORT", 8000), log_level="warning")
    else:
        mcp.run("stdio")


if __name__ == "__main__":
    main()
