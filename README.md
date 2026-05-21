# PulseAI

PulseAI is an open-source LLM observability platform with a built-in evaluation and prompt optimization engine. It is shaped like LangSmith for tracing, then adds a Prompt Lab for versioning prompts, running eval datasets, and asking Claude to explain failures and suggest improvements.

## Architecture

```
apps/web        Next.js 14, Tailwind, shadcn-style components, Recharts, Monaco Editor
apps/api        FastAPI, SQLAlchemy, Celery, Redis, Claude eval service
sdk             publishable pulseai-sdk Python package
infra/postgres  TimescaleDB bootstrap SQL
docs            API notes and operating docs
```

The SDK decorates application code, captures LLM metadata, and sends traces asynchronously to FastAPI. FastAPI stores traces in PostgreSQL with TimescaleDB enabled for time-series metrics. Celery runs anomaly monitors for latency spikes and sends Slack/email alerts when webhooks or SMTP settings are configured. The web app shows observability dashboards and the Prompt Lab.

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

Open:

- Web dashboard: `http://localhost:3000`
- FastAPI docs: `http://localhost:8000/docs`

Seed 50,000 demo traces:

```bash
docker compose exec api python scripts/seed.py
```

## SDK Usage

```bash
pip install pulseai-sdk
```

```python
from pulseai import configure, set_context, trace

configure(endpoint="http://localhost:8000", api_key="dev-key")
set_context(session_id="sess-123", user_id="user-456")

@trace(project="my-app", tags=["production"])
def call_llm(prompt):
    return openai.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
    )
```

Captured fields include prompt, response, model, provider, token usage, latency, cost, session ID, user ID, tags, metadata, and errors. The sender runs in a background thread so telemetry does not block request handlers.

## Observability Dashboard

- Real-time graphs for token usage, cost/day, latency, and error rate
- Session replay endpoint for per-call timing across a conversation
- Cost breakdown by project, model, user, and date range
- Filterable trace table with prompt search, user filters, tags, and status
- Celery anomaly checks with Slack webhook and SMTP email notification support

## Prompt Lab

Prompt Lab supports:

- Monaco Editor prompt authoring with `{{input}}` variables
- JSON eval datasets of `{ "input": "...", "expected_output": "..." }`
- Exact match scoring
- Semantic similarity scoring through cosine similarity
- LLM-as-judge scoring with Claude when `CLAUDE_API_KEY` is set
- Side-by-side metric comparison for prompt versions
- Claude-powered optimizer suggestions with deterministic local fallbacks

## Screenshot Descriptions

- Dashboard overview: four KPI tiles show total traces, token volume, estimated cost, and average latency. Below them, Recharts plots token/cost trends and latency/error movements.
- Trace explorer: a dense searchable table shows project, prompt preview, model, latency, cost, and success/error status badges.
- Prompt Lab: the left panel uses Monaco for prompt editing, the adjacent panel accepts eval dataset JSON, and the right comparison panel displays exact, semantic, judge, and total scores with optimizer advice.

## Demo Benchmark Numbers

Synthetic seed data target: 50,000 traces across 3 projects and 4 model families.

| Operation | Demo target |
| --- | ---: |
| Bulk seed insert | 50k traces in 60-120 seconds on a laptop Docker setup |
| Dashboard summary query | < 250 ms with TimescaleDB hypertable |
| Trace search, latest 100 | < 150 ms for indexed project/session/user filters |
| Eval run, 10 examples without Claude key | < 2 seconds |
| Eval run, 10 examples with Claude judge | dominated by Claude API latency |

These are baseline targets for the included local stack, not audited production benchmarks.

## API Docs

See [docs/api.md](docs/api.md) or run the server and visit `http://localhost:8000/docs`.

## Development

```bash
# API
cd apps/api
pip install .[dev]
uvicorn app.main:app --reload

# Web
cd apps/web
npm install
npm run dev

# SDK
cd sdk
pip install -e .
python -m build
```

## Environment

Key variables:

- `DATABASE_URL`
- `REDIS_URL`
- `PULSEAI_API_KEY`
- `CLAUDE_API_KEY`
- `SLACK_WEBHOOK_URL`
- `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `ALERT_EMAIL_TO`

## License

Apache-2.0
