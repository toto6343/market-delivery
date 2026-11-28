"""원본 CSV(data/raw) → 가공 데이터(data/build) 변환 스크립트.

한 번만 실행한다. 외부 API를 부르지 않는다. 같은 원본이면 같은 결과를 만든다.
    uv run python scripts/build_data.py

원본 파일 중 일부는 압축 해제 과정에서 파일명이 깨져 있으므로(U+FFFD),
파일 종류는 이름이 아니라 헤더 내용으로 판별한다.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "build"
MAPPING = Path(__file__).resolve().parent / "rent_area_mapping.csv"

BUILD_VERSION = "3"
BASE_YEAR = 2025          # 점수 기준 연도 (매출·점포 최신 연도)
GROWTH_FROM_YEAR = 2023   # 성장성 비교 기준 연도
STABILITY_YEARS = (2024, 2025)  # 안정성(폐업 비율)은 2년치를 합쳐 표본을 늘린다
# 서울시 상권분석서비스 업종명 → 소상공인 상가정보 소분류명
INDUSTRIES = {"커피-음료": "카페", "치킨전문점": "치킨", "편의점": "편의점"}

# 컬럼 위치별 기대 이름(한글/영문 두 형식). 위치로 읽되 이름이 다르면 즉시 실패한다.
SALES_COLS = {
    0: ("quarter", "기준_년분기_코드", "stdr_yyqu_cd"),
    3: ("area_code", "상권배후지_코드", "trdar_cd"),
    6: ("industry", "서비스_업종_코드_명", "svc_induty_cd_nm"),
    7: ("sales_amt", "당월_매출_금액", "thsmon_selng_amt"),
    8: ("sales_cnt", "당월_매출_건수", "thsmon_selng_co"),
    10: ("wkend_amt", "주말_매출_금액", "wkend_selng_amt"),
    18: ("t00_06_amt", "시간대_00~06_매출_금액", "tmzon_00_06_selng_amt"),
    23: ("t21_24_amt", "시간대_21~24_매출_금액", "tmzon_21_24_selng_amt"),
}
STORE_COLS = {
    0: ("quarter", "기준_년분기_코드", "stdr_yyqu_cd"),
    3: ("area_code", "상권_코드", "trdar_cd"),
    6: ("industry", "서비스_업종_코드_명", "svc_induty_cd_nm"),
    7: ("stores", "점포_수", "stor_co"),
    8: ("similar_stores", "유사_업종_점포_수", "similr_induty_stor_co"),
    10: ("open_cnt", "개업_점포_수", "opbiz_stor_co"),
    12: ("close_cnt", "폐업_점포_수", "clsbiz_stor_co"),
    13: ("franchise_stores", "프랜차이즈_점포_수", "frc_stor_co"),
}
POP_COLS = {
    "resident": {0: ("quarter", "기준_년분기_코드"), 3: ("area_code", "상권배후지_코드"), 5: ("pop", "총_상주인구_수")},
    "worker": {0: ("quarter", "기준_년분기_코드"), 3: ("area_code", "상권배후지_코드"), 5: ("pop", "총_직장_인구_수")},
    "floating": {0: ("quarter", "기준_년분기_코드"), 3: ("area_code", "상권배후지_코드"), 5: ("pop", "총_유동인구_수")},
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect_encoding(path: Path) -> str:
    sample = path.read_bytes()[:3_000_000]
    errs = {e: sample.decode(e, errors="replace").count("�") for e in ("utf-8-sig", "cp949")}
    return min(errs, key=lambda e: (errs[e], e))


def classify(path: Path, enc: str) -> str | None:
    with open(path, encoding=enc, errors="replace", newline="") as f:
        rows = list(csv.reader([f.readline(), f.readline()]))
    header, first = rows[0], rows[1] if len(rows) > 1 else []
    h = set(header)
    if "총_상주인구_수" in h:
        return "resident"
    if "총_직장_인구_수" in h:
        return "worker"
    if "총_유동인구_수" in h:
        return "floating"
    if len(header) == 55 and header[7] in ("당월_매출_금액", "thsmon_selng_amt"):
        return "sales"
    if len(header) == 14 and header[7] in ("점포_수", "stor_co"):
        return "store"
    if header[:2] == ["No", "지역"] and "임대료" in first:
        # 두 임대료 파일은 헤더가 같아서 파일명으로 구분한다(이 두 파일은 이름이 깨지지 않음)
        if "소규모" in path.name:
            return "rent_small"
        if "집합" in path.name:
            return "rent_collective"
        raise SystemExit(f"임대료 파일 유형(소규모/집합)을 파일명으로 알 수 없습니다: {path.name}")
    if "상가업소번호" in h:
        return "shop_seoul" if "서울특별시" in first else "shop_other"
    return None


def read_positional(path: Path, enc: str, spec: dict) -> pd.DataFrame:
    cols = pd.read_csv(path, encoding=enc, nrows=0).columns
    for pos, (canon, *expected) in spec.items():
        if cols[pos] not in expected:
            raise SystemExit(f"[컬럼 불일치] {path.name} 위치 {pos}: {cols[pos]!r} (기대: {expected})")
    df = pd.read_csv(path, encoding=enc, usecols=list(spec), low_memory=False)
    return df.rename(columns={cols[p]: c for p, (c, *_) in spec.items()})


def load_areas() -> pd.DataFrame:
    import shapefile  # pyshp

    shp = [p for p in RAW.glob("*.shp")]
    if len(shp) != 1:
        raise SystemExit(f"영역 shp 파일이 1개여야 합니다: {shp}")
    r = shapefile.Reader(str(shp[0]), encoding="utf-8")
    recs = [rec.as_dict() for rec in r.records()]
    areas = pd.DataFrame(recs).rename(columns={
        "ALLEY_TRDA": "area_code", "ALLEY_TR_1": "area_name", "SIGNGU_CD": "gu_code",
        "SIGNGU_CD_": "gu_name", "ADSTRD_CD": "dong_code", "ADSTRD_CD_": "dong_name",
    })[["area_code", "area_name", "gu_code", "gu_name", "dong_code", "dong_name"]]
    areas["area_code"] = areas["area_code"].astype("int64")
    return areas.sort_values("area_code").reset_index(drop=True), r, shp[0]


def count_shops(shop_path: Path, shp_reader, shp_path: Path, areas: pd.DataFrame) -> pd.DataFrame:
    """상가정보(서울) 점포를 배후지 폴리곤에 넣어 업종별 점포 수를 센다 (참고 정보용)."""
    from pyproj import CRS, Transformer
    from shapely import STRtree, points
    from shapely.geometry import shape

    crs = CRS.from_wkt(shp_path.with_suffix(".prj").read_text())
    geoms = [shape(s.__geo_interface__) for s in shp_reader.shapes()]
    codes = [int(rec["ALLEY_TRDA"]) for rec in shp_reader.records()]
    tree = STRtree(geoms)

    shop = pd.read_csv(shop_path, encoding="utf-8-sig", usecols=["상가업소번호", "상권업종소분류명", "경도", "위도"])
    shop = shop[shop["상권업종소분류명"].isin(INDUSTRIES.values())].copy()
    tf = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    x, y = tf.transform(shop["경도"].to_numpy(), shop["위도"].to_numpy())
    pt_idx, geom_idx = tree.query(points(x, y), predicate="within")
    hit = pd.DataFrame({"row": pt_idx, "area_code": [codes[g] for g in geom_idx]})
    hit = hit.sort_values(["row", "area_code"]).drop_duplicates("row")  # 경계 중복 시 코드 작은 쪽
    shop = shop.iloc[hit["row"].to_numpy()].assign(area_code=hit["area_code"].to_numpy())
    rev = {v: k for k, v in INDUSTRIES.items()}
    shop["industry"] = shop["상권업종소분류명"].map(rev)
    out = shop.groupby(["area_code", "industry"]).size().rename("shops_202609").reset_index()
    return out


def parse_rent(path: Path, enc: str) -> pd.DataFrame:
    raw = pd.read_csv(path, encoding=enc, header=None, dtype=str)
    periods = raw.iloc[0, 4:].tolist()
    units = set(raw.iloc[2, 4:])
    if units != {"천원/㎡"}:
        raise SystemExit(f"임대료 단위가 예상과 다릅니다: {units}")
    body = raw.iloc[3:].copy()
    body.columns = ["no", "sido", "region", "rent_area"] + periods
    seoul = body[(body["sido"] == "서울") & (body["region"] != body["rent_area"])].copy()
    base_cols = [p for p in periods if p.startswith(f"{BASE_YEAR}년")]
    if len(base_cols) != 4:
        raise SystemExit(f"{BASE_YEAR}년 4개 분기 임대료가 모두 있어야 합니다: {base_cols}")
    for p in periods:
        seoul[p] = pd.to_numeric(seoul[p])
    seoul["rent_2025_avg"] = seoul[base_cols].mean(axis=1).round(2)
    seoul["rent_latest"] = seoul[periods[-1]]
    seoul["rent_latest_period"] = periods[-1]
    mapping = pd.read_csv(MAPPING, encoding="utf-8")
    merged = seoul.merge(mapping[["rent_area", "gu_name"]], on="rent_area", how="left")
    unmapped = merged[merged["gu_name"].isna()]["rent_area"].tolist()
    if unmapped:
        raise SystemExit(f"자치구 매핑이 없는 임대료 상권: {unmapped}")
    return merged[["rent_area", "region", "gu_name", "rent_2025_avg", "rent_latest", "rent_latest_period"]] \
        .sort_values(["gu_name", "rent_area"]).reset_index(drop=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    files: dict[str, list[tuple[Path, str]]] = {}
    sources = []
    for p in sorted(RAW.iterdir(), key=lambda q: q.name):
        if p.suffix.lower() != ".csv":
            continue
        enc = detect_encoding(p)
        kind = classify(p, enc)
        if kind in (None, "shop_other"):
            continue
        files.setdefault(kind, []).append((p, enc))
    for k in ("resident", "worker", "floating", "sales", "store", "rent_small", "rent_collective", "shop_seoul"):
        if k not in files:
            raise SystemExit(f"필요한 원본이 없습니다: {k}")

    areas, shp_reader, shp_path = load_areas()
    ind = list(INDUSTRIES)

    # 매출
    sales = []
    for p, enc in files["sales"]:
        d = read_positional(p, enc, SALES_COLS)
        d = d[d["industry"].isin(ind)]
        sales.append(d)
        sources.append((p, enc, "추정매출", len(d)))
    sales = pd.concat(sales, ignore_index=True)
    sales["year"] = sales["quarter"] // 10
    if sales.duplicated(["quarter", "area_code", "industry"]).any():
        raise SystemExit("추정매출에 중복 행이 있습니다")

    # 점포
    stores = []
    for p, enc in files["store"]:
        d = read_positional(p, enc, STORE_COLS)
        d = d[d["industry"].isin(ind)]
        stores.append(d)
        sources.append((p, enc, "점포", len(d)))
    stores = pd.concat(stores, ignore_index=True)
    stores["year"] = stores["quarter"] // 10

    # 인구
    pops = {}
    pop_label = {"resident": "상주인구", "worker": "직장인구", "floating": "길단위인구(유동인구)"}
    for kind in ("resident", "worker", "floating"):
        (p, enc), = files[kind]
        d = read_positional(p, enc, POP_COLS[kind])
        sources.append((p, enc, pop_label[kind], len(d)))
        d = d[d["quarter"] // 10 == BASE_YEAR]
        pops[kind] = d.groupby("area_code")["pop"].mean().rename(f"{kind}_pop")

    # 지표 테이블: 배후지(영역 shp에 있는 곳) × 업종
    grid = pd.MultiIndex.from_product([areas["area_code"], ind], names=["area_code", "industry"]).to_frame(index=False)

    s_base = sales[sales["year"] == BASE_YEAR].groupby(["area_code", "industry"]).agg(
        sales_q_count=("sales_amt", "size"), sales_amt_year=("sales_amt", "sum"),
        sales_cnt_year=("sales_cnt", "sum"), wkend_amt=("wkend_amt", "sum"),
        night_amt=("t21_24_amt", "sum"), dawn_amt=("t00_06_amt", "sum"))
    s_base["weekend_share"] = (s_base["wkend_amt"] / s_base["sales_amt_year"]).round(4)
    s_base["night_share"] = ((s_base["night_amt"] + s_base["dawn_amt"]) / s_base["sales_amt_year"]).round(4)
    s_base = s_base.drop(columns=["wkend_amt", "night_amt", "dawn_amt"])
    s_from = sales[sales["year"] == GROWTH_FROM_YEAR].groupby(["area_code", "industry"]).agg(
        sales_q_count_from=("sales_amt", "size"), sales_amt_from=("sales_amt", "sum"))

    st_base = stores[stores["year"] == BASE_YEAR].groupby(["area_code", "industry"]).agg(
        store_q_count=("stores", "size"), stores_avg=("stores", "mean"),
        similar_avg=("similar_stores", "mean"), franchise_avg=("franchise_stores", "mean"),
        open_year=("open_cnt", "sum"), close_year=("close_cnt", "sum"))
    for c in ("stores_avg", "similar_avg", "franchise_avg"):
        st_base[c] = st_base[c].round(2)
    st_2y = stores[stores["year"].isin(STABILITY_YEARS)].groupby(["area_code", "industry"]).agg(
        store_q_count_2y=("stores", "size"), similar_avg_2y=("similar_stores", "mean"),
        close_2y=("close_cnt", "sum"))
    st_2y["similar_avg_2y"] = st_2y["similar_avg_2y"].round(2)

    shops = count_shops(files["shop_seoul"][0][0], shp_reader, shp_path, areas)
    sources.append((files["shop_seoul"][0][0], "utf-8-sig", "상가정보(서울)", None))

    m = (grid.merge(s_base.reset_index(), how="left", on=["area_code", "industry"])
             .merge(s_from.reset_index(), how="left", on=["area_code", "industry"])
             .merge(st_base.reset_index(), how="left", on=["area_code", "industry"])
             .merge(st_2y.reset_index(), how="left", on=["area_code", "industry"])
             .merge(shops, how="left", on=["area_code", "industry"]))
    m["resident_pop"] = m["area_code"].map(pops["resident"]).round(1)
    m["worker_pop"] = m["area_code"].map(pops["worker"]).round(1)
    m["floating_pop"] = m["area_code"].map(pops["floating"]).round(1)
    m["shops_202609"] = m["shops_202609"].fillna(0).astype("int64")
    m = m.sort_values(["industry", "area_code"]).reset_index(drop=True)

    # 연도별 매출 추이 (보고서 표시용)
    yearly = sales.groupby(["area_code", "industry", "year"]).agg(
        q_count=("sales_amt", "size"), sales_amt=("sales_amt", "sum")).reset_index() \
        .sort_values(["industry", "area_code", "year"]).reset_index(drop=True)

    # 임대료
    # 임대료: 소규모 상가(점수용) + 집합상가(참고용)
    rent_frames, rent_gus = [], []
    for kind, rtype, label in (("rent_small", "소규모", "임대료(소규모 상가)"), ("rent_collective", "집합", "임대료(집합상가)")):
        (rp, renc), = files[kind]
        ra = parse_rent(rp, renc).assign(rent_type=rtype)
        sources.append((rp, renc, label, len(ra)))
        rent_frames.append(ra)
        col = "rent_2025_avg" if rtype == "소규모" else "rent_collective_2025_avg"
        g = ra.groupby("gu_name").agg(**{col: ("rent_2025_avg", "mean"),
                                         f"{col}_areas": ("rent_area", lambda x: ", ".join(sorted(x)))})
        g[col] = g[col].round(2)
        rent_gus.append(g)
    rent_areas = pd.concat(rent_frames, ignore_index=True).sort_values(["rent_type", "gu_name", "rent_area"])         .reset_index(drop=True)
    rent_gu = rent_gus[0].join(rent_gus[1], how="outer").reset_index().sort_values("gu_name").reset_index(drop=True)

    areas.to_parquet(OUT / "areas.parquet", index=False)
    m.to_parquet(OUT / "metrics.parquet", index=False)
    yearly.to_parquet(OUT / "sales_yearly.parquet", index=False)
    rent_areas.to_parquet(OUT / "rent_areas.parquet", index=False)
    rent_gu.to_parquet(OUT / "rent_gu.parquet", index=False)

    meta = {
        "build_version": BUILD_VERSION,
        "base_year": BASE_YEAR,
        "growth_from_year": GROWTH_FROM_YEAR,
        "stability_years": list(STABILITY_YEARS),
        "industries": INDUSTRIES,
        "rent_latest_period": rent_areas["rent_latest_period"].iloc[0],
        "shop_info_date": "2026-09",
        "area_count": int(len(areas)),
        "sources": [
            {"file": p.name, "kind": k, "encoding": e, "rows_used": r, "sha256": sha256(p)}
            for p, e, k, r in sorted(sources, key=lambda t: (t[2], t[0].name))
        ],
    }
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"areas={len(areas)} metrics={len(m)} yearly={len(yearly)} rent_areas={len(rent_areas)} rent_gu={len(rent_gu)}")
    print(f"→ {OUT}")


if __name__ == "__main__":
    sys.exit(main())
