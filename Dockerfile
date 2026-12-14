FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

WORKDIR /app
ENV UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

# 루트가 아닌 사용자로 실행한다
RUN useradd --create-home --uid 10001 app

# 의존성 먼저(코드만 바뀌면 이 층은 캐시된다)
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --no-install-project

# 소스는 실행 사용자 소유로 복사한다 — 호스트 파일 권한이 600(소유자만 읽기)이어도 읽을 수 있게
COPY --chown=app:app app ./app
COPY --chown=app:app web ./web
COPY --chown=app:app scripts ./scripts
# 스키마 변경 파일 — 앱이 기동할 때 적용한다
COPY --chown=app:app db ./db

# 업로드·생성 파일은 /app/var(볼륨)에 둔다
RUN mkdir -p /app/var/blobs && chown -R app:app /app/var
USER app

EXPOSE 9100
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9100"]
