"""가중치 민감도와 판정 기준(60/40)의 근거를 계산해 docs/weights_analysis.md로 쓴다.

    uv run python scripts/analyze_weights.py

- 민감도: 6개 항목 가중치를 하나씩 ±5 바꾸고(나머지는 비율대로 줄이거나 늘려 합계 100 유지),
  지원 지역(서울 25개 구) × 지원 업종 전체의 자동 후보 선정 결과(1위, 상위 3곳)가 얼마나 유지되는지 센다.
- 판정 기준: 서울 전체 배후지의 총점 분포에서 60점·40점이 어느 위치인지 계산한다.
결정적 계산(난수 없음). 점수 로직은 core를 그대로 쓴다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import config as C  # noqa: E402
from core.scoring import STATUS_MISSING, score_table  # noqa: E402

OUT = ROOT / "docs" / "weights_analysis.md"
DELTA = 5
KEYS = list(C.ITEMS)
BASE = {k: C.ITEMS[k]["weight"] for k in KEYS}


def perturbed(key: str, delta: int) -> dict[str, float]:
    w = dict(BASE)
    w[key] = BASE[key] + delta
    scale = (100 - w[key]) / (100 - BASE[key])
    for k in KEYS:
        if k != key:
            w[k] = BASE[k] * scale
    return w


def top_candidates(t: pd.DataFrame, gu: str, w: dict[str, float], n: int = 3) -> list[int]:
    g = t[(t["gu_name"] == gu) & (t["status_sales"] != STATUS_MISSING) & (t["missing_count"] <= 1)].copy()
    g["tot"] = sum(g[f"score_{k}"] * w[k] for k in KEYS) / 100.0
    g["tot"] = g["tot"].round(1)
    g = g.sort_values(["tot", "area_code"], ascending=[False, True])
    picked, groups = [], set()
    for r in g.itertuples():
        grp = r.sales_group
        if not pd.isna(grp):
            if int(grp) in groups:
                continue
            groups.add(int(grp))
        picked.append(int(r.area_code))
        if len(picked) == n:
            break
    return picked


def main() -> None:
    rows = []
    variants = [(k, d) for k in KEYS for d in (-DELTA, DELTA)]
    for ind, label in C.INDUSTRY_LABEL.items():
        t = score_table(ind)
        for gu in C.SUPPORTED_GU:
            base = top_candidates(t, gu, BASE)
            same1 = same3 = 0
            overlap = 0.0
            changed = []
            for k, d in variants:
                p = top_candidates(t, gu, perturbed(k, d))
                same1 += p[0] == base[0]
                same3 += set(p) == set(base)
                overlap += len(set(p) & set(base)) / 3
                if p[0] != base[0]:
                    changed.append(f"{C.ITEMS[k]['label']}{d:+d}")
            rows.append({"gu": gu, "industry": label, "n": len(variants), "same_top1": same1,
                         "same_top3_set": same3, "top3_overlap": round(overlap / len(variants) * 100, 1),
                         "top1_changed_by": ", ".join(changed) or "-"})
    sens = pd.DataFrame(rows)

    dist = []
    for ind, label in C.INDUSTRY_LABEL.items():
        t = score_table(ind)
        e = t[(t["status_sales"] != STATUS_MISSING) & (t["missing_count"] <= 1)]["total"]
        dist.append({"industry": label, "n": len(e),
                     "rec": round((e >= C.VERDICT_RECOMMEND).mean() * 100, 1),
                     "cond": round(((e >= C.VERDICT_CONDITIONAL) & (e < C.VERDICT_RECOMMEND)).mean() * 100, 1),
                     "no": round((e < C.VERDICT_CONDITIONAL).mean() * 100, 1),
                     "p10": round(e.quantile(0.10), 1), "p50": round(e.quantile(0.50), 1),
                     "p90": round(e.quantile(0.90), 1)})
    dist = pd.DataFrame(dist)

    L = ["# 가중치 민감도와 판정 기준 분석", "",
         "`scripts/analyze_weights.py`가 생성한 파일입니다. 데이터나 가중치를 바꾸면 다시 실행하세요.", "",
         f"기준 가중치: " + ", ".join(f"{C.ITEMS[k]['label']} {BASE[k]}" for k in KEYS), "",
         "## 1. 가중치 민감도", "",
         f"항목 하나의 가중치를 ±{DELTA} 바꾸고 나머지를 비율대로 조정해 합계 100을 유지한 {len(variants)}가지 경우에서,"
         " 자동 후보 선정(구 안 총점 상위 3곳, 추정매출 공유 그룹은 한 곳만)의 결과를 기준 가중치와 비교했습니다.", "",
         "| 지역 | 업종 | 1위 유지 | 상위 3곳 구성 유지 | 상위 3곳 평균 겹침 | 1위가 바뀐 경우 |",
         "|---|---|---|---|---|---|"]
    for r in sens.itertuples():
        L.append(f"| {r.gu} | {r.industry} | {r.same_top1}/{r.n} | {r.same_top3_set}/{r.n} | {r.top3_overlap}% | {r.top1_changed_by} |")
    tot1, tot3, totn = int(sens.same_top1.sum()), int(sens.same_top3_set.sum()), int(sens.n.sum())
    L += ["", f"전체: 1위 유지 {tot1}/{totn} ({tot1 / totn * 100:.1f}%), 상위 3곳 구성 유지 {tot3}/{totn} "
              f"({tot3 / totn * 100:.1f}%), 상위 3곳 평균 겹침 {sens.top3_overlap.mean():.1f}%", "",
          "## 2. 판정 기준(60/40)의 위치", "",
          "서울 전체 상권배후지 중 판정 대상(매출 데이터 있음, 결측 항목 1개 이하)의 총점 분포입니다.", "",
          "| 업종 | 대상 | 추천(60 이상) | 조건부(40~60) | 비추천(40 미만) | 하위 10% | 중앙값 | 상위 10% |",
          "|---|---|---|---|---|---|---|---|"]
    for r in dist.itertuples():
        L.append(f"| {r.industry} | {r.n} | {r.rec}% | {r.cond}% | {r.no}% | {r.p10} | {r.p50} | {r.p90} |")
    rec = f"{dist.rec.min():g}~{dist.rec.max():g}%"
    no = f"{dist['no'].min():g}~{dist['no'].max():g}%"
    L += ["", f"총점은 백분위 점수의 가중 평균이라 중앙값이 50점 근처에 모입니다. 60점 이상(추천)은 업종별로 상위 {rec}, "
              f"40점 미만(비추천)은 하위 {no}에 해당합니다. 즉 판정은 성공 확률이 아니라 "
              "서울 같은 업종 안의 상대 위치를 대략 상위 20% / 중간 60% / 하위 20%로 나눈 것입니다.", ""]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
