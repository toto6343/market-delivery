"""Gradio 화면. 계산은 모두 core가 하고, 이 파일은 입력을 받고 결과를 보여 주기만 한다.

실행: uv run python app.py   → http://127.0.0.1:7860
"""
from __future__ import annotations

import base64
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

# ── 테마: "물류 네이비" (짙은 네이비 머리말 + 신호 주황 강조, IBM Plex Sans KR) ──────────────
# 색 대비: 흰 글자 on #C2410C ≈ 5.2:1, 본문 #14213D on #F4F6F9 ≈ 15:1 (모두 4.5:1 이상)
NAVY, ORANGE, ORANGE_HOVER = "#10264A", "#C2410C", "#9A3412"
THEME = gr.themes.Base(
    primary_hue=gr.themes.colors.orange, neutral_hue=gr.themes.colors.slate,
    font=[gr.themes.GoogleFont("IBM Plex Sans KR"), "Apple SD Gothic Neo", "Malgun Gothic", "ui-sans-serif", "sans-serif"],
    radius_size=gr.themes.sizes.radius_md,
).set(
    body_background_fill="#F4F6F9", body_background_fill_dark="#0E1116",
    body_text_color="#14213D", block_border_color="#DDE3EA",
    button_primary_background_fill=ORANGE, button_primary_background_fill_hover=ORANGE_HOVER,
    button_primary_text_color="#FFFFFF", button_primary_border_color=ORANGE,
    button_primary_background_fill_dark="#E8590C", button_primary_background_fill_hover_dark=ORANGE,
    button_primary_text_color_dark="#FFFFFF",
    color_accent=ORANGE, color_accent_soft="#FFEDD5", link_text_color=ORANGE,
)
APP_CSS = """
.sw-header{background:#10264A;border-radius:12px;padding:18px 24px;display:flex;flex-wrap:wrap;align-items:center;
  justify-content:space-between;gap:12px}
.sw-brand{display:flex;align-items:center;gap:14px}
.sw-logo{width:52px;height:52px;border-radius:12px;background:#FFFFFF;display:flex;align-items:center;justify-content:center;flex:0 0 auto}
.sw-logo img{width:44px;height:44px;display:block}
.sw-header h1{margin:0;font-size:24px;font-weight:700;color:#fff;letter-spacing:-0.02em;line-height:1.2}
.sw-tagline{font-size:13px;color:#B9C6D8;margin-top:2px}
.sw-team{font-size:13px;color:#B9C6D8}
.sw-chips{display:flex !important;flex-wrap:wrap;gap:8px}
.sw-chips button{flex:0 0 auto !important;min-width:0 !important;border-radius:999px !important;font-size:13px !important}
.sw-ex-label p{font-size:12px;font-weight:600;color:var(--body-text-color-subdued);margin:0}
"""
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
LOGO_MARK = os.path.join(ASSETS, "logo_mark.png")   # 로고(assets/logo.webp)에서 핀 표시만 잘라 배경을 투명하게 한 것
FAVICON = os.path.join(ASSETS, "favicon.png")


def _logo_img() -> str:
    """머리말 로고. 파일을 페이지에 넣어(data URI) 별도 정적 경로 설정 없이 보인다. 파일이 없으면 핀 아이콘."""
    try:
        with open(LOGO_MARK, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return f'<img src="data:image/png;base64,{b64}" alt="상권배송 로고">'
    except OSError:
        return ('<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#10264A" stroke-width="2" '
                'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                '<path d="M12 21s-6-5.3-6-10a6 6 0 0 1 12 0c0 4.7-6 10-6 10z"/><circle cx="12" cy="11" r="2.2"/></svg>')


HEADER_HTML = (
    f'<header class="sw-header"><div class="sw-brand"><div class="sw-logo">{_logo_img()}</div>'
    f'<div><h1>{C.AGENT_NAME}</h1><div class="sw-tagline">{C.AGENT_TAGLINE} · 임대 계약 전에 후보 상권 2~3곳을 같은 기준으로 '
    '비교합니다. 모든 숫자는 공공데이터로 코드가 계산합니다.</div></div></div>'
    f'<div class="sw-team">{C.TEAM_NAME}</div></header>')


def launch_kwargs() -> dict:
    """테마와 화면 스타일(Gradio 6에서는 launch()에서 지정)."""
    kw = {"theme": THEME, "css": APP_CSS}
    if os.path.exists(FAVICON):
        kw["favicon_path"] = FAVICON
    return kw


GU_CHOICES = list(C.SUPPORTED_GU)
INDUSTRY_CHOICES = list(C.INDUSTRY_LABEL.values())
EXP_CHOICES = ["(선택 안 함)", *C.EXPERIENCE_LEVELS]
VERDICT_ICON = {"추천": "✅ 추천", "조건부": "🟡 조건부", "비추천": "⛔ 비추천", "판단 보류": "⚪ 판단 보류"}


def area_choices(gu: str, industry: str):
    r = core.search_regions(gu, industry)
    if not r["ok"]:
        return gr.update(choices=[], value=[])
    ch = [(f"{a['name']} · {a['dong']} ({a['code']})" + ("" if a["has_sales_data"] else " · 매출 데이터 없음"), a["code"])
          for a in r["areas"]]
    return gr.update(choices=ch, value=[])


def _change_label(c: dict) -> str:
    """상권 변화 등급(참고 지표, 행정동 단위). 없으면 '-'."""
    ch = (c.get("context") or {}).get("change")
    return f"{ch['name']}({ch['code']})" if ch else "-"


def _summary_df(cmp_: dict) -> pd.DataFrame:
    rows = []
    for c in cmp_["candidates"]:
        bc = c["budget_check"] or {}
        # 짧은 열만 둔다(휴대폰에서는 이 표 대신 후보 카드를 보여 준다). 행정동은 막대그래프 범례와 리포트에 있다
        rows.append({
            "순위": c["compare_rank"], "상권배후지": c["area"]["name"],
            "총점": c["total"], "판정": VERDICT_ICON.get(c["verdict"]["label"], c["verdict"]["label"]),
            "구 내": f"{c['rank']['gu_rank']}/{c['rank']['gu_n']}",
            "임대료": bc.get("status", "-"),
            "상권 변화(참고)": _change_label(c),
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
_VERDICT_CLASS = {"추천": "good", "조건부": "mid", "비추천": "bad", "판단 보류": "hold"}
_SERIES_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a"]
_SERIES_DARK = ["#3987e5", "#d95926", "#199e70"]

_CHART_CSS = """
.sw-chart{@@LIGHT@@--ink:#14213D;--muted:#556070;--grid:#DDE3EA;--card:#FFFFFF;--chip:#EEF2F7;
  --good:#166534;--goodbg:#DCFCE7;--mid:#854D0E;--midbg:#FEF3C7;--bad:#991B1B;--badbg:#FEE2E2;--hold:#374151;--holdbg:#E5E7EB;
  font-size:13px;color:var(--ink)}
.dark .sw-chart{@@DARK@@--ink:#E6EDF3;--muted:#9AA6B4;--grid:#2A313B;--card:#161B22;--chip:#1F2630;
  --good:#86EFAC;--goodbg:#14361F;--mid:#FCD34D;--midbg:#3A2E0B;--bad:#FCA5A5;--badbg:#3B1515;--hold:#D1D5DB;--holdbg:#2A313B}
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
.sw-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:0 0 16px}
.sw-card{background:var(--card);border:1px solid var(--grid);border-top:4px solid var(--c);border-radius:10px;padding:14px 16px;
  color:var(--ink);display:flex;flex-direction:column;gap:10px}
.sw-card-top{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.sw-card-sub{font-size:12px;color:var(--muted)}
.sw-card-name{font-size:16px;font-weight:700;line-height:1.3}
.sw-card-total{font-size:28px;font-weight:700;line-height:1;font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
.sw-card-total small{display:block;font-size:11px;color:var(--muted);font-weight:400;margin-top:2px}
.sw-badges{display:flex;flex-wrap:wrap;gap:6px;font-size:12px}
.sw-badge{padding:3px 10px;border-radius:999px;background:var(--chip);color:var(--ink)}
.sw-v{font-weight:700}
.sw-v-good{background:var(--goodbg);color:var(--good)}.sw-v-mid{background:var(--midbg);color:var(--mid)}
.sw-v-bad{background:var(--badbg);color:var(--bad)}.sw-v-hold{background:var(--holdbg);color:var(--hold)}
.sw-card-ctx{font-size:12px;color:var(--muted);border-top:1px solid var(--grid);padding-top:8px}
.sw-card-ctx b{color:var(--ink);font-weight:600}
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
        v = c["verdict"]["label"]
        ctx = c.get("context") or {}
        extra = []
        if (ctx.get("facilities") or {}).get("total") is not None:
            extra.append(f'집객시설 {ctx["facilities"]["total"]}곳')
        if ctx.get("apartment"):
            extra.append(f'아파트 시가 약 {ctx["apartment"]["avg_price_won"] / 1e8:.1f}억')
        cards.append(
            f'<article class="sw-card" style="--c:var(--s{i})"><div class="sw-card-top">'
            f'<div><div class="sw-card-sub">{c["compare_rank"]}위 · {esc(c["area"]["dong"])}</div>'
            f'<div class="sw-card-name">{esc(c["area"]["name"])}</div></div>'
            f'<div class="sw-card-total">{c["total"]}<small>총점</small></div></div>'
            f'<div class="sw-badges"><span class="sw-badge sw-v sw-v-{_VERDICT_CLASS.get(v, "hold")}">{esc(v)}</span>'
            f'<span class="sw-badge">구 내 {c["rank"]["gu_rank"]}/{c["rank"]["gu_n"]}</span>'
            f'<span class="sw-badge">임대료 {esc(bc.get("status", "-"))}</span></div>'
            f'<div class="sw-card-ctx">상권 변화(참고) <b>{esc(_change_label(c))}</b>'
            + "".join(f" · {esc(x)}" for x in extra) + '</div></article>')
    return (f"<style>{css}</style>"
            '<div class="sw-chart">'
            f'<div class="sw-cards" aria-label="후보 비교">{"".join(cards)}</div>'
            f'<div role="img" aria-label="{esc(_chart_summary(cmp_))}">'
            f'<div class="sw-legend">{legend}</div>{"".join(rows)}'
            '<div class="sw-axis"><span></span><div><span>0</span><span>50 (중앙)</span><span>100</span></div><span></span></div>'
            '<div class="sw-foot">* 데이터 없음(50점 처리) 또는 표본 적음. 막대에 마우스를 올리면 자세히 보입니다.</div></div></div>')


def _steps_line(cmp_: dict, use_llm: bool) -> str:
    """에이전트가 거친 처리 단계를 한 줄로 보여 준다(작동 방식 탭의 그림과 같은 순서)."""
    cands = cmp_["candidates"]
    seoul_n = cands[0]["rank"]["seoul_n"] if cands else 0
    how = "직접 지정" if cmp_.get("selection") == "사용자 지정" else "구 안 총점 상위 자동 선정"
    ai = "AI 해석 생성 중(아래)" if use_llm else "AI 해석 꺼짐"
    return (f"🧭 **처리 단계:** ✓ 입력 확인 → ✓ 점수 계산(서울 {seoul_n:,}곳 중 상대 순위) → "
            f"✓ 후보 {len(cands)}곳({how}) → ✓ 판정·위험 메모 → ✓ 리포트 → {ai}")


def _notice(cmp_: dict, use_llm: bool = False) -> str:
    lines = [_steps_line(cmp_, use_llm), f"ℹ️ {C.DISCLAIMER}"]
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
    "UNSUPPORTED_REGION": f"지원 지역은 {C.SUPPORTED_REGION_LABEL}입니다. 왼쪽 '지역'에서 골라 주세요.",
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
    return (_notice(cmp_, bool(use_llm)), _summary_df(cmp_), _score_styler(_score_df(cmp_)), _chart_html(cmp_),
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
        return f"⚠️ _{info.get('user_message') or llm.user_message(info['status'])}_"
    cached = " · 캐시" if info.get("cached") else ""
    return (f"### AI 해석 ({info.get('provider')} · {info.get('model')}{cached})\n\n{info['text']}\n\n"
            f"_리포트 수치만 근거로 생성했고, 리포트에 없는 숫자가 나오면 자동으로 버립니다. {info['notice']}_")


EXAMPLES = [  # scenarios.json의 S1·S2·S3·S7·S9와 같은 입력 (지역 확대: 도봉구, 업종 확대: 한식)
    ["마포구", "카페", 3000, "1년 미만"],
    ["강남구", "편의점", 8000, "1~3년"],
    ["성동구", "치킨", 4000, "없음"],
    ["도봉구", "카페", 5000, EXP_CHOICES[0]],
    ["마포구", "한식", 6000, "없음"],
]

AREA_HELP = ("**상권배후지란?** 서울시 상권분석서비스가 골목상권을 기준으로 나눈 생활권 단위입니다. "
             "이름은 그 지역의 대표 지점(역 출구·학교·주민센터 등)이고, 행정동을 함께 표시합니다.")


def _example_label(ex: list) -> str:
    gu, ind, budget, _ = ex
    return f"{gu} · {ind} · {budget:,}만"


def run_example(gu, industry, budget, experience, use_llm):
    """예시 버튼: 직접 지정 상권과 면적은 비우고 분석한다. AI 해석 체크 상태는 그대로 따른다."""
    return run(gu, industry, budget, experience, [], None, use_llm)


_HOW_CSS = """
.sw-how{--ink:#14213D;--muted:#556070;--line:#DDE3EA;--box:#FFFFFF;--code:#2a78d6;--ai:#7a5af5;
  color:var(--ink);font-size:14px;line-height:1.55;max-width:980px}
.dark .sw-how{--ink:#E6EDF3;--muted:#9AA6B4;--line:#2A313B;--box:#161B22;--code:#6ea8f0;--ai:#a993ff}
.sw-how h3{margin:18px 0 8px;font-size:16px;color:var(--ink)}
.sw-how p{margin:4px 0 10px;color:var(--ink)}
.sw-how small{color:var(--muted)}
.sw-flow{display:flex;align-items:stretch;gap:6px;flex-wrap:nowrap;margin:8px 0 4px}
.sw-step{flex:1 1 0;min-width:0;background:var(--box);border:1px solid var(--line);border-top:3px solid var(--code);
  border-radius:8px;padding:10px 10px 8px}
.sw-step.ai{border-top-color:var(--ai);border-style:dashed;border-top-style:solid}
.sw-step b{display:block;font-size:14px;margin-bottom:2px;color:var(--ink)}
.sw-step span{display:block;font-size:12.5px;color:var(--muted)}
.sw-arrow{align-self:center;color:var(--muted);font-size:18px;flex:0 0 auto}
.sw-key{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--muted);margin:2px 0 6px}
.sw-key i{display:inline-block;width:14px;height:3px;vertical-align:middle;margin-right:6px}
.sw-roles{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.sw-role{border:1px solid var(--line);border-radius:8px;padding:10px 12px;background:var(--box)}
.sw-role ul{margin:4px 0 0;padding-left:18px}
.sw-role li{margin:2px 0;color:var(--ink)}
@media (max-width:640px){
  .sw-flow{flex-direction:column}
  .sw-arrow{transform:rotate(90deg);align-self:center;line-height:1}
  .sw-roles{grid-template-columns:1fr}
}
"""

_HOW_STEPS = [
    ("1. 입력 확인", "지역·업종·예산이 지원 범위인지 확인", False),
    ("2. 점수 계산", "서울 전체 같은 업종 배후지 안에서 6개 항목 상대 순위", False),
    ("3. 후보 선정", "구 안 총점 상위 2~3곳 (또는 직접 지정)", False),
    ("4. 판정·점검", "추천·조건부·비추천, 예산 대비 임대료, 위험 메모", False),
    ("5. 리포트", "근거 수치, 상권 환경 참고 지표, 계약 전 확인 목록", False),
    ("6. AI 해석 (선택)", "리포트를 쉬운 말로 풀이, 없는 숫자는 자동 폐기", True),
]


def _how_it_works_html() -> str:
    """'작동 방식' 탭: 이용자에게 결과가 어떻게 만들어지는지 짧게 보여 준다(자세한 설계는 docs/ARCHITECTURE.md)."""
    steps = []
    for i, (title, desc, is_ai) in enumerate(_HOW_STEPS):
        if i:
            steps.append('<div class="sw-arrow" aria-hidden="true">→</div>')
        steps.append(f'<div class="sw-step{" ai" if is_ai else ""}" role="listitem"><b>{html.escape(title)}</b>'
                     f'<span>{html.escape(desc)}</span></div>')
    weights = ", ".join(f"{v['label']} {v['weight']}" for v in C.ITEMS.values())
    flow_label = "처리 순서: " + " → ".join(t for t, _, _ in _HOW_STEPS)
    return (f"<style>{_HOW_CSS}</style><div class=\"sw-how\">"
            "<h3>결과는 이렇게 만들어집니다</h3>"
            "<p>모든 숫자는 미리 가공해 둔 공공데이터로 코드가 계산합니다. 같은 입력이면 언제나 같은 점수·순위·판정이 나옵니다.</p>"
            f'<div class="sw-flow" role="list" aria-label="{html.escape(flow_label)}">{"".join(steps)}</div>'
            '<div class="sw-key"><span><i style="background:var(--code)"></i>코드가 계산 (항상 같은 결과)</span>'
            '<span><i style="background:var(--ai)"></i>AI가 문장으로 풀이 (선택, 기본 꺼짐)</span></div>'
            "<h3>코드와 AI의 역할</h3><div class=\"sw-roles\">"
            '<div class="sw-role"><b>코드가 하는 일</b><ul>'
            f"<li>6개 항목 점수 (가중치: {html.escape(weights)})</li>"
            f"<li>판정: {C.VERDICT_RECOMMEND:g}점 이상 추천, {C.VERDICT_CONDITIONAL:g}점 미만 비추천</li>"
            "<li>예산 대비 임대료, 위험 메모, 계약 전 확인 목록</li>"
            "<li>데이터가 없거나 표본이 적으면 그 사실을 표시</li>"
            "<li>상권 환경 참고 지표(상권 변화, 집객시설, 아파트, 공실률)는 점수에 넣지 않고 리포트에 따로 표시</li></ul></div>"
            '<div class="sw-role"><b>AI가 하는 일 / 하지 않는 일</b><ul>'
            "<li>하는 일: 완성된 리포트를 3~5문장으로 풀어 씀</li>"
            "<li>하지 않는 일: 점수·순위·판정을 바꾸거나 새 숫자를 만듦</li>"
            "<li>리포트에 없는 숫자를 쓰면 그 해석은 자동으로 버림</li>"
            "<li>AI가 꺼져 있거나 실패해도 결과는 그대로 나옴</li></ul></div></div>"
            "<h3>같은 기능을 다른 에이전트에서도</h3>"
            "<p>이 화면과 같은 계산을 MCP 도구 5개(search_regions, analyze_region, compare_regions, get_risk_notes, "
            "create_report)로도 제공합니다. 화면과 MCP는 같은 core 함수를 불러 결과가 같습니다.</p>"
            "<small>데이터: 서울시 상권분석서비스(2025년), 한국부동산원 소규모 상가 임대료, 소상공인 상가정보. "
            "기준 연도·커버리지·원본 해시는 '데이터 현황' 탭에 있습니다.</small></div>")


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
    labels = list(C.INDUSTRY_LABEL.values())
    L += ["", f"### 지역별 데이터 커버리지 ({C.SUPPORTED_REGION_LABEL})",
          "칸의 값은 업종별 **매출 데이터가 있는 배후지 수**입니다(성장성 계산 가능 수는 원본 결과 JSON의 coverage에 있음). "
          "임대료가 없는 구는 비용 항목을 중립 50점과 '데이터 없음'으로 표시합니다.",
          "", "| 지역 | 배후지 | " + " | ".join(labels) + " | 임대료 |", "|---" * (len(labels) + 3) + "|"]
    by_gu: dict[str, dict] = {}
    for c in d["coverage"]:
        by_gu.setdefault(c["gu"], {"areas": c["areas"], "rent": c["rent_available"]})[c["industry"]] = c
    for gu, g in by_gu.items():
        cells = " | ".join(str(g[x]["with_sales"]) for x in labels)
        L.append(f"| {gu} | {g['areas']} | {cells} | {'있음' if g['rent'] else '없음(중립 50)'} |")
    q = core.data.meta().get("context_quarter")
    if q:
        L += ["", "### 참고 지표 (점수 미반영)",
              f"리포트의 '상권 환경' 표에 {q // 10}년 {q % 10}분기 기준으로 보여 줍니다(연 1회 갱신).",
              "- 상권변화지표(행정동 단위): 운영·폐업 점포의 평균 영업 기간과 등급(다이나믹·상권확장·상권축소·정체)",
              "- 집객시설(상권배후지 단위): 집객시설 수, 지하철역·버스정거장, 학교 등",
              "- 아파트(상권배후지 단위): 세대 수, 평균 시가. 2곳은 데이터 없음",
              "- 소규모 상가 공실률(한국부동산원, 자치구 평균, 2025년 4개 분기 평균). 도봉구는 조사 상권이 없어 데이터 없음"]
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
    with gr.Blocks(title=f"{C.AGENT_NAME} · {C.AGENT_TAGLINE}", analytics_enabled=False) as demo:
        gr.HTML(HEADER_HTML)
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
                    gu = gr.Dropdown(GU_CHOICES, value=C.DEFAULT_GU, label="지역 (서울 25개 구)")
                    industry = gr.Dropdown(INDUSTRY_CHOICES, value="카페", label=f"업종 ({len(INDUSTRY_CHOICES)}개)")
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
                    # 예시 버튼: 입력을 채운 뒤 "분석하기"와 같은 순서(분석 → AI 해석)로 이어서 실행한다
                    gr.Markdown("예시 입력 (누르면 바로 분석)", elem_classes=["sw-ex-label"])
                    with gr.Row(elem_classes=["sw-chips"]):
                        ex_buttons = [gr.Button(_example_label(ex), size="sm", variant="secondary") for ex in EXAMPLES]
                    gr.Markdown(f"지원 범위: {C.SUPPORTED_REGION_LABEL} × {', '.join(INDUSTRY_CHOICES)}\n\n"
                                "데이터: 서울시 상권분석서비스(2025년), 한국부동산원 소규모 상가 임대료. "
                                "참고 지표(점수 미반영): 상권변화지표·집객시설·아파트·소규모 상가 공실률\n\n" + AREA_HELP)
                with gr.Column(scale=2):
                    notice.render()
                    chart.render()
                    llm_out.render()
                    with gr.Tab("리포트"):
                        report.render()
                    with gr.Tab("후보 비교 표"):
                        summary.render()
                    with gr.Tab("항목별 점수 표"):
                        scores.render()
                    with gr.Tab("원본 결과(JSON)"):
                        raw.render()
        with gr.Tab("작동 방식"):
            gr.HTML(_how_it_works_html())
        with gr.Tab("데이터 현황"):
            gr.Markdown(status_markdown())
        gr.Markdown(f"<small>{C.USAGE_NOTICE}<br>{C.AGENT_NAME} · {C.TEAM_NAME}</small>")

        # 화면 전용 이벤트는 API로 열지 않는다(외부 연동은 MCP 서버로만)
        for comp in (gu, industry):
            comp.change(area_choices, [gu, industry], areas, api_visibility="private")
        demo.load(area_choices, [gu, industry], areas, api_visibility="private")
        go.click(run, [gu, industry, budget, experience, areas, area_m2, use_llm], outputs,
                 api_visibility="private", concurrency_limit=C.APP_ANALYZE_CONCURRENCY, concurrency_id="analyze") \
            .then(run_llm, [result_state, use_llm], llm_out, api_visibility="private",
                  concurrency_limit=C.APP_LLM_CONCURRENCY, concurrency_id="llm")
        for btn, ex in zip(ex_buttons, EXAMPLES):
            btn.click(lambda ex=ex: tuple(ex), None, [gu, industry, budget, experience], api_visibility="private")                 .then(run_example, [gu, industry, budget, experience, use_llm], outputs, api_visibility="private",
                      concurrency_limit=C.APP_ANALYZE_CONCURRENCY, concurrency_id="analyze")                 .then(run_llm, [result_state, use_llm], llm_out, api_visibility="private",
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
    host, port = C.app_bind()
    build().launch(server_name=host, server_port=port, **launch_kwargs())
