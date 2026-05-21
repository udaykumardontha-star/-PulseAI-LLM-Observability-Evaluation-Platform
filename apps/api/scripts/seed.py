from datetime import datetime, timedelta
import random
from uuid import uuid4

from app.core.db import SessionLocal, init_db
from app.models import EvalDataset, EvalExample, PromptVersion, Trace
from app.services.costs import estimate_cost_usd

PROJECTS = ["checkout-ai", "support-copilot", "docs-assistant"]
MODELS = ["gpt-4o-mini", "gpt-4o", "claude-3-5-sonnet", "claude-3-haiku"]
TAGS = ["production", "staging", "agent", "rag", "tool-call"]


def main(total: int = 50_000) -> None:
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(Trace).count()
        if existing:
            print(f"Seed skipped: {existing} traces already exist.")
            return

        now = datetime.utcnow()
        batch: list[Trace] = []
        for idx in range(total):
            model = random.choice(MODELS)
            input_tokens = random.randint(80, 2200)
            output_tokens = random.randint(20, 900)
            status = "error" if random.random() < 0.035 else "success"
            started_at = now - timedelta(minutes=random.randint(0, 60 * 24 * 45))
            latency = max(120, random.gauss(850, 320))
            if random.random() < 0.025:
                latency *= random.uniform(3, 7)
            batch.append(
                Trace(
                    id=str(uuid4()),
                    project=random.choice(PROJECTS),
                    name=random.choice(["chat_completion", "rerank", "summarize", "classify"]),
                    prompt=(
                        f"User asks about invoice #{idx}: summarize account state and next action."
                    ),
                    response=(
                        None
                        if status == "error"
                        else "Here is the account summary and recommended action."
                    ),
                    model=model,
                    provider="openai" if model.startswith("gpt") else "anthropic",
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=input_tokens + output_tokens,
                    cost_usd=estimate_cost_usd(model, input_tokens, output_tokens),
                    latency_ms=round(latency, 2),
                    status=status,
                    error="rate_limit" if status == "error" else None,
                    session_id=f"sess-{random.randint(1, 9000)}",
                    user_id=f"user-{random.randint(1, 1200)}",
                    tags=random.sample(TAGS, k=random.randint(1, 3)),
                    metadata_json={"region": random.choice(["us", "eu", "apac"])},
                    started_at=started_at,
                )
            )
            if len(batch) == 1000:
                db.bulk_save_objects(batch)
                db.commit()
                print(f"Inserted {idx + 1}/{total}")
                batch.clear()
        if batch:
            db.bulk_save_objects(batch)
            db.commit()

        prompt = PromptVersion(
            project="support-copilot",
            name="refund-policy-answer",
            version=1,
            template="Answer the user with policy citations.\nUser: {{input}}\nAnswer:",
            notes="Seed prompt for Prompt Lab demo.",
        )
        dataset = EvalDataset(project="support-copilot", name="refund policy smoke test")
        dataset.examples = [
            EvalExample(
                input="Can I refund after 31 days?",
                expected_output="Refunds are available within 30 days.",
            ),
            EvalExample(
                input="Do I need a receipt?",
                expected_output="A receipt or order ID is required.",
            ),
            EvalExample(
                input="Can sale items be refunded?",
                expected_output="Final sale items are not refundable.",
            ),
        ]
        db.add_all([prompt, dataset])
        db.commit()
        print("Seed complete.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
