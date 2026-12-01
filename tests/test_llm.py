"""LLM 층 검사: 캐시, 그리고 Anthropic·OpenAI 호출 코드를 가짜 클라이언트로 실행 (네트워크 없음)."""
from __future__ import annotations

import os
import socket
from types import SimpleNamespace

import pytest

from core import llm


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    real_connect = socket.socket.connect

    def blocked(self, addr, *a, **k):  # 외부 연결만 막는다 (다른 테스트가 띄운 로컬 서버의 스레드는 허용)
        if isinstance(addr, tuple) and addr[0] in ("127.0.0.1", "::1", "localhost"):
            return real_connect(self, addr, *a, **k)
        raise AssertionError(f"외부 네트워크 연결 시도: {addr}")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(llm, "_load_dotenv", lambda: None)
    for k in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "LLM_MAX_CALLS_PER_HOUR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("LLM_ENABLED", "1")
    llm.clear_cache()
    llm._calls.clear()
    yield
    llm.clear_cache()
    llm._calls.clear()


def test_cache_returns_same_text_without_new_call(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-proj-dummy")
    monkeypatch.setenv("LLM_MODEL", "m")
    calls = []

    def fake(k, m, p):
        calls.append(p)
        return f"총점 72.8 해석 {len(calls)}", None     # 호출할 때마다 다른 문장
    monkeypatch.setattr(llm, "_call_openai", fake)
    a = llm.interpret("총점 72.8 1 2", {})
    b = llm.interpret("총점 72.8 1 2", {})
    assert a["text"] == b["text"] and len(calls) == 1
    assert a["cached"] is False and b["cached"] is True
    assert len(llm._calls) == 1                         # 캐시 적중은 호출 한도를 쓰지 않음
    assert "참고용" in b["notice"]
    c = llm.interpret("총점 72.8 1 2 3", {})            # 리포트가 다르면 새로 호출
    assert c["cached"] is False and len(calls) == 2


def test_rejected_text_is_not_cached(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-proj-dummy")
    monkeypatch.setenv("LLM_MODEL", "m")
    monkeypatch.setattr(llm, "_call_openai", lambda k, m, p: ("성공 확률 85%", None))
    assert llm.interpret("총점 72.8", {})["used"] is False
    assert len(llm._cache) == 0


def test_anthropic_call_path_with_fake_client(monkeypatch):
    import anthropic

    seen = {}

    class FakeMessages:
        def create(self, **kw):
            seen.update(kw)
            return SimpleNamespace(stop_reason="end_turn",
                                   content=[SimpleNamespace(type="thinking", thinking=""),
                                            SimpleNamespace(type="text", text="총점 72.8점입니다.")])

    class FakeClient:
        def __init__(self, **kw):
            seen["client"] = kw
            self.messages = FakeMessages()
            self.beta = SimpleNamespace(messages=FakeMessages())

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-dummy")
    r = llm.interpret("총점 72.8", {})
    assert r["used"] and r["provider"] == "anthropic" and r["text"] == "총점 72.8점입니다."
    assert seen["client"]["base_url"] == "https://api.anthropic.com"
    assert seen["model"] == "claude-opus-5-5" and seen["max_tokens"] == llm.MAX_OUTPUT_TOKENS
    assert seen["fallbacks"] == "default" and seen["system"] == llm.SYSTEM_PROMPT


def test_anthropic_refusal_is_reported(monkeypatch):
    import anthropic

    class FakeClient:
        def __init__(self, **kw):
            m = SimpleNamespace(create=lambda **kw: SimpleNamespace(stop_reason="refusal", content=[]))
            self.messages = m
            self.beta = SimpleNamespace(messages=m)

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-dummy")
    assert llm.interpret("총점 72.8", {})["status"] == "LLM 응답 거절"


def test_openai_call_path_with_fake_client(monkeypatch):
    import openai

    seen = {}

    def create(**kw):
        seen.update(kw)
        msg = SimpleNamespace(content="총점 72.8점입니다.", refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")])

    class FakeClient:
        def __init__(self, **kw):
            seen["client"] = kw
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("LLM_API_KEY", "sk-proj-dummy")
    monkeypatch.setenv("LLM_MODEL", "gpt-test")
    r = llm.interpret("총점 72.8", {})
    assert r["used"] and r["provider"] == "openai" and r["model"] == "gpt-test"
    assert seen["client"]["base_url"] == "https://api.openai.com/v1"
    assert seen["max_completion_tokens"] == llm.MAX_OUTPUT_TOKENS
    assert seen["messages"][0] == {"role": "system", "content": llm.SYSTEM_PROMPT}


def test_dotenv_read_once(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text("LLM_TEST_ONCE=first\n", encoding="utf-8")
    monkeypatch.undo()                      # 이 테스트에서는 실제 _load_dotenv를 쓴다
    monkeypatch.setattr(llm, "DOTENV_PATH", str(env))
    monkeypatch.delenv("LLM_TEST_ONCE", raising=False)
    llm.reload_settings()
    llm._load_dotenv()
    assert os.environ["LLM_TEST_ONCE"] == "first"
    env.write_text("LLM_TEST_ONCE=second\nLLM_TEST_NEW=x\n", encoding="utf-8")
    llm._load_dotenv()                      # 두 번째 호출은 파일을 다시 읽지 않는다
    assert "LLM_TEST_NEW" not in os.environ
    monkeypatch.delenv("LLM_TEST_ONCE", raising=False)
    llm.reload_settings()


@pytest.mark.parametrize("status,expect", [
    ("LLM 오류 (HTTP 429)", "사용량 한도"),
    ("LLM 오류 (HTTP 401)", "인증"),
    ("LLM 연결 실패", "일시적으로 연결"),
    ("이 화면의 시간당 AI 해석 한도 초과", "이 화면에서"),
    ("리포트에 없는 숫자 포함으로 폐기: 99.9", "버렸습니다"),
    ("LLM 꺼짐 (LLM_ENABLED=1 필요)", "설정되어 있지 않습니다"),
])
def test_user_message_is_plain(status, expect):
    m = llm.user_message(status)
    assert expect in m and "그대로 유효" in m and "HTTP" not in m and "LLM_" not in m
