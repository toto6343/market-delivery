"""Gradio 층 검사: 화면 함수가 core 결과를 그대로 보여 주는지 (서버는 띄우지 않음)."""
from __future__ import annotations

import app
import core


def test_build_blocks():
    assert app.build() is not None


def test_run_success_matches_core():
    notice, summary, scores, report, llm_md, raw = app.run("성동구", "치킨", 4000, "없음", [], None, False)
    direct = core.create_report("성동구", "치킨", 4000, "없음", use_llm=False)
    assert report == direct["report_markdown"]
    assert list(summary["총점"]) == [c["total"] for c in direct["comparison"]["candidates"]]
    assert "데이터 없음" in notice and "성공 확률이 아니라" in notice
    assert len(scores) == 6 and llm_md == ""


def test_run_rejects_single_area():
    notice, *_ = app.run("마포구", "카페", 5000, None, [3110579], None, False)
    assert notice.startswith("❌")


def test_run_unsupported_message():
    notice, summary, *_ = app.run("송파구", "카페", 5000, None, [], None, False)
    assert notice.startswith("❌") and summary is None


def test_examples_match_scenarios():
    import json
    from pathlib import Path
    sc = {(s["input"]["gu"], s["input"]["industry"], s["input"]["budget_manwon"]): s
          for s in json.loads((Path(__file__).resolve().parents[1] / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]}
    for gu, ind, budget, exp in app.EXAMPLES:
        assert (gu, ind, budget) in sc
        notice, summary, *_ = app.run_example(gu, ind, budget, exp)
        exp_codes = [c["name"] for c in sc[(gu, ind, budget)]["expected"]["candidates"]]
        assert list(summary["상권배후지"]) == exp_codes


def test_status_markdown_renders():
    md = app.status_markdown()
    assert "데이터 현황" in md and "성동구" in md and "없음(중립 50)" in md
