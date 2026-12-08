# 상권배송 MCP 서버 (Be My Agent Builder "Git 소스 빌드"용)
# Builder 요건: MCP Streamable HTTP, 컨테이너 포트 1024~65535 중 8080 제외(비워 두면 8000)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MCP_PLATFORM=1 \
    MCP_PORT=8000 \
    LLM_ENABLED=0

WORKDIR /app

# 의존성은 uv.lock에서 내보낸 고정 버전만 설치한다
COPY requirements.txt .
RUN pip install -r requirements.txt

# 실행에 필요한 것만 복사한다(원본 데이터·.env·테스트는 .dockerignore로 제외)
COPY core/ core/
COPY data/build/ data/build/
COPY mcp_server.py .

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
CMD ["python", "mcp_server.py", "--http"]
