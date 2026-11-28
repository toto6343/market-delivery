"""Gradio 화면. 계산은 모두 core가 하고, 이 파일은 입력을 받고 결과를 보여 주기만 한다.

실행: uv run python app.py   → http://127.0.0.1:7860
"""
from __future__ import annotations

import html
import logging
import os

# Gradio의 사용 통계 전송(huggingface.co·api.gradio.app)을 끈다. gradio를 import하기 전에 설정해야 한다
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr  # noqa: E402
import pandas as pd  # noqa: E402

import core  # noqa: E402
from core import config as C  # noqa: E402
from core import llm  # noqa: E402

GU_CHOICES = list(C.SUPPORTED_GU)
INDUSTRY_CHOICES = ["카페", "치킨", "편의점"]
EXP_CHOICES = ["(선택 안 함)", *C.EXPERIENCE_LEVELS]
VERDICT_ICON = {"추천": "✅ 추천", "조건부": "🟡 조건부", "비추천": "⛔ 비추천", "판단 보류": "⚪ 판단 보류"}


def area_choices(gu: str, industry: str):
    r = core.search_regions(gu, industry)
    if not r["ok"]:
        return gr.update(choices=[], value=[])
    ch = [(f"{a['name']} · {a['dong']} ({a['code']})" + ("" if a["has_sales_data"] else " · 매출 데이터 없음"), a["code"])
          for a in r["areas"]]
    return gr.update(choices=ch, value=[])


def _summary_df(cmp_: dict) -> pd.DataFrame:
    rows = []
    for c in cmp_["candidates"]:
        bc = c["budget_check"] or {}
        # 휴대폰(375px)에서도 한 화면에 들어가도록 짧은 열 6개만 둔다. 행정동은 막대그래프 범례와 리포트에 있다
        rows.append({
            "순위": c["compare_rank"], "상권배후지": c["area"]["name"],
            "총점": c["total"], "판정": VERDICT_ICON.get(c["verdict"]["label"], c["verdict"]["label"]),
            "구 내": f"{c['rank']['gu_rank']}/{c['rank']['gu_n']}",
            "임대료": bc.get("status", "-"),
        })
    return pd.DataFrame(rows)


def _score_df(cmp_: dict) -> pd.DataFrame:
    rows = []
    for i, (key, cfg) in enumerate(C.ITEMS.items()):
        row = {"항목": f"{cfg['label']} ({cfg['weight']})"}
        for c in cmp_["candidates"]:
            it = c["items"][i]
            mark = "" if it["status"] == "정상" else f" ※{it['status']}"
            row[c["area"]["name"]] = f"{it['score']:.1f}{mark}"
        rows.append(row)
    return pd.DataFrame(rows)


# 점수 칸 색: 50점(중앙)을 중립으로 두고 높으면 파랑, 낮으면 주황 계열(diverging). 글자는 항상 진한 잉크
_BANDS = [(70, "#b7d3f6"), (60, "#e3eefb"), (40, None), (30, "#fbe3d6"), (-1, "#f6c3a8")]


def _cell_style(v) -> str:
    try:
        x = float(str(v).split()[0])
    except (ValueError, IndexError):
        return ""
    for lo, bg in _BANDS:
        if x >= lo:
            return f"background-color: {bg}; color: #0b0b0b" if bg else ""
    return ""


def _score_styler(df: pd.DataFrame):
    cols = [c for c in df.columns if c != "항목"]
    return df.style.map(_cell_style, subset=cols)


# 후보 2~3곳의 항목별 점수 막대 (분류색 1~3번 고정 순서, 밝은/어두운 테마 각각 지정)
_SERIES_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a"]
_SERIES_DARK = ["#3987e5", "#d95926", "#199e70"]

_CHART_CSS = """
.sw-chart{@@LIGHT@@--ink:#1f1f1e;--muted:#6b6b68;--grid:#e6e6e3;font-size:13px;color:var(--ink)}
.dark .sw-chart{@@DARK@@--ink:#ededea;--muted:#a3a39f;--grid:#3a3a38}
.sw-legend{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0 0 8px}
.sw-leg{display:inline-flex;align-items:center;gap:6px;color:var(--ink)}
.sw-leg i{width:10px;height:10px;border-radius:2px;display:inline-block}
.sw-row{display:grid;grid-template-columns:76px 1fr;gap:8px;align-items:center;padding:4px 0;border-top:1px solid var(--grid)}
.sw-lab{display:flex;flex-direction:column;color:var(--ink)}
.sw-lab small{color:var(--muted);font-size:11px}
.sw-bars{display:flex;flex-direction:column;gap:2px}
.sw-bar{display:flex;align-items:center;gap:6px;height:12px;cursor:default}
.sw-track{flex:1;position:relative;height:10px;background:linear-gradient(to right,transparent calc(50% - .5px),var(--grid) calc(50% - .5px),var(--grid) calc(50% + .5px),transparent calc(50% + .5px))}
.sw-fill{position:absolute;left:0;top:0;height:10px;border-radius:0 4px 4px 0;min-width:2px}
.sw-val{width:40px;color:var(--muted);font-variant-numeric:tabular-nums;font-size:11px;white-space:nowrap}
.sw-axis{display:grid;grid-template-columns:76px 1fr 40px;gap:8px;color:var(--muted);font-size:11px;margin-top:2px}
.sw-axis div{display:flex;justify-content:space-between}
.sw-foot{color:var(--muted);font-size:11px;margin-top:4px}
/* 휴대폰(640px 이하)에서는 후보 비교 표 대신 카드로 보여 준다 */
.sw-cards{display:none;flex-direction:column;gap:8px;margin:0 0 12px}
.sw-card{border:1px solid var(--grid);border-left:4px solid var(--c);border-radius:8px;padding:8px 10px;color:var(--ink)}
.sw-card-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.sw-card-name{font-weight:600}
.sw-card-name small{color:var(--muted);font-weight:400;margin-left:4px}
.sw-card-total{font-size:20px;font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap}
.sw-card-total small{font-size:11px;color:var(--muted);font-weight:400}
.sw-card-meta{display:flex;flex-wrap:wrap;gap:4px 12px;color:var(--muted);font-size:12px;margin-top:4px}
.sw-card-meta b{color:var(--ink);font-weight:600}
@media (max-width: 640px){
  .sw-cards{display:flex}
  .sw-summary-table{display:none !important}
}
"""


def _chart_summary(cmp_: dict) -> str:
    """막대그래프를 화면 낭독기로 읽을 수 있게 같은 내용을 문장으로 만든다(색이나 막대 길이 없이도 비교 가능)."""
    parts = ["후보별 6개 항목 점수 막대그래프(0~100, 50이 중앙)."]
    for c in cmp_["candidates"]:
        items = ", ".join(f"{cfg['label']} {it['score']:.1f}" + (f"({it['status']})" if it["status"] != "정상" else "")
                          for (key, cfg), it in zip(C.ITEMS.items(), c["items"]))
        parts.append(f"{c['compare_rank']}위 {c['area']['name']}: 총점 {c['total']}, {items}.")
    parts.append("같은 값은 항목별 점수 표 탭에도 있습니다.")
    return " ".join(parts)


def _chart_html(cmp_: dict) -> str:
    cands = cmp_["candidates"]
    css = (_CHART_CSS.replace("@@LIGHT@@", "".join(f"--s{i}:{c};" for i, c in enumerate(_SERIES_LIGHT)))
                     .replace("@@DARK@@", "".join(f"--s{i}:{c};" for i, c in enumerate(_SERIES_DARK))))
    esc = html.escape
    legend = "".join(
        f'<span class="sw-leg"><i style="background:var(--s{i})"></i>{c["compare_rank"]}. {esc(c["area"]["name"])}'
        f' <small style="color:var(--muted)">{esc(c["area"]["dong"])}</small></span>'
        for i, c in enumerate(cands))
    rows = []
    for j, (key, cfg) in enumerate(C.ITEMS.items()):
        bars = []
        for i, c in enumerate(cands):
            it = c["items"][j]
            flag = it["status"] != "정상"
            tip = esc(f"{c['area']['name']} · {cfg['label']} {it['score']:.1f}점" + (f" · {it['status']}" if flag else ""))
            bars.append(
                f'<div class="sw-bar" title="{tip}"><div class="sw-track"><span class="sw-fill" '
                f'style="width:{it["score"]:.1f}%;background:var(--s{i})"></span></div>'
                f'<span class="sw-val">{it["score"]:.1f}{"*" if flag else ""}</span></div>')
        rows.append(f'<div class="sw-row"><div class="sw-lab">{cfg["label"]}<small>가중치 {cfg["weight"]}</small></div>'
                    f'<div class="sw-bars">{"".join(bars)}</div></div>')
    cards = []
    for i, c in enumerate(cands):
        bc = c["budget_check"] or {}
        cards.append(
            f'<div class="sw-card" style="--c:var(--s{i})"><div class="sw-card-top">'
            f'<div class="sw-card-name">{c["compare_rank"]}. {esc(c["area"]["name"])}<small>{esc(c["area"]["dong"])}</small></div>'
            f'<div class="sw-card-total">{c["total"]}<small> 점</small></div></div>'
            f'<div class="sw-card-meta"><span>판정 <b>{esc(VERDICT_ICON.get(c["verdict"]["label"], c["verdict"]["label"]))}</b></span>'
            f'<span>구 내 <b>{c["rank"]["gu_rank"]}/{c["rank"]["gu_n"]}</b></span>'
            f'<span>임대료 <b>{esc(bc.get("status", "-"))}</b></span></div></div>')
    return (f"<style>{css}</style>"
            '<div class="sw-chart">'
            f'<div class="sw-cards" aria-label="후보 비교">{"".join(cards)}</div>'
            f'<div role="img" aria-label="{esc(_chart_summary(cmp_))}">'
            f'<div class="sw-legend">{legend}</div>{"".join(rows)}'
            '<div class="sw-axis"><span></span><div><span>0</span><span>50 (중앙)</span><span>100</span></div><span></span></div>'
            '<div class="sw-foot">* 데이터 없음(50점 처리) 또는 표본 적음. 막대에 마우스를 올리면 자세히 보입니다.</div></div></div>')


def _notice(cmp_: dict) -> str:
    lines = [f"ℹ️ {C.DISCLAIMER}"]
    lines += [f"⚠️ {w}" for w in cmp_.get("warnings", [])]
    if cmp_.get("skipped_shared_sales"):
        lines.append("ℹ️ 같은 추정매출을 공유해 후보에서 뺀 배후지: "
                     + ", ".join(f"{x['name']}({x['code']})" for x in cmp_["skipped_shared_sales"]))
    missing = sorted({f"{it['label']}" for c in cmp_["candidates"] for it in c["items"] if it["status"] == "데이터 없음"})
    small = sorted({f"{it['label']}" for c in cmp_["candidates"] for it in c["items"] if it["status"] == "표본 적음"})
    sample = sorted({f"{it['label']}" for c in cmp_["candidates"] for it in c["items"] if it["is_sample"]})
    if missing:
        lines.append(f"⚠️ 데이터 없음 → 중립 50점 처리: {', '.join(missing)}")
    if small:
        lines.append(f"⚠️ 표본 적음(점포 3곳 미만): {', '.join(small)}")
    if sample:
        lines.append(f"⚠️ 샘플 데이터 사용: {', '.join(sample)}")
    if any((c["budget_check"] or {}).get("area_is_assumed") for c in cmp_["candidates"]):
        lines.append("ℹ️ 예산 대비 임대료는 업종별 가정 면적으로 계산했고 점수에는 반영하지 않았습니다.")
    return "\n\n".join(lines)


ERROR_HINTS = {
    "UNSUPPORTED_REGION": f"지원 지역은 {', '.join(GU_CHOICES)}입니다. 왼쪽 '지역'에서 골라 주세요.",
    "UNSUPPORTED_INDUSTRY": f"지원 업종은 {', '.join(INDUSTRY_CHOICES)}입니다. 왼쪽 '업종'에서 골라 주세요.",
    "INVALID_INPUT": (f"예산은 {C.BUDGET_MIN_MANWON:,}~{C.BUDGET_MAX_MANWON:,}만원 사이 숫자로 넣고, "
                      "직접 비교는 2~3곳을 고르거나 비워 두세요. 면적은 10~1000㎡입니다."),
    "INSUFFICIENT_DATA": "이 조합은 비교할 수 있는 상권이 부족합니다. 다른 업종이나 지역을 골라 보세요.",
    "INTERNAL_ERROR": "잠시 후 다시 시도해 주세요. 계속되면 관리자에게 알려 주세요.",
}


def _error_notice(code: str, message: str) -> str:
    hint = ERROR_HINTS.get(code)
    return f"❌ {message}" + (f"\n\n👉 {hint}" if hint else "") + "\n\n예시 입력을 누르면 바로 결과를 볼 수 있습니다."


def run(gu, industry, budget, experience, area_codes, area_m2, use_llm):
    """분석(빠름)만 한다. AI 해석은 run_llm이 이어서 채운다.
    반환: notice, summary, scores, chart, report, llm, raw(화면 표시용), state(서버 보관용, 브라우저로 가지 않음)"""
    exp = None if experience in (None, "", EXP_CHOICES[0]) else experience
    codes = list(area_codes) if area_codes else None
    if codes and not (C.COMPARE_MIN <= len(codes) <= C.COMPARE_MAX):
        msg = f"직접 비교는 {C.COMPARE_MIN}~{C.COMPARE_MAX}곳을 고르세요. (비워 두면 자동으로 상위 3곳을 고릅니다)"
        return _error_notice("INVALID_INPUT", msg), None, None, "", "", "", None, None
    m2 = float(area_m2) if area_m2 else None
    r = core.create_report(gu, industry, budget, exp, codes, m2, use_llm=False)
    if not r["ok"]:
        return _error_notice(r["error"]["code"], r["error"]["message"]), None, None, "", "", "", r, None
    cmp_ = r["comparison"]
    llm_md = "⏳ _AI 해석을 생성하는 중입니다… (점수·순위는 이미 나와 있습니다)_" if use_llm else ""
    return (_notice(cmp_), _summary_df(cmp_), _score_styler(_score_df(cmp_)), _chart_html(cmp_),
            r["report_markdown"], llm_md, r, r)


def run_llm(state, use_llm, request: gr.Request = None):
    """분석 결과가 나온 뒤 AI 해석만 따로 채운다(느린 단계).
    state는 서버 쪽 gr.State에 보관된 분석 결과다. 브라우저가 보낸 값(raw JSON 등)은 LLM에 넘기지 않는다:
    공개된 이벤트를 직접 호출해 임의 문장으로 사용자 키를 쓰게 하는 것을 막기 위함.
    호출 한도는 서버 전체와 접속 세션별로 함께 센다(한 사람이 전체 한도를 다 쓰지 못하게)."""
    if not use_llm or not isinstance(state, dict) or not state.get("ok"):
        return ""
    session = getattr(request, "session_hash", None)
    info = llm.interpret(state["report_markdown"], state["comparison"], session=session)
    if not info["used"]:
        return f"⚠️ _AI 해석 없음: {info['status']}_"
    cached = " · 캐시" if info.get("cached") else ""
    return (f"### AI 해석 ({info.get('provider')} · {info.get('model')}{cached})\n\n{info['text']}\n\n"
            f"_리포트 수치만 근거로 생성했고, 리포트에 없는 숫자가 나오면 자동으로 버립니다. {info['notice']}_")


EXAMPLES = [  # scenarios.json의 S1·S2·S3·S6과 같은 입력
    ["마포구", "카페", 3000, "1년 미만"],
    ["강남구", "편의점", 8000, "1~3년"],
    ["성동구", "치킨", 4000, "없음"],
    ["성동구", "카페", 5000, EXP_CHOICES[0]],
]

AREA_HELP = ("**상권배후지란?** 서울시 상권분석서비스가 골목상권을 기준으로 나눈 생활권 단위입니다. "
             "이름은 그 지역의 대표 지점(역 출구·학교·주민센터 등)이고, 행정동을 함께 표시합니다.")


def run_example(gu, industry, budget, experience, use_llm):
    """예시 버튼: 직접 지정 상권과 면적은 비우고 분석한다. AI 해석 체크 상태는 그대로 따른다."""
    return run(gu, industry, budget, experience, [], None, use_llm)


def status_markdown() -> str:
    d = core.data_status()
    if not d["ok"]:
        return f"❌ {d['error']['message']}"
    L = ["## 데이터 현황 (읽기 전용)",
         f"- 가공 데이터 버전 {d['build_version']} · 점수 기준 {d['base_year']}년 · 성장성 {d['growth_from_year']}년 대비 · "
         f"안정성 {'~'.join(map(str, d['stability_years']))}년",
         f"- 임대료 최신 분기 {d['rent_latest_period']} · 상가정보 {d['shop_info_date']} · "
         f"점수 비교 집단: 서울 상권배후지 {d['area_count']}곳",
         "", "### 항목과 가중치",
         "| 항목 | 가중치 | 방향 | 지표 | 구분 |", "|---|---|---|---|---|"]
    for it in d["items"]:
        L.append(f"| {it['label']} | {it['weight']} | {it['direction']} | {it['desc']} | {it['data_type']} |")
    L += ["", "### 지원 범위별 데이터 커버리지",
          "| 지역 | 업종 | 배후지 | 매출 있음 | 성장성 계산 | 표본 적음 | 매출 공유 | 임대료 |",
          "|---|---|---|---|---|---|---|---|"]
    for c in d["coverage"]:
        rent = "있음" if c["rent_available"] else "없음(중립 50)"
        L.append(f"| {c['gu']} | {c['industry']} | {c['areas']} | {c['with_sales']} | {c['with_growth']} | "
                 f"{c['small_sample']} | {c['shared_sales']} | {rent} |")
    L += ["", "### 판정 기준·가정값"]
    L += [f"- {k}: {v}" for k, v in d["thresholds"].items()]
    for a in d["assumptions"]:
        v = a["value"]
        if isinstance(v, dict):
            v = ", ".join(f"{C.INDUSTRY_LABEL.get(k, k)} {x:g}" for k, x in v.items())
        L.append(f"- {a['name']}: {v} (점수 미반영)")
    L += ["", "가중치 민감도와 판정 기준의 근거는 저장소의 `docs/weights_analysis.md`에 있습니다."]
    L += ["", "### 원본 파일", "| 종류 | 인코딩 | 사용 행 | SHA-256 앞 12자리 |", "|---|---|---|---|"]
    for s in d["sources"]:
        rows = s["rows_used"] if s["rows_used"] is not None else "-"
        L.append(f"| {s['kind']} | {s['encoding']} | {rows} | `{s['sha256_12']}` |")
    L += ["", f"> {C.DISCLAIMER}"]
    return "\n".join(L)


def build() -> gr.Blocks:
    llm_ready = llm.is_configured()
    llm_label = "AI 해석 덧붙이기" + (f" ({llm.provider()} · {llm.model_name()})" if llm_ready
                                    else f" (꺼짐: {llm.config_problem()})")
    with gr.Blocks(title="상권 비교 에이전트", analytics_enabled=False) as demo:
        gr.Markdown("# 상권 비교 에이전트\n임대 계약 전에 후보 상권 2~3곳을 같은 기준으로 비교합니다. "
                    "모든 숫자는 공공데이터로 코드가 계산합니다.")
        # 결과 컴포넌트를 먼저 만들고(render=False) 아래에서 배치한다 → 예시 버튼을 입력 바로 아래에 둘 수 있다
        notice = gr.Markdown(render=False)
        summary = gr.Dataframe(label="후보 비교 (임대료 = 예산 대비 12개월 임대료 부담, 점수 미반영)",
                               interactive=False, render=False, elem_classes=["sw-summary-table"])
        chart = gr.HTML(render=False)
        scores = gr.Dataframe(label="항목별 점수 (0~100, 서울 같은 업종 내 백분위 · 파랑=높음, 주황=낮음)",
                              interactive=False, wrap=True, render=False)
        llm_out = gr.Markdown(render=False)
        report = gr.Markdown(render=False)
        raw = gr.JSON(render=False)
        result_state = gr.State(None)  # 서버 보관: AI 해석은 이 값으로만 만든다
        outputs = [notice, summary, scores, chart, report, llm_out, raw, result_state]

        with gr.Tab("분석"):
            with gr.Row():
                with gr.Column(scale=1, min_width=300):
                    gu = gr.Dropdown(GU_CHOICES, value=GU_CHOICES[1], label="지역 (서울)")
                    industry = gr.Radio(INDUSTRY_CHOICES, value="카페", label="업종")
                    budget = gr.Number(value=5000, label="예산 (만원)", minimum=C.BUDGET_MIN_MANWON,
                                       maximum=C.BUDGET_MAX_MANWON, precision=0)
                    experience = gr.Dropdown(EXP_CHOICES, value=EXP_CHOICES[0], label="창업·업종 경험 (선택)")
                    with gr.Accordion("고급 설정 (선택)", open=False):
                        areas = gr.Dropdown([], multiselect=True, max_choices=C.COMPARE_MAX,
                                            label="직접 비교할 상권배후지 (2~3곳, 비워 두면 자동 선정)")
                        area_m2 = gr.Number(value=None, label="예상 매장 면적 (㎡, 10~1000, 비워 두면 업종별 가정값)",
                                            minimum=C.AREA_M2_MIN, maximum=C.AREA_M2_MAX)
                        use_llm = gr.Checkbox(value=False, interactive=llm_ready, label=llm_label)
                    go = gr.Button("분석하기", variant="primary")
                    # 예시는 입력만 채우고, 분석과 AI 해석은 "분석하기"와 같은 순서로 이어서 실행한다
                    examples = gr.Examples(EXAMPLES, inputs=[gu, industry, budget, experience],
                                           cache_examples=False, label="예시 입력 (누르면 바로 분석)")
                    gr.Markdown(f"지원 범위: {', '.join(GU_CHOICES)} × {', '.join(INDUSTRY_CHOICES)}\n\n"
                                "데이터: 서울시 상권분석서비스(2025년), 한국부동산원 소규모 상가 임대료\n\n" + AREA_HELP)
                with gr.Column(scale=2):
                    notice.render()
                    summary.render()
                    chart.render()
                    llm_out.render()
                    with gr.Tab("리포트"):
                        report.render()
                    with gr.Tab("항목별 점수 표"):
                        scores.render()
                    with gr.Tab("원본 결과(JSON)"):
                        raw.render()
        with gr.Tab("데이터 현황"):
            gr.Markdown(status_markdown())
        gr.Markdown(f"<small>{C.USAGE_NOTICE}</small>")

        # 화면 전용 이벤트는 API로 열지 않는다(외부 연동은 MCP 서버로만)
        for comp in (gu, industry):
            comp.change(area_choices, [gu, industry], areas, api_visibility="private")
        demo.load(area_choices, [gu, industry], areas, api_visibility="private")
        go.click(run, [gu, industry, budget, experience, areas, area_m2, use_llm], outputs,
                 api_visibility="private", concurrency_limit=C.APP_ANALYZE_CONCURRENCY, concurrency_id="analyze") \
            .then(run_llm, [result_state, use_llm], llm_out, api_visibility="private",
                  concurrency_limit=C.APP_LLM_CONCURRENCY, concurrency_id="llm")
        examples.load_input_event             .then(run_example, [gu, industry, budget, experience, use_llm], outputs, api_visibility="private",
                  concurrency_limit=C.APP_ANALYZE_CONCURRENCY, concurrency_id="analyze")             .then(run_llm, [result_state, use_llm], llm_out, api_visibility="private",
                  concurrency_limit=C.APP_LLM_CONCURRENCY, concurrency_id="llm")
    # 대기열 길이 제한: 요청이 몰려도 무한정 쌓이지 않고 "대기열이 가득 참"으로 거절한다.
    # 따로 지정하지 않은 이벤트(예시 버튼, 상권 목록 갱신)는 기본 동시 처리 수를 따른다
    demo.queue(max_size=C.APP_QUEUE_MAX_SIZE, default_concurrency_limit=C.APP_ANALYZE_CONCURRENCY)
    return demo


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    for noisy in ("httpx", "httpx2"):  # 내부 HTTP 요청 로그는 경고 이상만
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        core.validate_data()
    except core.DataError as e:
        raise SystemExit(f"[데이터 오류] {e}")
    build().launch(server_name=os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1"),
                   server_port=C.port_setting("GRADIO_SERVER_PORT", 7860))
