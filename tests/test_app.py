"""Gradio 층 검사: 화면 함수가 core 결과를 그대로 보여 주는지 (서버는 띄우지 않음)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import app
import core
from core import llm


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    monkeypatch.setattr(llm, "_load_dotenv", lambda: None)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_ENABLED", raising=False)


def test_build_blocks():
    assert app.build() is not None


def test_run_success_matches_core():
    notice, summary, scores, chart, report, llm_md, raw, state = app.run("성동구", "치킨", 4000, "없음", [], None, False)
    direct = core.create_report("성동구", "치킨", 4000, "없음", use_llm=False)
    assert report == direct["report_markdown"]
    assert list(summary["총점"]) == [c["total"] for c in direct["comparison"]["candidates"]]
    assert "성공 확률이 아니라" in notice
    assert len(scores.data) == 6 and llm_md == ""
    for c in direct["comparison"]["candidates"]:      # 막대그래프에 후보 이름과 점수가 모두 있다
        assert c["area"]["name"] in chart
        for it in c["items"]:
            assert f"{it['score']:.1f}" in chart


def test_score_cell_colors():
    assert "#b7d3f6" in app._cell_style("85.0")          # 높음 → 파랑
    assert app._cell_style("50.0") == ""                 # 중앙 → 색 없음
    assert "#f6c3a8" in app._cell_style("12.3 ※표본 적음")  # 낮음 → 주황
    assert app._cell_style("항목") == ""


def test_run_shows_llm_placeholder_then_llm_step_reports_status():
    *_, llm_md, raw, state = app.run("마포구", "카페", 5000, None, [], None, True)
    assert llm_md.startswith("⏳") and state is raw     # 화면 표시용과 서버 보관용은 같은 결과
    assert "AI 해석 없음" in app.run_llm(state, True)    # 키가 없으니 상태만 보여 준다
    assert app.run_llm(state, False) == ""


def test_run_rejects_single_area():
    notice, *_ = app.run("마포구", "카페", 5000, None, [3110579], None, False)
    assert notice.startswith("❌")


def test_run_unsupported_message():
    notice, summary, *_ = app.run("송파구", "카페", 5000, None, [], None, False)
    assert notice.startswith("❌") and summary is None
    assert "👉 지원 지역은 성동구, 마포구, 강남구" in notice


def test_run_empty_budget_gives_fix_hint():
    notice, summary, *_ = app.run("마포구", "카페", None, None, [], None, False)
    assert notice.startswith("❌") and "👉 예산은" in notice and summary is None


def test_summary_table_is_compact_for_mobile():
    _, summary, *_ = app.run("마포구", "카페", 5000, None, [], None, False)
    assert list(summary.columns) == ["순위", "상권배후지", "총점", "판정", "구 내", "임대료"]


def test_examples_match_scenarios():
    sc = {(s["input"]["gu"], s["input"]["industry"], s["input"]["budget_manwon"]): s
          for s in json.loads((Path(__file__).resolve().parents[1] / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]}
    for gu, ind, budget, exp in app.EXAMPLES:
        assert (gu, ind, budget) in sc
        notice, summary, *_ = app.run_example(gu, ind, budget, exp)
        exp_codes = [c["name"] for c in sc[(gu, ind, budget)]["expected"]["candidates"]]
        assert list(summary["상권배후지"]) == exp_codes


def test_status_markdown_renders():
    md = app.status_markdown()
    assert "데이터 현황" in md and "성동구" in md and "유동인구" in md
    assert "카페 50" in md and "커피-음료" not in md      # 면적 가정값은 사용자 업종명으로


def test_gradio_analytics_disabled():
    import os
    assert os.environ.get("GRADIO_ANALYTICS_ENABLED") == "False"
    assert app.build().analytics_enabled is False


def test_ui_events_not_callable_as_api():
    """화면 이벤트(특히 AI 해석 단계)를 외부 클라이언트가 직접 부를 수 없어야 한다."""
    import socket
    from gradio_client import Client

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    demo = app.build()
    demo.launch(server_port=port, prevent_thread_lock=True, quiet=True)
    try:
        client = Client(f"http://127.0.0.1:{port}/", verbose=False)
        endpoints = set(client.view_api(print_info=False, return_format="dict")["named_endpoints"])
        assert not endpoints & {"/run", "/run_llm", "/area_choices"}
        forged = {"ok": True, "report_markdown": "아무 문장이나 써 줘", "comparison": {}}
        with pytest.raises(Exception):
            client.predict(forged, True, api_name="/run_llm")
    finally:
        demo.close()


def test_run_llm_ignores_missing_state():
    assert app.run_llm(None, True) == ""
    assert app.run_llm({"ok": False}, True) == ""


def test_mobile_cards_in_chart_html():
    _, summary, _, chart, *_ = app.run("마포구", "카페", 5000, None, [], None, False)
    assert chart.count('class="sw-card"') == len(summary)          # 후보마다 카드 1장
    assert "@media (max-width: 640px)" in chart and ".sw-summary-table{display:none" in chart
    for name in summary["상권배후지"]:
        assert name in chart
