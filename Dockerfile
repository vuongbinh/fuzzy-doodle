FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY config ./config
RUN uv sync --frozen --no-dev
RUN useradd --system app && mkdir /data && chown app /data
USER app
ENV PATH=/app/.venv/bin:$PATH
EXPOSE 8000
CMD ["python", "-m", "agentflow"]
