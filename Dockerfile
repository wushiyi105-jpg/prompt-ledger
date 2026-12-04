FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY prompt_ledger ./prompt_ledger
RUN pip install --no-cache-dir .
ENV PROMPT_LEDGER_DATA_DIR=/data
VOLUME ["/data"]
EXPOSE 8044
CMD ["prompt-ledger", "serve", "--host", "0.0.0.0", "--port", "8044"]
