"""MCP 층 검사: 도구 5개 노출, core와 같은 결과, stdio 실행."""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters

import core
import mcp_server

ROOT = Path(__file__).resolve().parents[1]
TOOLS = {"search_regions", "analyze_region", "compare_regions", "get_risk_notes", "create_report"}


def _run(coro):
    return asyncio.run(coro)


def test_tools_listed_read_only():
    async def go():
        async with Client(mcp_server.mcp) as c:
            return (await c.list_tools()).tools
    tools = _run(go())
    assert {t.name for t in tools} == TOOLS
    assert all(t.annotations and t.annotations.read_only_hint for t in tools)
    assert all(t.description for t in tools)


def test_mcp_result_equals_core():
    args = {"industry": "치킨", "gu": "성동구", "budget_manwon": 4000}

    async def go():
        async with Client(mcp_server.mcp) as c:
            return await c.call_tool("compare_regions", args)
    r = _run(go())
    assert not r.is_error
    direct = core.compare_regions("성동구", "치킨", 4000)
    assert json.dumps(r.structured_content, sort_keys=True, ensure_ascii=False) == \
        json.dumps(direct, sort_keys=True, ensure_ascii=False)


def test_mcp_unsupported_region_is_clear_error():
    async def go():
        async with Client(mcp_server.mcp) as c:
            return await c.call_tool("create_report", {"gu": "부산 해운대구", "industry": "카페", "budget_manwon": 5000})
    r = _run(go())
    assert r.structured_content["ok"] is False
    assert r.structured_content["error"]["code"] == "UNSUPPORTED_REGION"


def test_mcp_schema_rejects_bad_args():
    async def go():
        async with Client(mcp_server.mcp) as c:
            return await c.call_tool("compare_regions", {"industry": "카페", "gu": "마포구", "top_n": 7})
    assert _run(go()).is_error


def test_stdio_server_process():
    params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")], cwd=str(ROOT))

    async def go():
        async with Client(params, read_timeout_seconds=60) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            r = await c.call_tool("search_regions", {})
            return names, r.structured_content
    names, sc = _run(go())
    assert names == TOOLS
    assert sc["supported_gu"] == list(core.config.SUPPORTED_GU) and len(sc["supported_gu"]) == 25


def test_streamable_http_server_process():
    import os
    import socket
    import subprocess
    import time

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "MCP_PORT": str(port)}
    proc = subprocess.Popen([sys.executable, str(ROOT / "mcp_server.py"), "--http"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.5)

        async def go():
            async with Client(f"http://127.0.0.1:{port}/mcp", read_timeout_seconds=60) as c:
                names = {t.name for t in (await c.list_tools()).tools}
                r = await c.call_tool("analyze_region", {"area_code": 3110579, "industry": "카페"})
                return names, r.structured_content
        names, sc = _run(go())
        assert names == TOOLS
        assert sc["ok"] and sc["area"]["name"] == "마포역 4번"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def _start_http(env_extra: dict, port: int):
    import os
    import subprocess
    env = {**os.environ, "MCP_PORT": str(port), **env_extra}
    return subprocess.Popen([sys.executable, str(ROOT / "mcp_server.py"), "--http"], cwd=str(ROOT), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_port(port: int, proc, timeout: float = 60) -> None:
    import socket
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        assert proc.poll() is None, proc.stderr.read().decode("utf-8", "replace")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.5)
    raise AssertionError("서버가 시작되지 않았습니다")


def test_http_refuses_public_bind_without_allowed_hosts_and_token():
    proc = _start_http({"MCP_HOST": "0.0.0.0"}, _free_port())
    try:
        assert proc.wait(timeout=60) != 0
        assert "MCP_AUTH_TOKEN" in proc.stderr.read().decode("utf-8", "replace")
    finally:
        if proc.poll() is None:
            proc.kill()


def test_http_bearer_token_required_when_set():
    import httpx
    port = _free_port()
    proc = _start_http({"MCP_AUTH_TOKEN": "test-token-not-secret"}, port)
    try:
        _wait_port(port, proc)
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "pytest", "version": "0"}}}
        headers = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
        url = f"http://127.0.0.1:{port}/mcp"
        assert httpx.post(url, json=init, headers=headers, timeout=30).status_code == 401
        bad = httpx.post(url, json=init, headers={**headers, "authorization": "Bearer wrong"}, timeout=30)
        assert bad.status_code == 401
        ok = httpx.post(url, json=init, headers={**headers, "authorization": "Bearer test-token-not-secret"}, timeout=30)
        assert ok.status_code == 200
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_health_is_public_but_mcp_still_needs_token():
    import httpx
    port = _free_port()
    proc = _start_http({"MCP_AUTH_TOKEN": "test-token-not-secret"}, port)
    try:
        _wait_port(port, proc)
        h = httpx.get(f"http://127.0.0.1:{port}/health", timeout=30)
        assert h.status_code == 200 and h.json()["status"] == "ok" and h.json()["build_version"] == "4"
        r = httpx.post(f"http://127.0.0.1:{port}/mcp", json={}, timeout=30,
                       headers={"accept": "application/json, text/event-stream"})
        assert r.status_code == 401
    finally:
        proc.terminate()
        proc.wait(timeout=10)



def test_mcp_schema_limits_area_codes():
    async def go():
        async with Client(mcp_server.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            big = await c.call_tool("compare_regions", {"industry": "카페", "area_codes": list(range(3110001, 3110051))})
            return tools, big
    tools, big = _run(go())
    schema = tools["compare_regions"].input_schema["properties"]["area_codes"]
    assert "maxItems" in str(schema) and big.is_error


def test_http_refuses_short_token_on_public_bind():
    env = {"MCP_ALLOWED_HOSTS": "example.test", "MCP_AUTH_TOKEN": "short-token"}
    with pytest.raises(SystemExit, match="32자 이상"):
        mcp_server.http_app("0.0.0.0", env)
    env["MCP_AUTH_TOKEN"] = "x" * 32
    assert mcp_server.http_app("0.0.0.0", env) is not None


def test_mcp_server_title_has_agent_name():
    assert mcp_server.mcp.title.startswith("상권배송")


def _rpc(port: int, payload: dict, host_header: str) -> dict:
    """MCP Streamable HTTP로 JSON-RPC 1건을 보내고 결과를 읽는다(JSON 또는 SSE 응답 모두 처리)."""
    import httpx
    r = httpx.post(f"http://127.0.0.1:{port}/mcp", json=payload, timeout=30,
                   headers={"Host": host_header, "Accept": "application/json, text/event-stream",
                            "Content-Type": "application/json", "MCP-Protocol-Version": "2025-06-18"})
    assert r.status_code == 200, (r.status_code, r.text[:200])
    if r.headers.get("content-type", "").startswith("text/event-stream"):
        data = [ln[5:].strip() for ln in r.text.splitlines() if ln.startswith("data:")]
        return json.loads(data[-1])
    return r.json()


def test_platform_mode_serves_tools_behind_gateway():
    """Builder 컨테이너 설정(MCP_PLATFORM=1): 게이트웨이의 임의 Host로 와도 응답하고, 세션 없이 도구를 부를 수 있다."""
    port = _free_port()
    proc = _start_http({"MCP_PLATFORM": "1", "MCP_HOST": "127.0.0.1"}, port)
    try:
        _wait_port(port, proc)
        gw = "shangwon-mcp.internal.example:8000"
        init = _rpc(port, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "gw-test", "version": "1"}}}, gw)
        assert init["result"]["serverInfo"]["name"] == "sangwon-agent"
        tools = _rpc(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, gw)
        assert {t["name"] for t in tools["result"]["tools"]} == TOOLS
        call = _rpc(port, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
            "name": "compare_regions", "arguments": {"gu": "마포구", "industry": "카페", "budget_manwon": 3000}}}, gw)
        sc = call["result"]["structuredContent"]
        assert sc["ok"] and sc["candidates"][0]["area"]["name"] == "마포역 4번" and sc["candidates"][0]["total"] == 63.8
    finally:
        proc.kill()


def test_dockerfile_matches_builder_requirements():
    root = ROOT
    df = (root / "Dockerfile").read_text(encoding="utf-8")
    code = " ".join(ln for ln in df.splitlines() if not ln.lstrip().startswith("#"))
    assert "MCP_PLATFORM=1" in code and "MCP_PORT=8000" in code and "8080" not in code   # Builder는 8080 사용 불가
    assert 'CMD ["python", "mcp_server.py", "--http"]' in df and "USER app" in df
    ignore = (root / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert ignore[ignore.index("*")] == "*"                      # 허용 목록 방식: .env, data/raw 등은 기본 제외
    assert "!.env" not in ignore and "!data/raw" not in " ".join(ignore)
