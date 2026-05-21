# PulseAI API

FastAPI serves interactive OpenAPI documentation at:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Core Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/traces` | Ingest SDK trace events. Requires `X-PulseAI-Key`. |
| `GET` | `/api/traces` | Filter traces by project, user, tag, prompt search, and limit. |
| `GET` | `/api/sessions/{session_id}` | Replay all LLM calls in one session by timestamp. |
| `GET` | `/api/metrics/summary` | Aggregate count, token, cost, latency, and error metrics. |
| `GET` | `/api/metrics/timeseries` | Day-level time series for dashboard charts. |
| `GET` | `/api/metrics/breakdown?by=project` | Cost/token breakdown by project, model, or user. |
| `POST` | `/api/prompts` | Create a prompt version. |
| `GET` | `/api/prompts` | List prompt versions. |
| `POST` | `/api/datasets` | Create an eval dataset of input/expected pairs. |
| `POST` | `/api/eval-runs` | Run exact match, semantic similarity, and Claude judge scoring. |
| `GET` | `/api/eval-runs` | List recent evaluation runs and optimizer suggestions. |

## Trace Payload

```json
{
  "project": "support-copilot",
  "name": "chat_completion",
  "prompt": "Summarize the refund policy",
  "response": "Refunds are available within 30 days.",
  "model": "claude-3-5-sonnet",
  "provider": "anthropic",
  "input_tokens": 120,
  "output_tokens": 42,
  "total_tokens": 162,
  "cost_usd": 0.001,
  "latency_ms": 840,
  "status": "success",
  "session_id": "sess-123",
  "user_id": "user-456",
  "tags": ["production"],
  "metadata": { "region": "us" },
  "started_at": "2026-05-21T00:00:00Z"
}
```
