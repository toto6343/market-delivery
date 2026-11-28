"""모든 가중치·임계값·지원 범위를 모아 둔 단일 설정 파일."""
from __future__ import annotations

import os
from pathlib import Path

CORE_VERSION = "0.1.0"

DATA_DIR = Path(os.environ.get("SANGWON_DATA_DIR", Path(__file__).resolve().parents[1] / "data" / "build"))

# ── 지원 범위 ─────────────────────────────────────────────
SUPPORTED_GU = ("성동구", "마포구", "강남구")
# 사용자 입력 업종 → 서울시 상권분석서비스 업종명
INDUSTRY_ALIASES = {
    "카페": "커피-음료", "커피": "커피-음료", "커피-음료": "커피-음료",
    "치킨": "치킨전문점", "치킨전문점": "치킨전문점",
    "편의점": "편의점",
}
INDUSTRY_LABEL = {"커피-음료": "카페", "치킨전문점": "치킨", "편의점": "편의점"}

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

# ── 예산 확인 (가정값: 사용자가 바꿀 수 있음) ─────────────
DEFAULT_AREA_M2 = {"커피-음료": 50.0, "치킨전문점": 40.0, "편의점": 70.0}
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
