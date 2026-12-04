# Prompt Ledger

Prompt Ledger is a local prompt version and evaluation workbench. Templates, variables, test cases, output schemas and evaluation records live in immutable versions; publishing or rolling back only moves a pointer. A user-supplied OpenAI-compatible endpoint can generate evidence-linked review, explanation and revision proposals.

Version `0.1.0` is a runnable candidate, not a commercial acceptance. Real model quality, production effectiveness and multi-tenant authentication are not verified.

## Run

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --extra dev
uv run prompt-ledger serve
```

Open `http://127.0.0.1:8044` and configure BYOK at `/app/settings/ai`.

## Boundaries

- One local user, localhost by default; no public accounts or tenant isolation.
- OpenAI Chat Completions compatible endpoints only; no provider keys, routing or quality certification included.
- Deterministic checks are not a semantic quality guarantee.
- Publishing moves a version pointer; it does not prove online results.

## Author

大钊 · 17382987315 · [wushiyi105-jpg](https://github.com/wushiyi105-jpg). MIT License.
