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
    real_connect = socket.socket.connect

    def blocked(self, addr, *a, **k):  # 외부 연결만 막는다 (다른 테스트가 띄운 로컬 서버의 스레드는 허용)
        if isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1", "localhost"):
            return real_connect(self, addr, *a, **k)
        raise AssertionError(f"외부 네트워크 연결 시도: {addr}")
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
    assert "## 5. 이용 안내" in a["report_markdown"] and a["meta"]["usage_notice"] == C.USAGE_NOTICE


def test_weights_sum_100():
    assert sum(v["weight"] for v in C.ITEMS.values()) == 100


def test_missing_rent_is_neutral_50_with_flag():
    # 도봉구: 소규모 상가 임대료 조사 상권 없음 → 비용 항목 중립 50 + '데이터 없음'
    t = score_table("치킨전문점")
    dobong = t[t["gu_name"] == "도봉구"]
    assert len(dobong) > 0
    assert (dobong["score_cost"] == 50.0).all() and (dobong["status_cost"] == "데이터 없음").all()
    assert dobong["raw_cost"].isna().all()


def test_supported_gu_have_rent_and_floating():
    for code in (3110131, 3110579, 3110991):   # 성동·마포·강남
        r = core.analyze_region(code, "치킨")
        items = {it["key"]: it for it in r["items"]}
        assert items["cost"]["status"] == "정상"
        assert items["demand"]["detail"]["floating_pop"] > 0


def test_scores_in_range_and_items_complete():
    for ind in ("커피-음료", "치킨전문점", "편의점"):
        t = score_table(ind)
        for k in C.ITEMS:
            assert t[f"score_{k}"].between(0, 100).all()
        assert t["total"].between(0, 100).all()


@pytest.mark.parametrize("call,code", [
    (lambda: core.compare_regions("부산 해운대구", "카페"), "UNSUPPORTED_REGION"),
    (lambda: core.compare_regions("경기 성남시", "카페"), "UNSUPPORTED_REGION"),
    (lambda: core.compare_regions("마포구", "피자"), "UNSUPPORTED_INDUSTRY"),
    (lambda: core.compare_regions("마포구", "카페", budget_manwon=-5), "INVALID_INPUT"),
    (lambda: core.compare_regions("마포구", "카페", budget_manwon="많음"), "INVALID_INPUT"),
    (lambda: core.compare_regions("마포구", "카페", top_n=5), "INVALID_INPUT"),
    (lambda: core.compare_regions(None, "카페", area_codes=[3110991]), "INVALID_INPUT"),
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


def test_all_seoul_districts_supported():
    assert len(C.SUPPORTED_GU) == 25 and len(set(C.SUPPORTED_GU)) == 25
    assert set(C.SUPPORTED_GU) == set(core.data.areas()["gu_name"])   # 데이터의 구와 정확히 일치


@pytest.mark.parametrize("industry", list(C.INDUSTRY_LABEL.values()))
def test_every_district_gives_full_comparison(industry):
    for gu in C.SUPPORTED_GU:
        r = core.compare_regions(gu, industry, 5000)
        assert r["ok"], (gu, r.get("error"))
        assert len(r["candidates"]) == C.COMPARE_MAX, gu
        assert all(c["area"]["gu"] == gu for c in r["candidates"]), gu


def test_newly_opened_area_code_works():
    assert core.analyze_region(3110001, "카페")["ok"]          # 종로구 (확대 전에는 거절)


def test_missing_item_verdict_range_is_reported():
    r = core.compare_regions("도봉구", "카페", 5000)          # 도봉구는 임대료 데이터 없음
    v = r["candidates"][0]["verdict"]
    s = v["sensitive_to_missing"]
    assert s["items"] == ["비용"] and s["total_min"] < C.VERDICT_RECOMMEND <= s["total_max"]
    assert "현장에서 꼭 확인" in v["reason"] and any("판정이 달라질 수" in w for w in r["warnings"])
    # 임대료가 있는 구의 기존 결과에는 붙지 않는다
    m = core.compare_regions("마포구", "카페", 3000)
    assert not any(c["verdict"].get("sensitive_to_missing") for c in m["candidates"])


def test_search_regions_lists_scope():
    r = core.search_regions()
    assert r["supported_gu"] == list(C.SUPPORTED_GU)
    assert set(r["supported_industries"]) == set(C.INDUSTRY_LABEL.values()) and len(r["supported_industries"]) == 11


def test_llm_number_guard():
    assert llm.numbers_not_in("총점 72.8점, 매출 97.6", "총점 72.8 매출 97.6") == []
    assert llm.numbers_not_in("성공 확률 85%", "총점 72.8") == ["85"]


def test_shared_sales_twins_not_both_auto_selected():
    r = core.compare_regions("성동구", "카페")
    codes = [c["area"]["code"] for c in r["candidates"]]
    assert not {3110122, 3110123} <= set(codes)   # 마장역 2번·3번: 추정매출 동일
    assert 3110123 in [x["code"] for x in r["skipped_shared_sales"]]


def test_shared_sales_twins_warned_when_user_picks_both():
    r = core.compare_regions(None, "카페", area_codes=[3110122, 3110123])
    assert r["ok"] and len(r["warnings"]) == 1
    assert r["candidates"][0]["sales_shared_with"]


def test_llm_off_unless_enabled(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "dummy-not-a-real-key")
    monkeypatch.delenv("LLM_ENABLED", raising=False)
    assert llm.is_configured() is False
    assert llm.interpret("리포트", {})["used"] is False


def test_llm_hourly_quota(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CALLS_PER_HOUR", "2")
    llm._calls.clear()
    assert llm._take_quota(now=0) is None and llm._take_quota(now=1) is None
    assert llm._take_quota(now=2) == "시간당 LLM 호출 한도 초과"
    assert llm._take_quota(now=3600.5) is None      # 1시간 지나면 다시 가능
    llm._calls.clear()


def test_llm_session_quota_does_not_use_global(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CALLS_PER_HOUR", "3")
    monkeypatch.setenv("LLM_MAX_CALLS_PER_SESSION", "2")
    llm._calls.clear(); llm._session_calls.clear()
    assert llm._take_quota(now=0, session="a") is None
    assert llm._take_quota(now=1, session="a") is None
    assert llm._take_quota(now=2, session="a") == "이 화면의 시간당 AI 해석 한도 초과"
    assert len(llm._calls) == 2                     # 세션 한도를 넘은 요청은 전체 한도를 쓰지 않음
    assert llm._take_quota(now=3, session="b") is None   # 다른 세션은 쓸 수 있음
    assert llm._take_quota(now=4, session="c") == "시간당 LLM 호출 한도 초과"
    assert "c" not in llm._session_calls            # 거절된 세션은 기록하지 않음
    assert llm._take_quota(now=3601, session="a") is None
    llm._calls.clear(); llm._session_calls.clear()


@pytest.mark.parametrize("bad", ["abc", "0", "-5", "100000"])
def test_llm_bad_limit_falls_back_to_default(monkeypatch, bad):
    monkeypatch.setenv("LLM_MAX_CALLS_PER_HOUR", bad)
    assert llm._limit("LLM_MAX_CALLS_PER_HOUR", 20) == 20


def test_int_and_port_settings(monkeypatch):
    from core import config as C
    assert C.int_setting(None, 7, 1, 9) == 7 and C.int_setting(" 3 ", 7, 1, 9) == 3
    for bad in ("x", "0", "10"):
        with pytest.raises(ValueError):
            C.int_setting(bad, 7, 1, 9)
    monkeypatch.setenv("GRADIO_SERVER_PORT", "80a")
    with pytest.raises(SystemExit, match="GRADIO_SERVER_PORT"):
        C.port_setting("GRADIO_SERVER_PORT", 7860)


def test_unexpected_error_returns_internal_error(monkeypatch):
    from core import tools

    def boom(*a, **k):
        raise RuntimeError("secret internal path E:/x")
    monkeypatch.setattr(tools, "score_table", boom)
    r = core.analyze_region(3110579, "카페")
    assert r["ok"] is False and r["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in r["error"]["message"]


def test_data_validation_passes():
    info = core.validate_data()
    assert info["area_count"] == 1071 and info["build_version"] == "4"


def test_llm_base_url_ignores_other_programs_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9/proxy")
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    assert llm.base_url() == "https://api.anthropic.com"
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test")
    assert llm.base_url() == "https://example.test"


def _llm_env(monkeypatch, **kv):
    for k in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_ENABLED", "1")
    for k, v in kv.items():
        monkeypatch.setenv(k, v)


def test_llm_provider_inferred_from_key(monkeypatch):
    _llm_env(monkeypatch, LLM_API_KEY="sk-proj-dummy")
    assert llm.provider() == "openai" and llm.base_url() == "https://api.openai.com/v1"
    assert "LLM_MODEL" in llm.config_problem()            # openai는 모델 필수
    _llm_env(monkeypatch, LLM_API_KEY="sk-ant-dummy")
    assert llm.provider() == "anthropic" and llm.model_name() == "claude-opus-5-5"
    assert llm.config_problem() is None


def test_llm_rejects_key_provider_mismatch_before_any_call(monkeypatch):
    _llm_env(monkeypatch, LLM_API_KEY="sk-proj-dummy", LLM_PROVIDER="anthropic")
    assert "sk-ant-" in llm.interpret("리포트", {})["status"]
    _llm_env(monkeypatch, LLM_API_KEY="sk-ant-dummy", LLM_PROVIDER="openai", LLM_MODEL="m")
    assert llm.is_configured() is False
    _llm_env(monkeypatch, LLM_API_KEY="sk-ant-dummy", LLM_PROVIDER="gemini")
    assert "LLM_PROVIDER" in llm.config_problem()


def test_llm_openai_ignores_other_programs_env(monkeypatch):
    _llm_env(monkeypatch, LLM_API_KEY="sk-proj-dummy", LLM_MODEL="m")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:9/proxy")
    assert llm.base_url() == "https://api.openai.com/v1"


def test_llm_interpret_flow_with_fake_provider(monkeypatch):
    _llm_env(monkeypatch, LLM_API_KEY="sk-proj-dummy", LLM_MODEL="m", LLM_MAX_CALLS_PER_HOUR="5")
    llm._calls.clear()
    llm.clear_cache()
    monkeypatch.setattr(llm, "_call_openai", lambda k, m, p: ("총점 72.8점으로 가장 높습니다.", None))
    r = llm.interpret("총점 72.8", {})
    assert {k: r[k] for k in ("used", "status", "text", "provider", "model", "cached")} == \
        {"used": True, "status": "정상", "text": "총점 72.8점으로 가장 높습니다.", "provider": "openai", "model": "m",
         "cached": False}
    monkeypatch.setattr(llm, "_call_openai", lambda k, m, p: ("성공 확률 85%입니다.", None))
    assert llm.interpret("총점 99.9", {})["used"] is False   # 리포트에 없는 숫자 → 폐기
    llm._calls.clear()
    llm.clear_cache()


def test_context_is_reference_only_and_complete():
    """참고 지표(상권변화지표·집객시설·아파트)는 모든 배후지에 붙고, 점수에는 쓰지 않는다."""
    c = core.data.context()
    assert len(c) == 1071 and c["area_code"].is_unique
    assert c["change_code"].notna().all() and set(c["change_code"]) <= set(C.CHANGE_MEANING)
    assert (c["context_quarter"] == 20254).all()
    assert c["apt_households"].isna().sum() == 2             # 아파트 데이터 없는 배후지 2곳
    r = core.compare_regions("마포구", "카페", 3000)
    x = r["candidates"][0]["context"]
    assert x["used_in_score"] is False and x["available"] and x["basis"] == "2025년 4분기 기준"
    assert x["change"]["unit"] == "행정동" and x["change"]["dong"] == r["candidates"][0]["area"]["dong"]
    assert 0 <= x["facilities"]["total_pct"] <= 100


def test_context_in_report_with_missing_marked():
    md = core.create_report("마포구", "카페", 3000, None, None, None, use_llm=False)["report_markdown"]
    assert "### 상권 환경 (참고 지표, 점수 미반영" in md and "상권 변화 등급의 뜻" in md
    # 3111002(강남자동차검사소)는 아파트 데이터가 없다 → 그 칸만 "데이터 없음"
    r = core.create_report("강남구", "카페", 6000, None, [3111002, 3110991], None, use_llm=False)
    assert r["ok"], r.get("error")
    cand = {c["area"]["code"]: c for c in r["comparison"]["candidates"]}
    assert cand[3111002]["context"]["apartment"] is None and cand[3110991]["context"]["apartment"] is not None
    row = next(l for l in r["report_markdown"].splitlines() if l.startswith("| 아파트 세대 수"))
    assert row.count("데이터 없음") == 1


def test_vacancy_is_gu_average_reference():
    c = core.data.context().merge(core.data.areas()[["area_code", "gu_name"]], on="area_code")
    assert c.loc[c["gu_name"] == "도봉구", "vacancy_gu_2025"].isna().all()        # 조사 상권 없음
    assert c.loc[c["gu_name"] != "도봉구", "vacancy_gu_2025"].notna().all()
    assert (c.groupby("gu_name")["vacancy_gu_2025"].nunique(dropna=False) == 1).all()  # 구 안에서는 같은 값
    v = core.compare_regions("마포구", "카페", 3000)["candidates"][0]["context"]["vacancy"]
    assert v["unit"] == "자치구 평균" and 0 <= v["rate_pct"] <= 100 and v["seoul_rate_pct"] == 5.72
    assert core.compare_regions("도봉구", "카페", 5000)["candidates"][0]["context"]["vacancy"] is None


def test_app_bind_respects_platform_port():
    assert C.app_bind({}) == ("127.0.0.1", 7860)                       # 로컬 기본
    assert C.app_bind({"PORT": "8080"}) == ("0.0.0.0", 8080)            # 배포 플랫폼이 PORT를 줄 때
    assert C.app_bind({"PORT": "8080", "GRADIO_SERVER_PORT": "9000",
                       "GRADIO_SERVER_NAME": "127.0.0.1"}) == ("127.0.0.1", 9000)   # 명시 설정 우선
    with pytest.raises(SystemExit, match="PORT"):
        C.app_bind({"PORT": "abc"})


def test_every_industry_has_config_and_full_report():
    """업종을 추가할 때 빠뜨리기 쉬운 업종별 설정(가정 면적·확인 목록)과 리포트 생성을 모든 업종에서 확인한다."""
    from core.tools import CHECKLIST_INDUSTRY
    assert set(C.INDUSTRY_LABEL) == set(C.DEFAULT_AREA_M2) == set(CHECKLIST_INDUSTRY)
    for label in C.INDUSTRY_LABEL.values():
        r = core.create_report("마포구", label, 5000, None, None, None, use_llm=False)
        assert r["ok"], (label, r.get("error"))
        assert len(r["comparison"]["candidates"]) == C.COMPARE_MAX


def test_low_coverage_industry_warning_only_for_nail():
    nail = core.compare_regions("강남구", "네일숍", 5000)
    assert any("매출 데이터가 있어 다른 업종보다 비교 대상이 적습니다" in w for w in nail["warnings"])
    for label in C.INDUSTRY_LABEL.values():
        if label == "네일숍":
            continue
        r = core.compare_regions("강남구", label, 5000)
        assert not any("비교 대상이 적습니다" in w for w in r["warnings"]), label


def test_error_message_echo_is_truncated():
    msg = core.compare_regions("가" * 500, "카페")["error"]["message"]
    assert len(msg) < 120 and "…" in msg
