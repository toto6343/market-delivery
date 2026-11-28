"""Gradio 화면. 계산은 모두 core가 하고, 이 파일은 입력을 받고 결과를 보여 주기만 한다.

실행: uv run python app.py   → http://127.0.0.1:7860
"""
from __future__ import annotations

import os

import gradio as gr
import pandas as pd

import core
from core import config as C
from core import llm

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
        rows.append({
            "순위": c["compare_rank"], "상권배후지": c["area"]["name"], "행정동": c["area"]["dong"],
            "총점": c["total"], "판정": VERDICT_ICON.get(c["verdict"]["label"], c["verdict"]["label"]),
            "구 내 순위": f"{c['rank']['gu_rank']}/{c['rank']['gu_n']}",
            "예산 대비 임대료": bc.get("status", "-"),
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


def _notice(cmp_: dict) -> str:
    lines = [f"ℹ️ {C.DISCLAIMER}"]
    lines += [f"⚠️ {w}" for w in cmp_.get("warnings", [])]
    if cmp_.get("skipped_shared_sales"):
        lines.append(f"ℹ️ 같은 추정매출을 공유해 후보에서 뺀 배후지: {', '.join(map(str, cmp_['skipped_shared_sales']))}")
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


def run(gu, industry, budget, experience, area_codes, area_m2, use_llm):
    exp = None if experience in (None, "", EXP_CHOICES[0]) else experience
    codes = list(area_codes) if area_codes else None
    if codes and not (C.COMPARE_MIN <= len(codes) <= C.COMPARE_MAX):
        msg = f"직접 비교는 {C.COMPARE_MIN}~{C.COMPARE_MAX}곳을 고르세요. (비워 두면 자동으로 상위 3곳을 고릅니다)"
        return f"❌ {msg}", None, None, "", "", None
    m2 = float(area_m2) if area_m2 else None
    r = core.create_report(gu, industry, budget, exp, codes, m2, use_llm=bool(use_llm))
    if not r["ok"]:
        return f"❌ {r['error']['message']}", None, None, "", "", r
    cmp_ = r["comparison"]
    llm_md = ""
    if use_llm:
        info = r["llm"]
        llm_md = (f"### AI 해석 ({info.get('model')})\n\n{info['text']}\n\n"
                  "_리포트 수치만 근거로 생성했고, 리포트에 없는 숫자가 나오면 자동으로 버립니다._"
                  if info["used"] else f"_AI 해석 없음: {info['status']}_")
    return (_notice(cmp_), _summary_df(cmp_), _score_df(cmp_), r["report_markdown"], llm_md, r)


def build() -> gr.Blocks:
    llm_ready = llm.is_configured()
    with gr.Blocks(title="상권 비교 에이전트") as demo:
        gr.Markdown("# 상권 비교 에이전트\n임대 계약 전에 후보 상권 2~3곳을 같은 기준으로 비교합니다. "
                    "모든 숫자는 공공데이터로 코드가 계산합니다.")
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
                    area_m2 = gr.Number(value=None, label="예상 매장 면적 (㎡, 비워 두면 업종별 가정값)")
                    use_llm = gr.Checkbox(value=False, interactive=llm_ready,
                                          label="AI 해석 덧붙이기" + ("" if llm_ready else " (LLM_API_KEY 미설정)"))
                go = gr.Button("분석하기", variant="primary")
                gr.Markdown(f"지원 범위: {', '.join(GU_CHOICES)} × {', '.join(INDUSTRY_CHOICES)}\n\n"
                            "데이터: 서울시 상권분석서비스(2025년), 한국부동산원 집합상가 임대료")
            with gr.Column(scale=2):
                notice = gr.Markdown()
                summary = gr.Dataframe(label="후보 비교", interactive=False, wrap=True)
                scores = gr.Dataframe(label="항목별 점수 (0~100, 서울 같은 업종 내 백분위)", interactive=False, wrap=True)
                llm_out = gr.Markdown()
                with gr.Tab("리포트"):
                    report = gr.Markdown()
                with gr.Tab("원본 결과(JSON)"):
                    raw = gr.JSON()

        for comp in (gu, industry):
            comp.change(area_choices, [gu, industry], areas)
        demo.load(area_choices, [gu, industry], areas)
        go.click(run, [gu, industry, budget, experience, areas, area_m2, use_llm],
                 [notice, summary, scores, report, llm_out, raw])
    return demo


if __name__ == "__main__":
    build().launch(server_name=os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1"),
                   server_port=int(os.environ.get("GRADIO_SERVER_PORT", "7860")))
