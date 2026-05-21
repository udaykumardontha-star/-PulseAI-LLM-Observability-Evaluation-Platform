# pulseai-sdk

```bash
pip install pulseai-sdk
```

```python
from pulseai import trace, configure

configure(api_key="dev-key", endpoint="http://localhost:8000")

@trace(project="my-app", tags=["production"])
def call_llm(prompt):
    return openai.chat.completions.create(...)
```

The decorator records prompt, response, model, token usage, latency, estimated cost, session ID,
user ID, tags, and errors. Events are pushed to PulseAI in a background thread so request handlers
do not block on telemetry.
