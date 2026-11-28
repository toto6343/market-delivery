"""시나리오 재실행 일치 검사 + 입력 검증 + 오프라인 동작 검사."""
from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

import core
from core import config as C
from core import llm
from core.scenario import run_scenario
from core.scoring import score_table

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = json.loads((ROOT / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]


@pytest.fixture(autouse=True)
def no_network_no_llm(monkeypatch):
    """core는 네트워크 없이 돌아야 한다. 소켓 연결을 막고 LLM 키를 지운다."""
    def blocked(*a, **k):
        raise AssertionError("core가 네트워크 연결을 시도했습니다")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_load_dotenv", lambda: None)


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario_twice_identical_and_matches_expected(sc):
    first = run_scenario(sc["input"])
    score_table.cache_clear()          # 캐시 없이 다시 계산해도 같아야 한다
    second = run_scenario(sc["input"])
    assert first == second
    assert first == sc["expected"]


@pytest.mark.parametrize("sc", [s for s in SCENARIOS if s["expected"]["ok"]], ids=lambda s: s["id"])
def test_full_report_twice_identical_and_json(sc):
    i = sc["input"]
    a = core.create_report(i["gu"], i["industry"], i["budget_manwon"], i.get("experience"), i.get("area_codes"))
    b = core.create_report(i["gu"], i["industry"], i["budget_manwon"], i.get("experience"), i.get("area_codes"))
    sa = json.dumps(a, ensure_ascii=False, sort_keys=True)
    assert sa == json.dumps(b, ensure_ascii=False, sort_keys=True)
    assert a["llm"]["used"] is False
    assert "성공 확률이 아니라" in a["report_markdown"]


def test_weights_sum_100():
    assert sum(v["weight"] for v in C.ITEMS.values()) == 100


def test_missing_rent_is_neutral_50_with_flag():
    r = core.analyze_region(3110131, "치킨")  # 성동구: 집합상가 임대료 조사 상권 없음
    cost = next(it for it in r["items"] if it["key"] == "cost")
    assert cost["score"] == 50.0 and cost["status"] == "데이터 없음" and cost["raw_value"] is None


def test_scores_in_range_and_items_complete():
    for ind in ("커피-음료", "치킨전문점", "편의점"):
        t = score_table(ind)
        for k in C.ITEMS:
            assert t[f"score_{k}"].between(0, 100).all()
        assert t["total"].between(0, 100).all()


@pytest.mark.parametrize("call,code", [
    (lambda: core.compare_regions("송파구", "카페"), "UNSUPPORTED_REGION"),
    (lambda: core.compare_regions("마포구", "피자"), "UNSUPPORTED_INDUSTRY"),
    (lambda: core.compare_regions("마포구", "카페", budget_manwon=-5), "INVALID_INPUT"),
    (lambda: core.compare_regions("마포구", "카페", budget_manwon="많음"), "INVALID_INPUT"),
    (lambda: core.compare_regions("마포구", "카페", top_n=5), "INVALID_INPUT"),
    (lambda: core.compare_regions(None, "카페", area_codes=[3110991]), "INVALID_INPUT"),
    (lambda: core.analyze_region(3110001, "카페"), "UNSUPPORTED_REGION"),   # 종로구
    (lambda: core.analyze_region(9999999, "카페"), "UNKNOWN_AREA"),
    (lambda: core.analyze_region("abc", "카페"), "INVALID_INPUT"),
    (lambda: core.get_risk_notes(3110131, "치킨", experience="10년"), "INVALID_INPUT"),
    (lambda: core.create_report("마포구", "카페", None), "INVALID_INPUT"),
])
def test_input_validation(call, code):
    r = call()
    assert r["ok"] is False and r["error"]["code"] == code
    json.dumps(r, ensure_ascii=False)


def test_region_name_normalization():
    for g in ("마포구", "마포", "서울 마포구", "서울특별시 마포구"):
        assert core.search_regions(g)["gu"] == "마포구"


def test_search_regions_lists_scope():
    r = core.search_regions()
    assert r["supported_gu"] == list(C.SUPPORTED_GU)
    assert set(r["supported_industries"]) == {"카페", "치킨", "편의점"}


def test_llm_number_guard():
    assert llm.numbers_not_in("총점 72.8점, 매출 97.6", "총점 72.8 매출 97.6") == []
    assert llm.numbers_not_in("성공 확률 85%", "총점 72.8") == ["85"]


def test_shared_sales_twins_not_both_auto_selected():
    r = core.compare_regions("성동구", "카페")
    codes = [c["area"]["code"] for c in r["candidates"]]
    assert not {3110122, 3110123} <= set(codes)   # 마장역 2번·3번: 추정매출 동일
    assert 3110123 in r["skipped_shared_sales"]


def test_shared_sales_twins_warned_when_user_picks_both():
    r = core.compare_regions(None, "카페", area_codes=[3110122, 3110123])
    assert r["ok"] and len(r["warnings"]) == 1
    assert r["candidates"][0]["sales_shared_with"]
