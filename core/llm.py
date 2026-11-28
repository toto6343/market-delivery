"""LLM 호출은 이 파일에만 둔다. 숫자는 만들지 않고, 리포트에 있는 숫자만 해석한다.

환경변수 (.env 또는 셸):
    LLM_API_KEY   Anthropic API 키 (없으면 LLM을 쓰지 않음)
    LLM_MODEL     모델명 (기본 claude-opus-5-5)
LLM이 리포트에 없는 숫자를 쓰면 해석 문장을 버리고 템플릿 리포트만 남긴다.
"""
from __future__ import annotations

import os
import re

DEFAULT_MODEL = "claude-opus-5-5"
# 서버측 거절 대비 fallback을 지원하는 모델
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5"}

SYSTEM_PROMPT = (
    "당신은 예비 창업자에게 상권 비교 결과를 설명하는 분석가입니다. "
    "주어진 리포트의 점수와 수치만 근거로 3~5문장의 한국어 해석을 씁니다. "
    "리포트에 없는 숫자, 매출 예측, 성공 확률은 쓰지 않습니다. 숫자를 인용할 때는 리포트 표기 그대로 씁니다. "
    "점수는 같은 업종 안의 상대 순위라는 점을 잊지 마세요."
)


def _load_dotenv() -> None:
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _settings() -> tuple[str | None, str]:
    _load_dotenv()
    return os.environ.get("LLM_API_KEY") or None, os.environ.get("LLM_MODEL") or DEFAULT_MODEL


def is_configured() -> bool:
    key, _ = _settings()
    if not key:
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_not_in(text: str, source: str) -> list[str]:
    """text에 나오는 숫자 중 source에 없는 것."""
    src = {n.replace(",", "") for n in _NUM.findall(source)}
    return sorted({n for n in _NUM.findall(text) if n.replace(",", "") not in src})


def interpret(report_md: str, comparison: dict) -> dict:
    key, model = _settings()
    if not key:
        return {"used": False, "status": "LLM_API_KEY 미설정", "text": None, "model": None}
    try:
        import anthropic
    except ImportError:
        return {"used": False, "status": "anthropic 패키지 미설치", "text": None, "model": model}

    client = anthropic.Anthropic(api_key=key)
    kwargs = dict(
        model=model, max_tokens=2000, system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": f"다음 리포트를 해석해 주세요.\n\n{report_md}"}],
    )
    try:
        if model in _FALLBACK_MODELS:
            resp = client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "low"}, **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.APIConnectionError:
        return {"used": False, "status": "LLM 연결 실패", "text": None, "model": model}
    except anthropic.APIStatusError as e:
        return {"used": False, "status": f"LLM 오류 (HTTP {e.status_code})", "text": None, "model": model}

    if resp.stop_reason == "refusal":
        return {"used": False, "status": "LLM 응답 거절", "text": None, "model": model}
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    bad = numbers_not_in(text, report_md)
    if bad:
        return {"used": False, "status": f"리포트에 없는 숫자 포함으로 폐기: {', '.join(bad[:5])}",
                "text": None, "model": model}
    return {"used": True, "status": "정상", "text": text, "model": model}
