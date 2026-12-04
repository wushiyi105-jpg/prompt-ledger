# Agent notes

- Product: Prompt Ledger, local prompt version and evaluation workbench.
- Author contract: 大钊 / 17382987315, GitHub `wushiyi105-jpg`.
- Keep the existing domain and workbench; do not replace them with a generic CRUD app.
- No real third-party keys, no payment operations, no public multi-tenant claims.
- Run project tests in GitHub Actions; do not run pytest locally.
- UI evidence must come from a real Uvicorn process and a synthetic OpenAI-compatible endpoint.
