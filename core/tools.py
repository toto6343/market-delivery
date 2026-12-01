"""MCP 도구가 될 5개 함수. UI·네트워크에 의존하지 않는다.

모든 함수는 JSON 직렬화 가능한 dict를 돌려준다.
    성공: {"ok": True, ...}
    실패: {"ok": False, "error": {"code": ..., "message": ...}}
"""
from __future__ import annotations

import functools
import logging
import math
import re
import time

import pandas as pd

from . import config as C
from . import data
from .scoring import RAW_DESC, STATUS_MISSING, STATUS_OK, STATUS_SMALL, score_table

ITEM_SOURCES = {
    "demand": "서울시 상권분석서비스 상주인구·직장인구·길단위인구(상권배후지)",
    "competition": "서울시 상권분석서비스 점포(상권배후지) + 상주·직장인구",
    "sales": "서울시 상권분석서비스 추정매출(상권배후지) + 점포",
    "stability": "서울시 상권분석서비스 점포(상권배후지)",
    "cost": "한국부동산원 상업용부동산 임대동향조사 지역별 임대료(소규모 상가)",
    "growth": "서울시 상권분석서비스 추정매출(상권배후지)",
}


class CoreInputError(Exception):
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def _err(e: CoreInputError) -> dict:
    return {"ok": False, "error": {"code": e.code, "message": e.message, **e.extra}}


_log = logging.getLogger("sangwon.core")


def _budget_bucket(v) -> str:
    """로그용 예산 구간. 정확한 금액은 남기지 않는다."""
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return "-"
    for hi, label in ((3000, "<3천"), (5000, "3천~5천"), (10000, "5천~1억"), (30000, "1억~3억")):
        if v < hi:
            return label
    return "3억+"


def _log_fields(fn_name: str, args: tuple, kwargs: dict) -> str:
    """호출 로그에 남길 값만 고른다: 지역·업종·예산 구간·지정 후보 수 (개인정보·자유 입력 없음)."""
    import inspect

    try:
        bound = inspect.signature(_PUBLIC[fn_name]).bind_partial(*args, **kwargs).arguments
    except (KeyError, TypeError):
        return ""
    parts = []
    for k in ("gu", "industry"):
        v = bound.get(k)
        if isinstance(v, str) and len(v) <= 20:
            parts.append(f"{k}={v}")
    if "area_code" in bound:
        parts.append(f"area={str(bound['area_code'])[:10]}")
    if "budget_manwon" in bound:
        parts.append(f"budget={_budget_bucket(bound['budget_manwon'])}")
    codes = bound.get("area_codes")
    if isinstance(codes, (list, tuple)):
        parts.append(f"area_codes={len(codes)}")
    return " ".join(parts)


_PUBLIC: dict = {}


def _safe(fn):
    """예상하지 못한 예외도 JSON 오류로 돌려준다. 내부 경로·스택은 사용자에게 보이지 않고 로그(stderr)에만 남는다.
    호출마다 한 줄 로그(함수·지역·업종·예산 구간·결과 코드·걸린 시간)를 남긴다."""
    _PUBLIC[fn.__name__] = fn

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        try:
            result = fn(*args, **kwargs)
        except CoreInputError as e:
            result = _err(e)
        except Exception:
            _log.exception("core.%s 실패", fn.__name__)
            result = {"ok": False, "error": {"code": "INTERNAL_ERROR",
                                             "message": "내부 오류로 분석하지 못했습니다. 잠시 후 다시 시도하거나 관리자에게 알려 주세요."}}
        code = "OK" if result.get("ok") else result.get("error", {}).get("code", "ERROR")
        _log.info("call=%s %s result=%s ms=%d", fn.__name__, _log_fields(fn.__name__, args, kwargs), code,
                  (time.perf_counter() - t0) * 1000)
        return result
    return wrapper


def _py(v):
    """numpy/pandas 값을 JSON 직렬화 가능한 파이썬 값으로."""
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if hasattr(v, "item"):
        v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    return v


def _meta() -> dict:
    m = data.meta()
    return {
        "core_version": C.CORE_VERSION,
        "base_year": m["base_year"],
        "growth_from_year": m["growth_from_year"],
        "score_population": "서울 전체 같은 업종 상권배후지",
        "disclaimer": C.DISCLAIMER,
        "usage_notice": C.USAGE_NOTICE,
    }


# ── 입력 검증 ─────────────────────────────────────────────
ECHO_MAX = 30   # 오류 메시지에 되돌려 주는 입력값의 최대 글자 수


def _echo(value: str) -> str:
    """오류 메시지에 넣을 입력값. 길면 잘라서 응답·로그가 입력 크기만큼 커지지 않게 한다."""
    v = re.sub(r"\s+", " ", str(value)).strip()
    return v if len(v) <= ECHO_MAX else v[:ECHO_MAX] + "…"


def _norm_gu(gu) -> str:
    if not isinstance(gu, str) or not gu.strip():
        raise CoreInputError("INVALID_INPUT", "지역(구)을 문자열로 입력하세요. 예: '마포구'")
    g = re.sub(r"\s+", " ", gu.strip())
    g = re.sub(r"^(서울특별시|서울시|서울)\s*", "", g).strip()
    if g and not g.endswith("구"):
        g += "구"
    if g not in C.SUPPORTED_GU:
        raise CoreInputError("UNSUPPORTED_REGION",
                             f"'{_echo(gu)}'은(는) 지원하지 않는 지역입니다. 지원 지역: {C.SUPPORTED_REGION_LABEL} (예: 마포구, 강남구)",
                             supported=list(C.SUPPORTED_GU))
    return g


def _norm_industry(industry) -> str:
    if not isinstance(industry, str) or not industry.strip():
        raise CoreInputError("INVALID_INPUT", "업종을 문자열로 입력하세요. 예: '카페'")
    key = industry.strip()
    if key not in C.INDUSTRY_ALIASES:
        labels = list(C.INDUSTRY_LABEL.values())   # 화면과 같은 순서
        raise CoreInputError("UNSUPPORTED_INDUSTRY",
                             f"'{_echo(industry)}'은(는) 지원하지 않는 업종입니다. 지원 업종: {', '.join(labels)}",
                             supported=labels)
    return C.INDUSTRY_ALIASES[key]


def _norm_budget(budget, required: bool = False):
    if budget is None:
        if required:
            raise CoreInputError("INVALID_INPUT", "예산(만원)을 입력하세요.")
        return None
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or math.isnan(float(budget)):
        raise CoreInputError("INVALID_INPUT", "예산은 숫자(만원)로 입력하세요.")
    if not (C.BUDGET_MIN_MANWON <= budget <= C.BUDGET_MAX_MANWON):
        raise CoreInputError("INVALID_INPUT",
                             f"예산은 {C.BUDGET_MIN_MANWON:,}~{C.BUDGET_MAX_MANWON:,}만원 범위로 입력하세요.")
    return int(budget) if float(budget).is_integer() else float(budget)


def _norm_experience(exp):
    if exp is None or exp == "":
        return None
    if exp not in C.EXPERIENCE_LEVELS:
        raise CoreInputError("INVALID_INPUT", f"경험은 {', '.join(C.EXPERIENCE_LEVELS)} 중 하나로 입력하세요.")
    return exp


def _norm_area_m2(area_m2, industry: str):
    if area_m2 is None:
        return C.DEFAULT_AREA_M2[industry], True
    if isinstance(area_m2, bool) or not isinstance(area_m2, (int, float)) or not (C.AREA_M2_MIN <= area_m2 <= C.AREA_M2_MAX):
        raise CoreInputError("INVALID_INPUT", f"면적(㎡)은 {C.AREA_M2_MIN}~{C.AREA_M2_MAX} 사이 숫자로 입력하세요.")
    return float(area_m2), False


def _row(area_code, industry: str) -> pd.Series:
    try:
        code = int(str(area_code).strip())
    except (TypeError, ValueError):
        raise CoreInputError("INVALID_INPUT", "상권배후지 코드는 숫자로 입력하세요. 예: 3110587")
    t = score_table(industry)
    hit = t[t["area_code"] == code]
    if hit.empty:
        raise CoreInputError("UNKNOWN_AREA", f"상권배후지 코드 {code}를 찾을 수 없습니다.")
    r = hit.iloc[0]
    if r["gu_name"] not in C.SUPPORTED_GU:
        raise CoreInputError("UNSUPPORTED_REGION",
                             f"{code}({r['gu_name']})는 지원 지역이 아닙니다. 지원 지역: {C.SUPPORTED_REGION_LABEL}",
                             supported=list(C.SUPPORTED_GU))
    return r


# ── 결과 조립 ─────────────────────────────────────────────
def _verdict(r: pd.Series) -> dict:
    if r["status_sales"] == STATUS_MISSING:
        return {"label": "판단 보류", "reason": "이 업종의 추정매출 데이터가 없어 판단하지 않습니다."}
    if r["missing_count"] >= 2:
        return {"label": "판단 보류", "reason": f"{int(r['missing_count'])}개 항목의 데이터가 없습니다."}
    total = float(r["total"])
    if total >= C.VERDICT_RECOMMEND:
        v = {"label": "추천", "reason": f"총점 {total}점 (기준 {C.VERDICT_RECOMMEND:g}점 이상)"}
    elif total >= C.VERDICT_CONDITIONAL:
        v = {"label": "조건부", "reason": f"총점 {total}점 ({C.VERDICT_CONDITIONAL:g}~{C.VERDICT_RECOMMEND:g}점)"}
    else:
        v = {"label": "비추천", "reason": f"총점 {total}점 (기준 {C.VERDICT_CONDITIONAL:g}점 미만)"}
    # 데이터 없는 항목(중립 50점)이 실제로 0~100 중 어떤 값이었어도 판정이 같은지 확인한다
    missing = [k for k in C.ITEMS if r[f"status_{k}"] == STATUS_MISSING]
    if missing:
        half = sum(C.ITEMS[k]["weight"] for k in missing) * 50 / 100.0
        lo, hi = round(total - half, 1), round(total + half, 1)
        if _verdict_label(lo) != _verdict_label(hi):
            names = ", ".join(C.ITEMS[k]["label"] for k in missing)
            v["sensitive_to_missing"] = {"items": [C.ITEMS[k]["label"] for k in missing], "total_min": lo, "total_max": hi,
                                         "labels": [_verdict_label(lo), _verdict_label(hi)]}
            v["reason"] += (f". 단, {names} 데이터가 없어 중립 50점으로 계산했습니다. 실제 값에 따라 총점이 "
                            f"{lo}~{hi}점, 판정이 '{_verdict_label(lo)}'부터 '{_verdict_label(hi)}'까지 달라질 수 있으니 "
                            f"{names} 항목은 현장에서 꼭 확인하세요")
    return v


def _verdict_label(total: float) -> str:
    if total >= C.VERDICT_RECOMMEND:
        return "추천"
    return "조건부" if total >= C.VERDICT_CONDITIONAL else "비추천"


def _items(r: pd.Series) -> list[dict]:
    out = []
    for key, cfg in C.ITEMS.items():
        desc, unit = RAW_DESC[key]
        out.append({
            "key": key, "label": cfg["label"], "weight": cfg["weight"],
            "score": _py(r[f"score_{key}"]), "status": r[f"status_{key}"],
            "raw_value": _py(r[f"raw_{key}"]), "raw_desc": desc, "unit": unit,
            "direction": "높을수록 좋음" if cfg["higher_better"] else "낮을수록 좋음",
            "population_n": _py(r[f"n_{key}"]),
            "is_sample": False,
            "source": ITEM_SOURCES[key],
            **({"detail": {"resident_worker_pop": _py(r["raw_demand"]), "floating_pop": _py(r["raw_floating"])}}
               if key == "demand" else {}),
        })
    return out


def _budget_check(r: pd.Series, industry: str, budget, area_m2, area_assumed: bool) -> dict | None:
    if budget is None:
        return None
    rent = r["raw_cost"]
    base = {
        "budget_manwon": budget, "area_m2": area_m2, "area_is_assumed": area_assumed,
        "included_in_score": False,
        "excludes": ["보증금", "권리금", "관리비", "인테리어·설비비"],
    }
    if rent is None or (isinstance(rent, float) and math.isnan(rent)):
        return {**base, "status": "확인 불가", "message": f"{r['gu_name']}의 임대료 데이터가 없어 예산 대비 임대료를 계산하지 않았습니다."}
    monthly = round(float(rent) * area_m2 / 10.0, 1)          # 천원/㎡ × ㎡ → 천원 → 만원
    yearly = round(monthly * C.RENT_MONTHS_FOR_BUDGET, 1)
    share = round(yearly / budget, 4)
    status = "부담 큼" if share > C.RENT_BUDGET_SHARE_HIGH else "범위 내"
    return {**base, "rent_per_m2_thousand_won": _py(rent), "monthly_rent_manwon": monthly,
            "rent_months": C.RENT_MONTHS_FOR_BUDGET, "rent_total_manwon": yearly,
            "rent_share_of_budget": share, "threshold": C.RENT_BUDGET_SHARE_HIGH, "status": status,
            "message": (f"{area_m2:g}㎡{'(가정)' if area_assumed else ''} 기준 월 임대료 약 {monthly:,}만원, "
                        f"{C.RENT_MONTHS_FOR_BUDGET}개월 {yearly:,}만원으로 예산의 {share*100:.1f}%입니다.")}


def _indicators(r: pd.Series) -> dict:
    sim = _py(r["similar_avg"])
    fr = _py(r["franchise_avg"])
    yearly = data.sales_yearly()
    ys = yearly[(yearly["area_code"] == r["area_code"]) & (yearly["industry"] == r["industry"])]
    return {
        "floating_pop": _py(r["raw_floating"]),
        "similar_stores_avg": sim,
        "franchise_stores_avg": fr,
        "franchise_share": round(fr / sim, 4) if sim and fr is not None else None,
        "open_stores_year": _py(r["open_year"]),
        "close_stores_year": _py(r["close_year"]),
        "close_stores_2y": _py(r["close_2y"]),
        "weekend_sales_share": _py(r["weekend_share"]),
        "night_sales_share": _py(r["night_share"]),
        "shops_202609": _py(r["shops_202609"]),
        "shops_202609_note": "소상공인시장진흥공단 상가정보(2026.09) 동일 소분류 점포 수. 점수에는 쓰지 않음",
        "sales_by_year": [
            {"year": int(y.year), "quarters": int(y.q_count), "sales_amt": int(y.sales_amt)}
            for y in ys.sort_values("year").itertuples()
        ],
    }


def _rank_in_gu(r: pd.Series) -> tuple[int, int]:
    t = score_table(r["industry"])
    g = t[t["gu_name"] == r["gu_name"]].sort_values(["total", "area_code"], ascending=[False, True])
    return int(list(g["area_code"]).index(r["area_code"]) + 1), int(len(g))


def _sales_twins(r: pd.Series) -> list[dict]:
    """같은 추정매출 값을 공유하는 다른 배후지 목록 (코드 오름차순)."""
    g = r["sales_group"]
    if g is None or pd.isna(g):
        return []
    t = score_table(r["industry"])
    tw = t[(t["sales_group"] == g) & (t["area_code"] != r["area_code"])].sort_values("area_code")
    return [{"code": int(x.area_code), "name": x.area_name, "gu": x.gu_name} for x in tw.itertuples()]


@functools.lru_cache(maxsize=1)
def _context_table() -> pd.DataFrame:
    """참고 지표에 서울 전체 배후지 기준 백분위(0~100, 높을수록 많음)를 붙인 표."""
    c = data.context().set_index("area_code").copy()
    for col in ("facility_total", "apt_households", "apt_avg_price_won"):
        c[f"{col}_pct"] = (c[col].rank(pct=True, method="average") * 100).round(1)
    return c


def _context(r: pd.Series) -> dict:
    """참고 지표(점수 미반영). 상권변화지표는 행정동 단위라 같은 동의 배후지는 같은 값이다."""
    t = _context_table()
    code = int(r["area_code"])
    if code not in t.index:
        return {"used_in_score": False, "available": False}
    x = t.loc[code]
    q = int(x["context_quarter"])
    change = None
    if isinstance(x["change_code"], str) and x["change_code"]:
        change = {"unit": "행정동", "dong": r["dong_name"], "code": x["change_code"], "name": x["change_name"],
                  "meaning": C.CHANGE_MEANING.get(x["change_code"], ""),
                  "op_months": int(x["op_months"]), "close_months": int(x["close_months"]),
                  "seoul_op_months": int(x["seoul_op_months"]), "seoul_close_months": int(x["seoul_close_months"])}
    apt = None
    if not pd.isna(x["apt_households"]):
        apt = {"households": int(x["apt_households"]), "households_pct": _py(x["apt_households_pct"]),
               "avg_price_won": int(x["apt_avg_price_won"]), "avg_price_pct": _py(x["apt_avg_price_won_pct"]),
               "avg_area_m2": _py(x["apt_avg_area_m2"])}
    return {
        "used_in_score": False, "available": True,
        "basis": f"{q // 10}년 {q % 10}분기 기준",
        "change": change,
        "facilities": {"total": int(x["facility_total"]), "total_pct": _py(x["facility_total_pct"]),
                       "subway": int(x["subway"]), "bus_stop": int(x["bus_stop"]),
                       "schools": int(x["elementary"] + x["middle"] + x["high"]), "university": int(x["university"]),
                       "gov": int(x["gov"]), "bank": int(x["bank"]),
                       "hospital": int(x["hospital_general"] + x["hospital"]), "pharmacy": int(x["pharmacy"])},
        "apartment": apt,
        # 공실률: 한국부동산원 소규모 상가 조사 상권을 자치구로 묶은 2025년 4개 분기 평균(임대료와 같은 방식)
        "vacancy": None if pd.isna(x["vacancy_gu_2025"]) else {
            "unit": "자치구 평균", "gu": r["gu_name"], "rate_pct": _py(x["vacancy_gu_2025"]),
            "seoul_rate_pct": _py(x["vacancy_seoul_2025"]), "survey_areas": x["vacancy_gu_areas"],
            "basis": "2025년 4개 분기 평균"},
    }


def _analysis(r: pd.Series, industry: str, budget, area_m2, area_assumed) -> dict:
    t = score_table(industry)
    gu_rank, gu_n = _rank_in_gu(r)
    return {
        "area": {"code": int(r["area_code"]), "name": r["area_name"], "gu": r["gu_name"], "dong": r["dong_name"]},
        "industry": {"name": industry, "label": C.INDUSTRY_LABEL[industry]},
        "total": _py(r["total"]),
        "verdict": _verdict(r),
        "rank": {"gu_rank": gu_rank, "gu_n": gu_n, "seoul_rank": int(r["seoul_rank"]), "seoul_n": int(len(t))},
        "items": _items(r),
        "indicators": _indicators(r),
        "sales_shared_with": _sales_twins(r),
        "budget_check": _budget_check(r, industry, budget, area_m2, area_assumed),
        "context": _context(r),
    }


# ── 공개 함수 (MCP 도구) ──────────────────────────────────
@_safe
def search_regions(gu: str | None = None, industry: str | None = None) -> dict:
    """지원 범위 또는 구 안의 상권배후지 목록을 돌려준다."""
    try:
        if gu is None:
            return {"ok": True, "supported_gu": list(C.SUPPORTED_GU),
                    "supported_industries": list(C.INDUSTRY_LABEL.values()),
                    "meta": _meta()}
        g = _norm_gu(gu)
        ind = _norm_industry(industry) if industry is not None else None
        a = data.areas()
        a = a[a["gu_name"] == g].sort_values("area_code")
        rows = []
        t = score_table(ind).set_index("area_code") if ind else None
        for x in a.itertuples():
            row = {"code": int(x.area_code), "name": x.area_name, "dong": x.dong_name}
            if t is not None:
                rr = t.loc[x.area_code]
                row["has_sales_data"] = rr["status_sales"] != STATUS_MISSING
                row["total"] = _py(rr["total"])
            rows.append(row)
        return {"ok": True, "gu": g, "industry": ind, "count": len(rows), "areas": rows, "meta": _meta()}
    except CoreInputError as e:
        return _err(e)


@_safe
def analyze_region(area_code, industry: str, budget_manwon=None, area_m2=None) -> dict:
    """상권배후지 1곳의 6개 항목 점수·판정·지표·예산 확인."""
    try:
        ind = _norm_industry(industry)
        budget = _norm_budget(budget_manwon)
        a_m2, assumed = _norm_area_m2(area_m2, ind)
        r = _row(area_code, ind)
        return {"ok": True, **_analysis(r, ind, budget, a_m2, assumed), "meta": _meta()}
    except CoreInputError as e:
        return _err(e)


@_safe
def compare_regions(gu: str | None, industry: str, budget_manwon=None, area_codes=None,
                    top_n: int = C.COMPARE_MAX, area_m2=None) -> dict:
    """후보 2~3곳 비교. area_codes가 없으면 구 안에서 총점 상위 top_n곳을 고른다."""
    try:
        ind = _norm_industry(industry)
        budget = _norm_budget(budget_manwon)
        a_m2, assumed = _norm_area_m2(area_m2, ind)
        if area_codes:
            if not isinstance(area_codes, (list, tuple)) or not (C.COMPARE_MIN <= len(area_codes) <= C.COMPARE_MAX):
                raise CoreInputError("INVALID_INPUT", f"비교할 상권배후지는 {C.COMPARE_MIN}~{C.COMPARE_MAX}곳이어야 합니다.")
            rows = [_row(c, ind) for c in area_codes]
            if len({int(r["area_code"]) for r in rows}) != len(rows):
                raise CoreInputError("INVALID_INPUT", "같은 상권배후지가 중복되었습니다.")
            selection = "사용자 지정"
            g = _norm_gu(gu) if gu else None
        else:
            g = _norm_gu(gu)
            if isinstance(top_n, bool) or not isinstance(top_n, int) or not (C.COMPARE_MIN <= top_n <= C.COMPARE_MAX):
                raise CoreInputError("INVALID_INPUT", f"top_n은 {C.COMPARE_MIN}~{C.COMPARE_MAX} 사이 정수여야 합니다.")
            t = score_table(ind)
            cand = t[(t["gu_name"] == g) & (t["status_sales"] != STATUS_MISSING) & (t["missing_count"] <= 1)]
            if len(cand) < C.COMPARE_MIN:
                raise CoreInputError("INSUFFICIENT_DATA", f"{g} {C.INDUSTRY_LABEL[ind]}은(는) 비교할 수 있는 상권배후지가 부족합니다.")
            cand = cand.sort_values(["total", "area_code"], ascending=[False, True])
            rows, used_groups, skipped = [], set(), []
            for _, r in cand.iterrows():
                grp = r["sales_group"]
                if not pd.isna(grp) and int(grp) in used_groups:
                    skipped.append({"code": int(r["area_code"]), "name": r["area_name"]})
                    continue
                if not pd.isna(grp):
                    used_groups.add(int(grp))
                rows.append(r)
                if len(rows) == top_n:
                    break
            if len(rows) < C.COMPARE_MIN:
                raise CoreInputError("INSUFFICIENT_DATA", f"{g} {C.INDUSTRY_LABEL[ind]}은(는) 비교할 수 있는 상권배후지가 부족합니다.")
            selection = (f"{g} 안에서 총점 상위 {len(rows)}곳 (매출 데이터 없는 곳·2개 이상 항목 결측 제외, "
                         "같은 추정매출을 공유하는 배후지는 한 곳만)")
        if area_codes:
            skipped = []
        rows = sorted(rows, key=lambda r: (-float(r["total"]), int(r["area_code"])))
        warnings = []
        t_all = score_table(ind)
        n_sales = int((t_all["status_sales"] != STATUS_MISSING).sum())
        if n_sales / len(t_all) < C.INDUSTRY_COVERAGE_LOW:
            warnings.append(f"{C.INDUSTRY_LABEL[ind]}은(는) 서울 상권배후지 {len(t_all):,}곳 중 {n_sales:,}곳"
                            f"({n_sales / len(t_all) * 100:.0f}%)에만 매출 데이터가 있어 다른 업종보다 비교 대상이 적습니다. "
                            "점수는 매출 데이터가 있는 곳 사이의 상대 순위로 보고, 후보 주변 상권도 현장에서 함께 확인하세요.")
        groups = [int(r["sales_group"]) for r in rows if not pd.isna(r["sales_group"])]
        for grp in sorted({x for x in groups if groups.count(x) > 1}):
            names = [f"{r['area_name']}({int(r['area_code'])})" for r in rows
                     if not pd.isna(r["sales_group"]) and int(r["sales_group"]) == grp]
            warnings.append(f"{', '.join(names)}은(는) 서울시 추정매출 값이 같습니다. "
                            "매출·성장성 차이는 점포 수 차이에서만 생기므로 사실상 같은 상권으로 보고 비교하세요.")
        cands = []
        for i, r in enumerate(rows, 1):
            cands.append({"compare_rank": i, **_analysis(r, ind, budget, a_m2, assumed)})
        sensitive = [c["area"]["name"] for c in cands if c["verdict"].get("sensitive_to_missing")]
        if sensitive:
            warnings.append(f"{', '.join(sensitive)}은(는) 데이터가 없는 항목 때문에 판정이 달라질 수 있습니다. "
                            "판정 근거의 총점 범위를 확인하세요.")
        best = {}
        for key, cfg in C.ITEMS.items():
            scores = [(c["items"][list(C.ITEMS).index(key)]["score"], c["area"]["code"]) for c in cands]
            top = max(scores, key=lambda s: (s[0], -s[1]))
            best[key] = {"label": cfg["label"], "area_code": top[1], "score": top[0]}
        return {"ok": True, "gu": g, "industry": {"name": ind, "label": C.INDUSTRY_LABEL[ind]},
                "selection": selection, "skipped_shared_sales": skipped, "warnings": warnings,
                "candidates": cands, "best_by_item": best, "meta": _meta()}
    except CoreInputError as e:
        return _err(e)


CHECKLIST_COMMON = [
    "실제 매물의 보증금·월세·관리비·권리금을 확인하세요. 이 결과의 임대료는 자치구 평균 참고값입니다.",
    "건축물대장에서 용도(근린생활시설 등)와 해당 업종 영업 가능 여부를 확인하세요.",
    "등기부등본으로 근저당·가압류 등 권리관계를 확인하세요.",
    "같은 건물 내 동일 업종 입점 제한(독점) 조항이 있는지 확인하세요.",
    "상가건물 임대차보호법 적용 여부와 계약갱신요구권 행사 가능 기간을 확인하세요.",
    "유동인구는 분기 평균 추정치만 반영했습니다. 요일·시간대별 실제 흐름은 현장에서 직접 확인하세요.",
]
CHECKLIST_INDUSTRY = {
    "커피-음료": ["좌석 수 대비 테이크아웃 비중과 피크 시간대 회전율을 현장에서 확인하세요."],
    "치킨전문점": ["배달 가능 권역과 배달앱 수수료·배달비 조건을 계약 전에 계산하세요."],
    "편의점": ["가맹본부의 근접 출점 기준과 기존 점포와의 거리를 확인하세요."],
    "한식음식점": ["주방 배기·가스·급배수 설비 상태와, 건물 용도상 일반음식점 영업이 가능한지 확인하세요."],
    "중식음식점": ["화구·배기 설비 용량과 배달 비중, 배달앱 수수료·배달비 조건을 계약 전에 계산하세요."],
    "분식전문점": ["객단가가 낮아 회전율이 중요합니다. 점심·하교 시간대 유동 인구와 좌석·포장 동선을 현장에서 확인하세요."],
    "호프-간이주점": ["야간 영업 소음 민원 이력과, 해당 층·건물에서 주점 영업이 가능한지(건물 용도) 확인하세요."],
    "제과점": ["오븐 등 설비에 필요한 전력 용량과, 가까운 프랜차이즈 제과점과의 거리를 확인하세요."],
    "패스트푸드점": ["가맹본부의 근접 출점 기준과 배달·포장 고객의 정차 가능 여부를 확인하세요."],
    "미용실": ["급배수 설비와 예약 수요(주변 주거·직장 인구)를 확인하고, 미용업 영업 신고에 필요한 면허 요건을 준비하세요."],
    "네일숍": ["환기 설비와 건물의 업종 제한 여부를 확인하고, 미용업(네일) 영업 신고에 필요한 면허 요건을 준비하세요."],
}


def _risk_notes(r: pd.Series, industry: str, budget_check: dict | None, experience) -> list[dict]:
    notes = []

    def add(level, item, msg, **basis):
        notes.append({"level": level, "item": item, "message": msg, "basis": {k: _py(v) for k, v in basis.items()}})

    low = C.RISK_LOW_PERCENTILE
    sim = _py(r["similar_avg"])
    if r["status_stability"] != STATUS_MISSING and r["score_stability"] <= low:
        add("주의", "안정성", f"2024~2025년 폐업 점포 {int(r['close_2y'])}곳(평균 유사업종 점포 {_py(r['similar_avg_2y'])}곳)으로 "
            f"폐업 비율이 서울 같은 업종 하위 {low:g}%입니다.",
            close_2y=r["close_2y"], similar_avg_2y=r["similar_avg_2y"], score=r["score_stability"])
    if r["status_competition"] != STATUS_MISSING and r["score_competition"] <= low:
        add("주의", "경쟁", f"수요 1,000명당 유사업종 점포 {r['raw_competition']}개로 서울 같은 업종 하위 {low:g}%(과밀)입니다.",
            per_1000=r["raw_competition"], score=r["score_competition"])
    if r["status_sales"] != STATUS_MISSING and r["score_sales"] <= low:
        add("주의", "매출", f"점포당 분기 평균 추정매출이 서울 같은 업종 하위 {low:g}%입니다.",
            sales_per_store=r["raw_sales"], score=r["score_sales"])
    g = r["raw_growth"]
    if g is not None and not (isinstance(g, float) and math.isnan(g)) and g < 0:
        add("주의" if g <= C.GROWTH_DECLINE_WARN else "확인", "성장성", f"2023년 대비 2025년 추정매출이 {abs(g)*100:.1f}% 감소했습니다.", growth=g)
    if r["status_growth"] == STATUS_MISSING:
        add("확인", "성장성", "2023년·2025년 4개 분기 매출이 모두 있지 않거나 2023년 매출이 같은 업종 하위 10% 미만이라 "
            "성장성을 계산하지 않았습니다(중립 50점).")
    if g is not None and not (isinstance(g, float) and math.isnan(g)) and abs(g) > C.GROWTH_EXTREME:
        add("확인", "성장성", f"증감률 {g*100:.1f}%는 극단값입니다. 2023년 매출 규모가 작거나 점포 수 변화가 컸을 수 있습니다.", growth=g)
    t = score_table(industry)
    q = C.SHARE_HIGH_QUANTILE
    ws, ns = _py(r["weekend_share"]), _py(r["night_share"])
    w_cut = round(float(t["weekend_share"].quantile(q)), 4)
    n_cut = round(float(t["night_share"].quantile(q)), 4)
    if ws is not None and ws >= w_cut:
        add("확인", "매출 구조", f"주말 매출 비중 {ws*100:.1f}%로 서울 같은 업종 상위 {(1-q)*100:g}%(기준 {w_cut*100:.1f}%)입니다. 평일 매출을 현장에서 확인하세요.",
            weekend_share=ws, cut=w_cut)
    if ns is not None and ns >= n_cut:
        add("확인", "매출 구조", f"21시~06시 매출 비중 {ns*100:.1f}%로 서울 같은 업종 상위 {(1-q)*100:g}%(기준 {n_cut*100:.1f}%)입니다. 영업시간·인건비 계획에 반영하세요.",
            night_share=ns, cut=n_cut)
    fr = _py(r["franchise_avg"])
    if sim and fr is not None and fr / sim >= C.FRANCHISE_SHARE_HIGH:
        add("확인", "경쟁", f"유사업종 점포 중 프랜차이즈 비중이 {fr/sim*100:.1f}%입니다.", franchise_share=round(fr / sim, 4))
    if r["status_competition"] == STATUS_SMALL:
        add("확인", "표본", f"평균 유사업종 점포가 {sim}곳으로 적어 경쟁·매출·안정성 수치의 변동이 클 수 있습니다.", similar_avg=sim)
    twins = _sales_twins(r)
    if twins:
        add("확인", "데이터", "서울시 추정매출이 " + ", ".join(f"{x['name']}({x['code']})" for x in twins)
            + "와(과) 같은 값입니다. 매출 수치는 이웃 배후지와 함께 추정된 값으로 보세요.",
            shared_with=[x["code"] for x in twins])
    if r["status_cost"] == STATUS_MISSING:
        add("확인", "비용", f"{r['gu_name']}에는 한국부동산원 소규모 상가 임대료 조사 상권이 없어 비용 점수를 중립 50점으로 두었습니다.")
    if budget_check and budget_check.get("status") == "부담 큼":
        add("주의", "예산", budget_check["message"] + f" (기준 {C.RENT_BUDGET_SHARE_HIGH*100:g}% 초과)",
            rent_share_of_budget=budget_check["rent_share_of_budget"])
    if experience in ("없음", "1년 미만") and (r["score_competition"] <= 40 or r["score_stability"] <= 40):
        add("확인", "경험", "창업 경험이 적은데 경쟁 또는 안정성 점수가 40점 이하입니다. 같은 업종 근무 경험이나 교육을 먼저 고려하세요.")
    return notes


@_safe
def get_risk_notes(area_code, industry: str, budget_manwon=None, experience=None, area_m2=None) -> dict:
    """데이터 기반 위험 메모 + 계약 전 확인 목록."""
    try:
        ind = _norm_industry(industry)
        budget = _norm_budget(budget_manwon)
        exp = _norm_experience(experience)
        a_m2, assumed = _norm_area_m2(area_m2, ind)
        r = _row(area_code, ind)
        bc = _budget_check(r, ind, budget, a_m2, assumed)
        return {"ok": True, "area": {"code": int(r["area_code"]), "name": r["area_name"], "gu": r["gu_name"]},
                "industry": {"name": ind, "label": C.INDUSTRY_LABEL[ind]},
                "notes": _risk_notes(r, ind, bc, exp),
                "checklist": CHECKLIST_COMMON + CHECKLIST_INDUSTRY[ind],
                "meta": _meta()}
    except CoreInputError as e:
        return _err(e)


@_safe
def create_report(gu: str, industry: str, budget_manwon, experience=None, area_codes=None,
                  area_m2=None, use_llm: bool | None = None) -> dict:
    """템플릿 리포트(항상 생성) + LLM 해석(설정된 경우에만 덧붙임)."""
    from .report import render_markdown
    from . import llm

    try:
        budget = _norm_budget(budget_manwon, required=True)
        exp = _norm_experience(experience)
    except CoreInputError as e:
        return _err(e)
    cmp_ = compare_regions(gu, industry, budget, area_codes=area_codes, area_m2=area_m2)
    if not cmp_["ok"]:
        return cmp_
    ind = cmp_["industry"]["name"]
    risks = {}
    for c in cmp_["candidates"]:
        rr = get_risk_notes(c["area"]["code"], ind, budget, exp, area_m2)
        risks[str(c["area"]["code"])] = {"notes": rr["notes"], "checklist": rr["checklist"]}
    inputs = {"gu": cmp_["gu"], "industry": cmp_["industry"]["label"], "budget_manwon": budget,
              "experience": exp, "area_codes": list(area_codes) if area_codes else None}
    md = render_markdown(inputs, cmp_, risks)
    result = {"ok": True, "inputs": inputs, "report_markdown": md, "comparison": cmp_, "risks": risks,
              "meta": _meta()}
    want = llm.is_configured() if use_llm is None else bool(use_llm)
    result["llm"] = llm.interpret(md, cmp_) if want else {"used": False, "status": "LLM 미사용", "text": None}
    return result


@_safe
def data_status() -> dict:
    """데이터 현황(읽기 전용): 기준·지원 범위·커버리지·가중치·원본 파일. 화면의 '데이터 현황' 탭용."""
    m = data.meta()
    rent = set(data.rent_gu()["gu_name"])
    coverage = []
    for gu in C.SUPPORTED_GU:
        for ind, label in C.INDUSTRY_LABEL.items():
            t = score_table(ind)
            g = t[t["gu_name"] == gu]
            coverage.append({
                "gu": gu, "industry": label, "areas": int(len(g)),
                "with_sales": int((g["status_sales"] != STATUS_MISSING).sum()),
                "with_growth": int((g["status_growth"] != STATUS_MISSING).sum()),
                "small_sample": int((g["status_competition"] == STATUS_SMALL).sum()),
                "shared_sales": int(g["sales_group"].notna().sum()),
                "rent_available": gu in rent,
            })
    items = [{"key": k, "label": v["label"], "weight": v["weight"],
              "direction": "높을수록 좋음" if v["higher_better"] else "낮을수록 좋음",
              "desc": RAW_DESC[k][0] + (" + 유동인구. 두 값의 백분위를 평균해 다시 순위화" if k == "demand" else ""),
              "data_type": "실데이터", "source": ITEM_SOURCES[k]} for k, v in C.ITEMS.items()]
    return {
        "ok": True,
        "build_version": m["build_version"], "base_year": m["base_year"],
        "growth_from_year": m["growth_from_year"], "stability_years": m.get("stability_years"),
        "rent_latest_period": m.get("rent_latest_period"), "shop_info_date": m.get("shop_info_date"),
        "area_count": m["area_count"], "coverage": coverage, "items": items,
        "assumptions": [{"name": "예산 확인용 매장 면적(㎡)", "value": C.DEFAULT_AREA_M2, "used_in_score": False}],
        "thresholds": {"추천": C.VERDICT_RECOMMEND, "조건부": C.VERDICT_CONDITIONAL,
                       "표본 적음(평균 유사업종 점포 미만)": C.MIN_STORES_FOR_RELIABLE,
                       "성장성 최소 기준(2023년 매출 하위 분위)": C.GROWTH_MIN_BASE_QUANTILE},
        "sources": [{"kind": s["kind"], "encoding": s["encoding"], "rows_used": s["rows_used"],
                     "sha256_12": s["sha256"][:12]} for s in m["sources"]],
        "meta": _meta(),
    }
