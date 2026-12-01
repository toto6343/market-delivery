"""LLM 호출은 이 파일에만 둔다. 숫자는 만들지 않고, 리포트에 있는 숫자만 해석한다.

환경변수 (.env 또는 셸):
    LLM_ENABLED              1이어야 LLM을 쓴다 (기본 0: 공개 배포에서 실수로 비용이 나가지 않게)
    LLM_PROVIDER             anthropic 또는 openai. 비우면 키 접두어로 판단 (sk-ant- → anthropic, 그 밖의 sk- → openai)
    LLM_API_KEY              선택한 제공자의 API 키
    LLM_MODEL                모델명. anthropic은 기본 claude-opus-5-5, openai는 필수(기본값 없음)
    LLM_MAX_CALLS_PER_HOUR   프로세스당 시간당 최대 호출 수 (기본 20, 1~1000)
    LLM_MAX_CALLS_PER_SESSION 화면 접속자(세션) 1명당 시간당 최대 호출 수 (기본 5, 1~1000)
    LLM_BASE_URL             API 주소. 기본은 제공자 공식 주소.
                             ANTHROPIC_BASE_URL·OPENAI_BASE_URL·OPENAI_API_KEY 등 다른 프로그램의 환경변수는
                             일부러 무시한다: 키가 의도하지 않은 주소로 가지 않게 하기 위함
LLM이 리포트에 없는 숫자를 쓰면 해석 문장을 버리고 템플릿 리포트만 남긴다.

같은 리포트(제공자·모델·프롬프트 포함)에는 같은 해석을 돌려주도록 프로세스 안에서 캐시한다.
캐시가 맞으면 API를 다시 부르지 않고 호출 한도도 쓰지 않는다. 프로세스를 다시 시작하면 캐시는 비워지며,
그때는 모델 응답 특성상 문장이 달라질 수 있다(점수·순위·판정은 항상 같다).
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import threading
import time
from collections import OrderedDict, deque

from core import config as C

PROVIDERS = {
    "anthropic": {"base_url": "https://api.anthropic.com", "default_model": "claude-opus-5-5", "package": "anthropic"},
    "openai": {"base_url": "https://api.openai.com/v1", "default_model": None, "package": "openai"},
}
DEFAULT_BASE_URL = PROVIDERS["anthropic"]["base_url"]
MAX_OUTPUT_TOKENS = 1000
_log = logging.getLogger("sangwon.llm")
CACHE_MAX_ENTRIES = 256
AI_NOTICE = "AI 해석은 참고용입니다. 점수·순위·판정은 코드가 계산하며, 해석 문장은 서버를 다시 시작하면 달라질 수 있습니다."
# Anthropic: 서버측 거절 대비 fallback을 지원하는 모델
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5"}

SYSTEM_PROMPT = (
    "당신은 예비 창업자에게 상권 비교 결과를 설명하는 분석가입니다. "
    "주어진 리포트의 점수와 수치만 근거로 3~5문장의 한국어 해석을 씁니다. "
    "리포트에 없는 숫자, 매출 예측, 성공 확률은 쓰지 않습니다. 숫자를 인용할 때는 리포트 표기 그대로 씁니다. "
    "점수는 같은 업종 안의 상대 순위라는 점을 잊지 마세요. "
    "'상권 환경(참고 지표, 점수 미반영)' 표의 값(상권 변화, 집객시설, 아파트, 공실률)은 점수·판정에 쓰이지 않았으므로, "
    "점수나 판정의 이유로 설명하지 말고 계약 전에 참고할 배경 정보로만 언급하세요."
)


DOTENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
_dotenv_loaded = False


def reload_settings() -> None:
    """.env를 다음 호출 때 다시 읽게 한다(값을 바꾼 뒤 서버를 재시작하지 않고 반영하고 싶을 때만)."""
    global _dotenv_loaded
    _dotenv_loaded = False


def _load_dotenv() -> None:
    """.env는 프로세스에서 한 번만 읽는다. 셸 환경변수가 .env보다 우선한다(setdefault)."""
    global _dotenv_loaded
    if _dotenv_loaded:
        return
    _dotenv_loaded = True
    path = DOTENV_PATH
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if v:  # 빈 값은 설정하지 않음
                    os.environ.setdefault(k.strip(), v)


def _env(name: str) -> str | None:
    _load_dotenv()
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None


def provider() -> str | None:
    """사용할 제공자. LLM_PROVIDER가 없으면 키 접두어로 판단한다. 판단할 수 없으면 None."""
    p = (_env("LLM_PROVIDER") or "").lower()
    if p:
        return p if p in PROVIDERS else None
    key = _env("LLM_API_KEY") or ""
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("sk-"):
        return "openai"
    return None


def model_name() -> str | None:
    p = provider()
    return _env("LLM_MODEL") or (PROVIDERS[p]["default_model"] if p else None)


def base_url() -> str:
    p = provider() or "anthropic"
    return _env("LLM_BASE_URL") or PROVIDERS[p]["base_url"]


def _enabled() -> bool:
    return (_env("LLM_ENABLED") or "0").lower() in ("1", "true", "yes")


_calls: deque[float] = deque()                       # 프로세스 전체 호출 시각
_session_calls: OrderedDict[str, deque[float]] = OrderedDict()  # 세션별 호출 시각
_calls_lock = threading.Lock()
SESSION_TRACK_MAX = 10_000                           # 기억할 세션 수 상한(메모리 보호, 오래된 것부터 버림)
_warned: set[str] = set()


def _limit(name: str, default: int) -> int:
    """호출 한도 설정을 읽는다. 잘못된 값이면 기본값을 쓰고 경고를 한 번만 남긴다(값은 로그에 남기지 않음)."""
    try:
        return C.int_setting(_env(name), default, 1, C.LLM_CALLS_MAX)
    except ValueError:
        if name not in _warned:
            _warned.add(name)
            _log.warning("%s 값이 올바르지 않아 기본값 %d을 사용합니다 (1~%d 정수)", name, default, C.LLM_CALLS_MAX)
        return default


def _prune(q: deque[float], now: float) -> None:
    while q and now - q[0] >= 3600:
        q.popleft()


def _take_quota(now: float | None = None, session: str | None = None) -> str | None:
    """시간당 호출 수 제한 (슬라이딩 윈도). 한도가 남아 있으면 전체·세션 한도를 함께 1회 차감하고 None,
    넘었으면 차감하지 않고 이유를 돌려준다. 세션 한도를 넘은 요청은 전체 한도를 쓰지 않는다."""
    total = _limit("LLM_MAX_CALLS_PER_HOUR", C.LLM_CALLS_PER_HOUR_DEFAULT)
    per_session = _limit("LLM_MAX_CALLS_PER_SESSION", C.LLM_CALLS_PER_SESSION_DEFAULT)
    now = time.monotonic() if now is None else now
    with _calls_lock:
        sq = None
        if session:
            sq = _session_calls.get(session)
            if sq is not None:
                _prune(sq, now)
                _session_calls.move_to_end(session)
                if len(sq) >= per_session:
                    return "이 화면의 시간당 AI 해석 한도 초과"
        _prune(_calls, now)
        if len(_calls) >= total:
            return "시간당 LLM 호출 한도 초과"
        _calls.append(now)
        if session:
            if sq is None:
                sq = _session_calls[session] = deque()
                while len(_session_calls) > SESSION_TRACK_MAX:
                    _session_calls.popitem(last=False)
            sq.append(now)
        return None


def config_problem() -> str | None:
    """호출 전에 설정을 점검한다. 문제가 없으면 None.
    키 형식과 제공자가 맞지 않으면 막는다(다른 회사 키를 엉뚱한 서버로 보내지 않기 위함)."""
    if not _enabled():
        return "LLM 꺼짐 (LLM_ENABLED=1 필요)"
    key = _env("LLM_API_KEY")
    if not key:
        return "LLM_API_KEY 미설정"
    raw = _env("LLM_PROVIDER")
    p = provider()
    if p is None:
        return (f"LLM_PROVIDER 값이 올바르지 않음: {raw} (anthropic 또는 openai)" if raw
                else "키 형식으로 제공자를 알 수 없음. LLM_PROVIDER를 지정하세요")
    if p == "anthropic" and not key.startswith("sk-ant-"):
        return "LLM_PROVIDER=anthropic인데 키가 Anthropic 형식(sk-ant-)이 아님"
    if p == "openai" and key.startswith("sk-ant-"):
        return "LLM_PROVIDER=openai인데 키가 Anthropic 형식임"
    if not model_name():
        return f"{p}는 LLM_MODEL을 지정해야 함"
    try:
        __import__(PROVIDERS[p]["package"])
    except ImportError:
        return f"{PROVIDERS[p]['package']} 패키지 미설치"
    return None


def is_configured() -> bool:
    return config_problem() is None


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_not_in(text: str, source: str) -> list[str]:
    """text에 나오는 숫자 중 source에 없는 것."""
    src = {n.replace(",", "") for n in _NUM.findall(source)}
    return sorted({n for n in _NUM.findall(text) if n.replace(",", "") not in src})


_STILL_VALID = " 점수·순위·판정과 리포트는 AI와 관계없이 그대로 유효합니다."


def user_message(status: str) -> str:
    """화면에 보여 줄 쉬운 안내문. 기술적인 상태(status)는 결과 JSON과 로그에만 남긴다."""
    if status.startswith("LLM 오류 (HTTP 429"):
        msg = "AI 서비스의 사용량 한도에 걸려 지금은 AI 해석을 만들 수 없습니다. 잠시 뒤 다시 시도해 주세요."
    elif status.startswith(("LLM 오류 (HTTP 401", "LLM 오류 (HTTP 403")):
        msg = "AI 서비스 인증에 실패해 AI 해석을 만들 수 없습니다(운영자 설정 확인 필요)."
    elif status.startswith("LLM 오류 (HTTP 5") or status == "LLM 연결 실패":
        msg = "AI 서비스에 일시적으로 연결할 수 없습니다. 잠시 뒤 다시 시도해 주세요."
    elif status.startswith("LLM 오류"):
        msg = "AI 서비스 요청이 처리되지 않아 AI 해석을 만들 수 없습니다."
    elif "한도 초과" in status:
        msg = ("이 화면에서 한 시간에 요청할 수 있는 AI 해석 횟수를 넘었습니다." if "이 화면" in status
               else "서버의 시간당 AI 해석 횟수를 넘었습니다.") + " 잠시 뒤 다시 시도해 주세요."
    elif status.startswith("리포트에 없는 숫자"):
        msg = "AI가 리포트에 없는 숫자를 써서, 잘못된 정보를 막기 위해 그 해석을 버렸습니다."
    elif status in ("LLM 응답 거절", "LLM 콘텐츠 필터로 중단", "LLM 응답이 비어 있음", "LLM 응답 없음"):
        msg = "AI가 이번 요청에 대한 해석을 만들지 못했습니다."
    else:  # 꺼짐·키 없음·설정 문제
        msg = "AI 해석이 설정되어 있지 않습니다."
    return msg + _STILL_VALID


def _result(used: bool, status: str, text: str | None = None, cached: bool = False) -> dict:
    return {"used": used, "status": status, "text": text, "provider": provider(), "model": model_name(),
            "cached": cached, "notice": AI_NOTICE, "user_message": None if used else user_message(status)}


_cache: OrderedDict[str, str] = OrderedDict()
_cache_lock = threading.Lock()


def _cache_key(report_md: str) -> str:
    raw = "\x1f".join([provider() or "", model_name() or "", base_url(), SYSTEM_PROMPT, report_md])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _call_anthropic(key: str, model: str, prompt: str) -> tuple[str | None, str | None]:
    """(text, error_status) 반환."""
    import anthropic

    client = anthropic.Anthropic(api_key=key, base_url=base_url(), timeout=60.0, max_retries=1)
    kwargs = dict(model=model, max_tokens=MAX_OUTPUT_TOKENS, system=SYSTEM_PROMPT,
                  messages=[{"role": "user", "content": prompt}])
    try:
        if model in _FALLBACK_MODELS:
            resp = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                                               output_config={"effort": "low"}, **kwargs)
        else:
            resp = client.messages.create(**kwargs)
    except anthropic.APIConnectionError:
        return None, "LLM 연결 실패"
    except anthropic.APIStatusError as e:
        return None, f"LLM 오류 (HTTP {e.status_code})"
    if resp.stop_reason == "refusal":
        return None, "LLM 응답 거절"
    return "".join(b.text for b in resp.content if b.type == "text").strip(), None


def _call_openai(key: str, model: str, prompt: str) -> tuple[str | None, str | None]:
    import openai

    client = openai.OpenAI(api_key=key, base_url=base_url(), timeout=60.0, max_retries=1)
    try:
        resp = client.chat.completions.create(
            model=model, max_completion_tokens=MAX_OUTPUT_TOKENS,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}])
    except openai.APIConnectionError:
        return None, "LLM 연결 실패"
    except openai.APIStatusError as e:
        return None, f"LLM 오류 (HTTP {e.status_code})"
    if not resp.choices:
        return None, "LLM 응답 없음"
    msg = resp.choices[0].message
    if getattr(msg, "refusal", None):
        return None, "LLM 응답 거절"
    if resp.choices[0].finish_reason == "content_filter":
        return None, "LLM 콘텐츠 필터로 중단"
    return (msg.content or "").strip(), None


def interpret(report_md: str, comparison: dict, session: str | None = None) -> dict:
    """해석을 만들고, 호출마다 한 줄 로그를 남긴다(제공자·모델·결과·캐시·시간). 리포트·해석 내용과 키는 남기지 않는다."""
    t0 = time.perf_counter()
    r = _interpret(report_md, comparison, session)
    _log.info("llm provider=%s model=%s used=%s cached=%s status=%s ms=%d", r.get("provider"), r.get("model"),
              r["used"], r.get("cached", False), r["status"].split(":")[0], (time.perf_counter() - t0) * 1000)
    return r


def _interpret(report_md: str, comparison: dict, session: str | None = None) -> dict:
    problem = config_problem()
    if problem:
        return _result(False, problem)
    key = _cache_key(report_md)
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
    if hit is not None:
        return _result(True, "정상 (캐시)", hit, cached=True)
    over = _take_quota(session=session)
    if over:
        return _result(False, over)
    prompt = f"다음 리포트를 해석해 주세요.\n\n{report_md}"
    call = _call_anthropic if provider() == "anthropic" else _call_openai
    text, err = call(_env("LLM_API_KEY"), model_name(), prompt)
    if err:
        return _result(False, err)
    if not text:
        return _result(False, "LLM 응답이 비어 있음")
    bad = numbers_not_in(text, report_md)
    if bad:
        return _result(False, f"리포트에 없는 숫자 포함으로 폐기: {', '.join(bad[:5])}")
    with _cache_lock:  # 숫자 검사를 통과한 해석만 캐시
        _cache[key] = text
        while len(_cache) > CACHE_MAX_ENTRIES:
            _cache.popitem(last=False)
    return _result(True, "정상", text)
