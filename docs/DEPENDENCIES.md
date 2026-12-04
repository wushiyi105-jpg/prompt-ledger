# Dependencies

- FastAPI / Starlette / Jinja2: local HTTP interface and server-rendered pages.
- Uvicorn: local application server.
- SQLAlchemy + Alembic + SQLite: records, immutable revisions, tasks and migrations.
- httpx: OpenAI Chat Completions compatible BYOK adapter; redirects and environment proxies are not followed.
- cryptography/Fernet: local encryption of the model key.
- jsonschema: prompt output schema and model report envelope validation.
- Typer: `serve`/`doctor` CLI.
- pytest, Ruff, Playwright: development and CI only.

`uv.lock` pins the resolved graph. No third-party model SDK, telemetry, or provider key is included.
