"""모든 가중치·임계값·지원 범위를 모아 둔 단일 설정 파일."""
from __future__ import annotations

import os
from pathlib import Path

CORE_VERSION = "0.1.0"

DATA_DIR = Path(os.environ.get("SANGWON_DATA_DIR", Path(__file__).resolve().parents[1] / "data" / "build"))

# ── 지원 범위 ─────────────────────────────────────────────
# 서울 25개 자치구 전체 (행정 코드 순). 점수 비교 집단은 원래부터 서울 전체 배후지였으므로
# 지원 지역을 넓혀도 기존 후보의 점수·순위는 바뀌지 않는다
SUPPORTED_GU = ("종로구", "중구", "용산구", "성동구", "광진구", "동대문구", "중랑구", "성북구", "강북구",
                "도봉구", "노원구", "은평구", "서대문구", "마포구", "양천구", "강서구", "구로구", "금천구",
                "영등포구", "동작구", "관악구", "서초구", "강남구", "송파구", "강동구")
SUPPORTED_REGION_LABEL = "서울 25개 자치구"
DEFAULT_GU = "마포구"                 # 화면 첫 선택값
# 사용자 입력 업종 → 서울시 상권분석서비스 업종명
INDUSTRY_LABEL = {   # 서울시 업종명 → 화면 표시명 (화면 표시 순서)
    "커피-음료": "카페", "치킨전문점": "치킨", "편의점": "편의점",
    "한식음식점": "한식", "중식음식점": "중식", "분식전문점": "분식", "호프-간이주점": "호프·주점",
    "제과점": "제과점", "패스트푸드점": "패스트푸드", "미용실": "미용실", "네일숍": "네일숍",
}
INDUSTRY_ALIASES = {
    **{k: k for k in INDUSTRY_LABEL}, **{v: k for k, v in INDUSTRY_LABEL.items()},
    "커피": "커피-음료", "한식당": "한식음식점", "중국집": "중식음식점", "중식당": "중식음식점",
    "호프": "호프-간이주점", "주점": "호프-간이주점", "빵집": "제과점", "베이커리": "제과점",
    "햄버거": "패스트푸드점", "미용": "미용실", "헤어샵": "미용실", "네일": "네일숍", "네일샵": "네일숍",
}

# ── 6개 항목 (가중치 합 100) ──────────────────────────────
# higher_better=False 이면 값이 낮을수록 높은 점수
ITEMS = {
    "demand":      {"label": "수요",   "weight": 20, "higher_better": True},
    "competition": {"label": "경쟁",   "weight": 20, "higher_better": False},
    "sales":       {"label": "매출",   "weight": 20, "higher_better": True},
    "stability":   {"label": "안정성", "weight": 15, "higher_better": False},
    "cost":        {"label": "비용",   "weight": 15, "higher_better": False},
    "growth":      {"label": "성장성", "weight": 10, "higher_better": True},
}
NEUTRAL_SCORE = 50.0

# ── 판정·경고 임계값 ──────────────────────────────────────
VERDICT_RECOMMEND = 60.0      # 이상: 추천
VERDICT_CONDITIONAL = 40.0    # 이상: 조건부, 미만: 비추천
MIN_STORES_FOR_RELIABLE = 3   # 평균 점포 수가 이보다 적으면 "표본 적음"
RISK_LOW_PERCENTILE = 20.0    # 항목 점수가 이 이하이면 위험 메모
SHARE_HIGH_QUANTILE = 0.80    # 주말·야간 매출 비중이 같은 업종 상위 20%이면 메모
GROWTH_DECLINE_WARN = -0.10    # 증감률이 이 이하이면 "주의", 0 미만이면 "확인"
GROWTH_MIN_BASE_QUANTILE = 0.10  # 성장성: 2023년 매출이 같은 업종 하위 10% 미만이면 계산 안 함
GROWTH_EXTREME = 1.0          # |증감률| > 100% 이면 극단값 메모
FRANCHISE_SHARE_HIGH = 0.50   # 프랜차이즈 점포 비중
COMPARE_MIN, COMPARE_MAX = 2, 3
INDUSTRY_COVERAGE_LOW = 0.60  # 서울 배후지 중 매출 데이터가 있는 비율이 이보다 낮은 업종은 비교 결과에 안내

# ── 이름 (화면·문서·MCP 표시용. 패키지·MCP 서버 식별자 sangwon-agent는 그대로) ──
AGENT_NAME = "상권배송"
AGENT_TAGLINE = "후보 상권 비교 에이전트"
TEAM_NAME = "미래물류단"

# ── 참고 지표 (점수 미반영) ─────────────────────────────
# 상권변화지표 등급의 뜻: 서울시 상권분석서비스(상권변화지표-행정동) 데이터셋 설명을 요약
CHANGE_MEANING = {
    "LL": "다이나믹: 영업 기간이 서울 평균보다 짧은 신규·개발 상권. 창업 진출입 시 세심한 주의가 필요",
    "LH": "상권확장: 새로 들어온 업체가 경쟁력을 갖는 상권",
    "HL": "상권축소: 오래된 기존 업체가 경쟁력을 갖는 상권",
    "HH": "정체: 점포가 오래 유지되지만 창업 진출입 시 세심한 주의가 필요",
}

# ── 예산 확인 (가정값: 사용자가 바꿀 수 있음) ─────────────
AREA_M2_MIN, AREA_M2_MAX = 10, 1000   # 입력 가능한 매장 면적(㎡)
# 업종별 가정 면적(㎡): 예산 대비 임대료 계산에만 쓰는 대략적인 소규모 매장 가정값. 점수에는 쓰지 않고, 화면에서 바꿀 수 있다
DEFAULT_AREA_M2 = {"커피-음료": 50.0, "치킨전문점": 40.0, "편의점": 70.0,
                   "한식음식점": 66.0, "중식음식점": 66.0, "분식전문점": 33.0, "호프-간이주점": 66.0,
                   "제과점": 50.0, "패스트푸드점": 50.0, "미용실": 50.0, "네일숍": 26.0}
RENT_MONTHS_FOR_BUDGET = 12          # 예산 대비 비교할 임대료 개월 수
RENT_BUDGET_SHARE_HIGH = 0.30        # 12개월 임대료가 예산의 30% 초과 시 "부담 큼"
BUDGET_MIN_MANWON, BUDGET_MAX_MANWON = 100, 1_000_000

EXPERIENCE_LEVELS = ("없음", "1년 미만", "1~3년", "3년 이상")

DISCLAIMER = ("점수는 성공 확률이 아니라, 서울 전체 같은 업종 상권배후지 안에서의 상대 순위(백분위, 0~100)입니다. "
              "임대료는 한국부동산원 소규모 상가 상권 임대료를 자치구 단위로 평균한 참고값이며 실제 매물 시세와 다를 수 있습니다.")

# 이용 안내(면책). 리포트 끝, 화면 하단, MCP 응답 meta에 함께 표시한다
USAGE_NOTICE = ("이 결과는 공공데이터를 가공한 참고 정보이며, 특정 입지의 매출이나 창업 성공을 보장하지 않습니다. "
                "임대차 계약 등 최종 판단과 그 책임은 이용자에게 있습니다. 실제 매물 조건과 권리관계는 현장 확인과 "
                "공인중개사·법률 전문가 상담으로 확인하세요.")

# ── 실행 설정 (환경변수로 바꿀 수 있음) ─────────────────
LLM_CALLS_PER_HOUR_DEFAULT = 20          # 프로세스 전체 시간당 LLM 호출 수
LLM_CALLS_PER_SESSION_DEFAULT = 5        # 화면 접속자(세션) 1명당 시간당 LLM 호출 수
LLM_CALLS_MAX = 1000                     # 위 두 값에 넣을 수 있는 최댓값
APP_QUEUE_MAX_SIZE = 64                  # 화면 대기열 최대 길이(넘으면 "대기열이 가득 참" 안내)
APP_ANALYZE_CONCURRENCY = 4              # 분석(빠름) 동시 처리 수
APP_LLM_CONCURRENCY = 2                  # AI 해석(느림) 동시 처리 수
MCP_TOKEN_MIN_LENGTH = 32                # 외부 주소로 MCP HTTP를 열 때 토큰 최소 길이


def int_setting(raw: str | None, default: int, lo: int, hi: int) -> int:
    """정수 설정값을 읽는다. 비어 있으면 default. 숫자가 아니거나 lo~hi 밖이면 ValueError."""
    if raw is None or not str(raw).strip():
        return default
    try:
        v = int(str(raw).strip())
    except ValueError:
        raise ValueError(f"정수가 아님: {raw!r}") from None
    if not lo <= v <= hi:
        raise ValueError(f"{lo}~{hi} 범위 밖: {v}")
    return v


def port_setting(name: str, default: int) -> int:
    """포트 환경변수를 읽는다. 잘못된 값이면 엉뚱한 포트로 뜨지 않도록 이유를 밝히고 종료한다."""
    import os

    try:
        return int_setting(os.environ.get(name), default, 1, 65535)
    except ValueError as e:
        raise SystemExit(f"[설정 오류] {name}: {e}") from None


def app_bind(env: dict | None = None) -> tuple[str, int]:
    """Gradio 화면의 주소와 포트.
    - GRADIO_SERVER_NAME / GRADIO_SERVER_PORT가 있으면 그 값을 쓴다(명시 설정 우선)
    - 없고 배포 플랫폼이 PORT를 주면 그 포트로, 외부에서 접속할 수 있게 0.0.0.0에 연다
    - 둘 다 없으면 로컬 전용(127.0.0.1:7860)"""
    import os

    env = os.environ if env is None else env
    platform_port = (env.get("PORT") or "").strip()
    name = env.get("GRADIO_SERVER_NAME") or ("0.0.0.0" if platform_port else "127.0.0.1")
    key = "GRADIO_SERVER_PORT" if (env.get("GRADIO_SERVER_PORT") or "").strip() else "PORT"
    try:
        port = int_setting(env.get(key), 7860, 1, 65535)
    except ValueError as e:
        raise SystemExit(f"[설정 오류] {key}: {e}") from None
    return name, port
