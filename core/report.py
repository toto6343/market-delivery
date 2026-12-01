"""LLM 없이 완성되는 템플릿 리포트(Markdown)."""
from __future__ import annotations

from . import config as C

SOURCES = [
    "서울시 상권분석서비스: 상주인구·직장인구·길단위인구·점포·추정매출 (상권배후지 단위) — 수요·경쟁·매출·안정성·성장성",
    "한국부동산원 상업용부동산 임대동향조사 지역별 임대료(소규모 상가) — 비용 (상권→자치구 수작업 매핑 후 평균)",
    "서울시 상권분석서비스: 상권변화지표(행정동)·집객시설·아파트 (2025년 4분기) — 상권 환경 참고 지표, 점수 미반영",
    "한국부동산원 상업용부동산 임대동향조사 지역별 공실률(소규모 상가) — 상권 환경 참고 지표, 점수 미반영 (상권→자치구 평균)",
]


def _won_eok(v: int) -> str:
    return f"약 {v / 1e8:.1f}억 원"


def _context_rows(cands: list[dict]) -> list[str]:
    """상권 환경 참고 표. 모든 후보에 참고 지표가 없으면 빈 목록."""
    ctxs = [c.get("context") or {} for c in cands]
    if not any(x.get("available") for x in ctxs):
        return []
    basis = next(x["basis"] for x in ctxs if x.get("available"))
    seoul = next((x["change"] for x in ctxs if x.get("change")), None)
    vac_seoul = next((x["vacancy"]["seoul_rate_pct"] for x in ctxs if x.get("vacancy")), None)

    def cell(x, fn):
        try:
            v = fn(x)
        except (KeyError, TypeError):
            v = None
        return v if v is not None else "데이터 없음"

    rows = [
        ("상권 변화 (행정동 단위)", lambda x: f"{x['change']['name']}({x['change']['code']}) · {x['change']['dong']}"),
        (f"운영 중 점포 평균 영업 기간 (서울 {seoul['seoul_op_months']}개월)" if seoul else "운영 중 점포 평균 영업 기간",
         lambda x: f"{x['change']['op_months']}개월"),
        (f"폐업 점포 평균 영업 기간 (서울 {seoul['seoul_close_months']}개월)" if seoul else "폐업 점포 평균 영업 기간",
         lambda x: f"{x['change']['close_months']}개월"),
        ("집객시설 수 (서울 백분위)", lambda x: f"{x['facilities']['total']}곳 ({x['facilities']['total_pct']})"),
        ("지하철역 / 버스정거장", lambda x: f"{x['facilities']['subway']} / {x['facilities']['bus_stop']}"),
        ("학교(초·중·고) / 대학교", lambda x: f"{x['facilities']['schools']} / {x['facilities']['university']}"),
        ("아파트 세대 수 (서울 백분위)", lambda x: f"{x['apartment']['households']:,}세대 ({x['apartment']['households_pct']})"),
        (f"소규모 상가 공실률 (자치구 평균, 서울 {vac_seoul}%)" if vac_seoul is not None else "소규모 상가 공실률 (자치구 평균)",
         lambda x: f"{x['vacancy']['rate_pct']}%"),
        ("아파트 평균 시가 (서울 백분위)", lambda x: f"{_won_eok(x['apartment']['avg_price_won'])} ({x['apartment']['avg_price_pct']})"),
    ]
    L = [f"### 상권 환경 (참고 지표, 점수 미반영 · {basis}, 연 1회 갱신)",
         "| 지표 | " + " | ".join(c["area"]["name"] for c in cands) + " |", "|---|" + "---|" * len(cands)]
    for label, fn in rows:
        L.append(f"| {label} | " + " | ".join(str(cell(x, fn)) for x in ctxs) + " |")
    codes = sorted({x["change"]["code"] for x in ctxs if x.get("change")})
    if codes:
        L.append("")
        L.append("상권 변화 등급의 뜻 (서울시 상권분석서비스 정의 요약):")
        L += [f"- {code} {C.CHANGE_MEANING[code]}" for code in codes if code in C.CHANGE_MEANING]
    L.append("")
    L.append("백분위는 서울 상권배후지 1,071곳 중 상대 위치(0~100, 높을수록 많거나 비쌈)입니다. "
             "상권 변화는 행정동 단위, 공실률은 한국부동산원 조사 상권의 자치구 평균(2025년 4개 분기)이라 "
             "같은 동·구의 후보는 값이 같습니다.")
    return L


def _fmt_raw(v, unit: str) -> str:
    if v is None:
        return "-"
    if unit == "비율":
        return f"{v*100:.1f}%"
    if unit == "원":
        return f"{v/10000:,.0f}만원"
    if unit == "명":
        return f"{v:,.0f}명"
    if unit == "천원/㎡":
        return f"{v:,.2f}천원/㎡"
    return f"{v:,}{unit}"


def render_markdown(inputs: dict, cmp_: dict, risks: dict) -> str:
    cands = cmp_["candidates"]
    meta = cmp_["meta"]
    L = []
    L.append(f"# 상권 비교 리포트: {inputs['gu'] or '지정 후보'} · {inputs['industry']}")
    exp = inputs["experience"] or "미입력"
    L.append(f"- 입력: 예산 {inputs['budget_manwon']:,}만원 · 경험 {exp}")
    L.append(f"- 후보 선정: {cmp_['selection']}")
    L.append(f"- 기준: {meta['base_year']}년 데이터 (성장성은 {meta['growth_from_year']}년 대비)")
    L.append("")
    L.append(f"> {C.DISCLAIMER}")
    L.append("")
    for w in cmp_.get("warnings", []):
        L.append(f"> ⚠️ {w}")
        L.append("")

    L.append("## 1. 한눈에 보기")
    L.append("| 순위 | 상권배후지 | 행정동 | 총점 | 판정 | 구 내 순위 |")
    L.append("|---|---|---|---|---|---|")
    for c in cands:
        a, rk = c["area"], c["rank"]
        L.append(f"| {c['compare_rank']} | {a['name']} ({a['code']}) | {a['dong']} | {c['total']} | "
                 f"{c['verdict']['label']} | {rk['gu_rank']}/{rk['gu_n']} |")
    L.append("")

    L.append("## 2. 항목별 점수 (0~100, 같은 업종 내 백분위)")
    head = "| 항목(가중치) | " + " | ".join(c["area"]["name"] for c in cands) + " |"
    L.append(head)
    L.append("|---|" + "---|" * len(cands))
    for i, (key, cfg) in enumerate(C.ITEMS.items()):
        cells = []
        for c in cands:
            it = c["items"][i]
            tag = "" if it["status"] == "정상" else f" ({it['status']})"
            cells.append(f"{it['score']}{tag}")
        L.append(f"| {cfg['label']}({cfg['weight']}) | " + " | ".join(cells) + " |")
    L.append("")
    L.append("### 근거 수치")
    L.append("| 항목 | 지표 | " + " | ".join(c["area"]["name"] for c in cands) + " |")
    L.append("|---|---|" + "---|" * len(cands))
    for i, (key, cfg) in enumerate(C.ITEMS.items()):
        it0 = cands[0]["items"][i]
        cells = [_fmt_raw(c["items"][i]["raw_value"], it0["unit"]) for c in cands]
        L.append(f"| {cfg['label']} | {it0['raw_desc']} | " + " | ".join(cells) + " |")
        if key == "demand":
            fl = [_fmt_raw(c["items"][i]["detail"]["floating_pop"], "명") for c in cands]
            L.append("| 수요 | 유동인구 (2025년 분기 평균, 수요 점수에 함께 반영) | " + " | ".join(fl) + " |")
    L.append("")
    ctx = _context_rows(cands)
    if ctx:
        L += ctx
        L.append("")

    L.append("## 3. 후보별 판단과 계약 전 확인할 점")
    for c in cands:
        a = c["area"]
        L.append(f"### {c['compare_rank']}. {a['name']} ({a['dong']}) — {c['verdict']['label']}")
        L.append(f"- 판정 근거: {c['verdict']['reason']}")
        strong = [it["label"] for it in c["items"] if it["status"] != "데이터 없음" and it["score"] >= 70]
        weak = [it["label"] for it in c["items"] if it["status"] != "데이터 없음" and it["score"] <= 30]
        L.append(f"- 강점(70점 이상): {', '.join(strong) if strong else '없음'}")
        L.append(f"- 약점(30점 이하): {', '.join(weak) if weak else '없음'}")
        bc = c["budget_check"]
        if bc:
            L.append(f"- 예산 확인({bc['status']}, 점수 미반영): {bc['message']} "
                     f"제외 항목: {', '.join(bc['excludes'])}")
        notes = [n for n in risks[str(a["code"])]["notes"] if n["item"] != "예산"]  # 예산은 위 줄에 이미 표시
        if notes:
            L.append("- 데이터 기반 메모:")
            for n in notes:
                L.append(f"  - [{n['level']}] {n['item']}: {n['message']}")
        L.append("")
    checklist = risks[str(cands[0]["area"]["code"])]["checklist"]
    L.append("### 공통 확인 목록")
    for x in checklist:
        L.append(f"- [ ] {x}")
    L.append("")

    L.append("## 4. 데이터 출처")
    for src in SOURCES:
        L.append(f"- {src}")
    L.append("- 참고 점포 수: 소상공인시장진흥공단 상가(상권)정보 2026.09 (점수 미반영)")
    L.append(f"- 샘플(추정) 데이터 사용 항목: 없음. 가정값: 예산 확인용 매장 면적")
    L.append("")
    L.append("## 5. 이용 안내")
    L.append(C.USAGE_NOTICE)
    return "\n".join(L) + "\n"
