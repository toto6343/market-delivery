"""가공 데이터(data/build) 읽기 전용 로더. 네트워크 호출 없음."""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from .config import DATA_DIR


@lru_cache(maxsize=None)
def _parquet(name: str) -> pd.DataFrame:
    path = DATA_DIR / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"가공 데이터가 없습니다: {path} (scripts/build_data.py를 먼저 실행하세요)")
    return pd.read_parquet(path)


def areas() -> pd.DataFrame:
    return _parquet("areas")


def metrics() -> pd.DataFrame:
    return _parquet("metrics")


def sales_yearly() -> pd.DataFrame:
    return _parquet("sales_yearly")


def rent_gu() -> pd.DataFrame:
    return _parquet("rent_gu")


def rent_areas() -> pd.DataFrame:
    return _parquet("rent_areas")


def context() -> pd.DataFrame:
    """참고 지표(점수 미반영): 상권변화지표(행정동)·집객시설·아파트. 배후지 1행."""
    return _parquet("context")


@lru_cache(maxsize=None)
def meta() -> dict:
    return json.loads((DATA_DIR / "meta.json").read_text(encoding="utf-8"))


REQUIRED = {
    "areas": {"area_code", "area_name", "gu_name", "dong_name"},
    "metrics": {"area_code", "industry", "resident_pop", "worker_pop", "similar_avg", "sales_amt_year",
                "sales_amt_from", "close_2y", "similar_avg_2y", "store_q_count_2y", "floating_pop"},
    "sales_yearly": {"area_code", "industry", "year", "sales_amt"},
    "rent_gu": {"gu_name", "rent_2025_avg"},
    "rent_areas": {"rent_area", "gu_name"},
    "context": {"area_code", "change_code", "change_name", "op_months", "close_months", "seoul_op_months",
                "seoul_close_months", "facility_total", "subway", "bus_stop", "apt_households", "apt_avg_price_won", "vacancy_gu_2025",
                "vacancy_gu_areas", "vacancy_seoul_2025"},
}


class DataError(RuntimeError):
    pass


def validate() -> dict:
    """가공 데이터가 core가 기대하는 형태인지 검사한다. 앱·MCP 서버 시작 시 호출."""
    from .config import INDUSTRY_LABEL, SUPPORTED_GU

    if not (DATA_DIR / "meta.json").exists():
        raise DataError(f"meta.json이 없습니다: {DATA_DIR}")
    m = meta()
    for name, cols in REQUIRED.items():
        try:
            df = _parquet(name)
        except FileNotFoundError as e:
            raise DataError(str(e)) from None
        missing = cols - set(df.columns)
        if missing:
            raise DataError(f"{name}.parquet에 컬럼이 없습니다: {sorted(missing)} (scripts/build_data.py 재실행 필요)")
    a = areas()
    for gu in SUPPORTED_GU:
        if not (a["gu_name"] == gu).any():
            raise DataError(f"지원 지역 {gu}의 배후지가 데이터에 없습니다")
    inds = set(metrics()["industry"].unique())
    if not set(INDUSTRY_LABEL) <= inds:
        raise DataError(f"지원 업종 데이터가 없습니다: {sorted(set(INDUSTRY_LABEL) - inds)}")
    return {"build_version": m["build_version"], "base_year": m["base_year"], "area_count": int(len(a))}
