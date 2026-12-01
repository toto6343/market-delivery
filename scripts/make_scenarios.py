"""scenarios.json의 기대 결과(expected)를 현재 core로 다시 계산해 기록한다.

데이터·가중치를 의도적으로 바꿨을 때만 실행한다. 평소에는 tests/가 이 파일과 비교만 한다.
    uv run python scripts/make_scenarios.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.scenario import run_scenario  # noqa: E402

PATH = ROOT / "scenarios.json"

SCENARIOS = [
    {"id": "S1", "title": "마포구 카페, 예산 3,000만원, 경험 1년 미만 (예산 부담 메모 확인)",
     "input": {"gu": "마포구", "industry": "카페", "budget_manwon": 3000, "experience": "1년 미만"}},
    {"id": "S2", "title": "강남구 편의점, 예산 8,000만원, 경험 1~3년",
     "input": {"gu": "강남구", "industry": "편의점", "budget_manwon": 8000, "experience": "1~3년"}},
    {"id": "S3", "title": "성동구 치킨, 예산 4,000만원, 경험 없음 (소규모 상가 임대료: 뚝섬·왕십리 평균)",
     "input": {"gu": "성동구", "industry": "치킨", "budget_manwon": 4000, "experience": "없음"}},
    {"id": "S4", "title": "강남구 카페, 사용자가 지정한 3곳 비교(상·중·하위), 예산 6,000만원",
     "input": {"gu": "강남구", "industry": "카페", "budget_manwon": 6000, "area_codes": [3110991, 3110950, 3110962]}},
    {"id": "S6", "title": "성동구 카페, 예산 5,000만원 (추정매출을 공유하는 마장역 2번·3번 중 한 곳만 후보)",
     "input": {"gu": "성동구", "industry": "카페", "budget_manwon": 5000}},
    {"id": "S7", "title": "도봉구 카페, 예산 5,000만원 (임대료 데이터 없는 구: 비용 중립 50점 + 판정 범위 안내)",
     "input": {"gu": "도봉구", "industry": "카페", "budget_manwon": 5000}},
    {"id": "S8", "title": "송파구 치킨, 예산 4,000만원 (서울 25개 구 확대 후 지원)",
     "input": {"gu": "송파구", "industry": "치킨", "budget_manwon": 4000}},
    {"id": "S9", "title": "마포구 한식, 예산 6,000만원, 경험 없음 (업종 확대 후 지원, 가정 면적 66㎡)",
     "input": {"gu": "마포구", "industry": "한식", "budget_manwon": 6000, "experience": "없음"}},
    {"id": "S5", "title": "지원하지 않는 지역(부산 해운대구) → 명확한 거절",
     "input": {"gu": "부산 해운대구", "industry": "카페", "budget_manwon": 5000}},
]


def main() -> None:
    out = []
    for s in SCENARIOS:
        out.append({**s, "expected": run_scenario(s["input"])})
    PATH.write_text(json.dumps({"version": 1, "scenarios": out}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for s in out:
        e = s["expected"]
        if e["ok"]:
            print(s["id"], [(c["code"], c["total"], c["verdict"]) for c in e["candidates"]])
        else:
            print(s["id"], e["error_code"])


if __name__ == "__main__":
    main()
