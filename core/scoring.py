"""6개 항목 원지표 계산 → 같은 업종 내 백분위 점수 → 가중 총점.

결정적(deterministic) 계산: 난수 없음, 정렬 기준 고정, 결과는 소수점 고정 반올림.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from . import data
from .config import GROWTH_MIN_BASE_QUANTILE, ITEMS, MIN_STORES_FOR_RELIABLE, NEUTRAL_SCORE

STATUS_OK = "정상"
STATUS_SMALL = "표본 적음"
STATUS_MISSING = "데이터 없음"

# 항목별 원지표 설명(단위 포함). 보고서·도구 응답에 그대로 사용.
RAW_DESC = {
    "demand": ("상주인구+직장인구 (2025년 분기 평균)", "명"),
    "competition": ("수요 1,000명당 유사업종 점포 수", "개"),
    "sales": ("점포당 분기 평균 추정매출", "원"),
    "stability": ("연평균 폐업 비율 (2024~2025년 폐업 점포 ÷ 2 ÷ 평균 유사업종 점포)", "비율"),
    "cost": ("소규모 상가 월 임대료 (자치구 평균, 2025년)", "천원/㎡"),
    "growth": ("2023년 대비 2025년 추정매출 증감률", "비율"),
}
SMALL_SAMPLE_ITEMS = ("competition", "sales", "stability")


def _raw_values(m: pd.DataFrame, rent: pd.Series) -> pd.DataFrame:
    out = pd.DataFrame(index=m.index)
    demand = m["resident_pop"] + m["worker_pop"]
    out["demand"] = demand
    sim = m["similar_avg"].where(m["similar_avg"] > 0)
    out["competition"] = sim / (demand.where(demand > 0) / 1000.0)
    q_avg_sales = m["sales_amt_year"] / m["sales_q_count"]
    out["sales"] = q_avg_sales / sim
    # 서울시 폐업률과 같은 분모(유사업종 점포 수). 2년치를 합쳐 0곳 몰림을 줄이고, 8개 분기가 모두 있을 때만 계산
    sim2 = m["similar_avg_2y"].where((m["similar_avg_2y"] > 0) & (m["store_q_count_2y"] == 8))
    out["stability"] = m["close_2y"] / 2.0 / sim2
    out["cost"] = m["gu_name"].map(rent)
    # 기준연도 매출이 같은 업종 하위 10% 미만이면 증감률이 불안정하므로 계산하지 않는다(→ 데이터 없음, 50점)
    base_floor = m["sales_amt_from"].quantile(GROWTH_MIN_BASE_QUANTILE)
    full = (m["sales_q_count"] == 4) & (m["sales_q_count_from"] == 4) & (m["sales_amt_from"] >= base_floor)
    out["growth"] = (m["sales_amt_year"] / m["sales_amt_from"] - 1.0).where(full)
    rounding = {"demand": 1, "competition": 3, "sales": 0, "stability": 4, "cost": 2, "growth": 4}
    for k, d in rounding.items():
        out[k] = out[k].astype(float).round(d)
    return out


def _percentile(s: pd.Series, higher_better: bool) -> pd.Series:
    valid = s.dropna()
    pct = valid.rank(method="average", ascending=higher_better, pct=True) * 100.0
    return pct.round(1).reindex(s.index)


@lru_cache(maxsize=None)
def score_table(industry: str) -> pd.DataFrame:
    """서울 전체 배후지 × 해당 업종의 점수표 (area_code 오름차순)."""
    m = data.metrics()
    m = m[m["industry"] == industry].merge(data.areas(), on="area_code", how="inner")
    m = m.sort_values("area_code").reset_index(drop=True)
    rent = data.rent_gu().set_index("gu_name")["rent_2025_avg"]
    raw = _raw_values(m, rent)
    small = m["similar_avg"].fillna(0) < MIN_STORES_FOR_RELIABLE

    t = m[["area_code", "area_name", "gu_name", "dong_name", "industry"]].copy()
    total = pd.Series(0.0, index=m.index)
    # 수요 = (상주+직장 백분위, 유동인구 백분위)의 평균을 다시 백분위로. 둘 중 하나만 있으면 그 값만 사용
    fl = m["floating_pop"].where(m["floating_pop"] > 0)
    demand_mix = pd.concat([_percentile(raw["demand"], True), _percentile(fl, True)], axis=1).mean(axis=1, skipna=True)
    t["raw_floating"] = fl.round(1)
    for key, cfg in ITEMS.items():
        src = demand_mix.where(raw["demand"].notna() | fl.notna()) if key == "demand" else raw[key]
        pct = _percentile(src, cfg["higher_better"])
        status = np.where(pct.isna(), STATUS_MISSING,
                          np.where(small & (key in SMALL_SAMPLE_ITEMS), STATUS_SMALL, STATUS_OK))
        score = pct.fillna(NEUTRAL_SCORE)
        t[f"raw_{key}"] = raw[key]
        t[f"score_{key}"] = score
        t[f"status_{key}"] = status
        t[f"n_{key}"] = int(raw[key].notna().sum())
        total += score * cfg["weight"]
    t["total"] = (total / 100.0).round(1)
    t["missing_count"] = sum((t[f"status_{k}"] == STATUS_MISSING).astype(int) for k in ITEMS)
    # 서울 전체 순위 (총점 내림차순, 동점은 코드 오름차순)
    order = t.sort_values(["total", "area_code"], ascending=[False, True]).index
    t.loc[order, "seoul_rank"] = np.arange(1, len(t) + 1)
    t["seoul_rank"] = t["seoul_rank"].astype(int)
    # 서울시 추정매출은 이웃 배후지에 같은 값을 배정한 경우가 있다(2025년 매출액·건수가 완전히 같음).
    # 이런 곳들을 "매출 공유 그룹"으로 묶는다. 그룹 대표 = 가장 작은 코드.
    has = m["sales_amt_year"].notna()
    key = m["sales_amt_year"].astype("Int64").astype(str) + "|" + m["sales_cnt_year"].astype("Int64").astype(str)
    grp = m.loc[has].groupby(key[has])["area_code"].transform("min")
    size = m.loc[has].groupby(key[has])["area_code"].transform("size")
    t["sales_group"] = grp.where(size > 1).reindex(t.index).astype("Int64")
    return t.join(m[["stores_avg", "similar_avg", "franchise_avg", "open_year", "close_year",
                     "weekend_share", "night_share", "sales_q_count", "shops_202609",
                     "close_2y", "similar_avg_2y"]])
