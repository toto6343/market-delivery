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


@lru_cache(maxsize=None)
def meta() -> dict:
    return json.loads((DATA_DIR / "meta.json").read_text(encoding="utf-8"))
