import asyncio
import math
from collections import Counter
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import EvalDataset, EvalRun, EvalRunResult, PromptVersion
from app.services.claude import judge_with_claude, suggest_prompt


def render_prompt(template: str, input_text: str) -> str:
    return template.replace("{{input}}", input_text).replace("{input}", input_text)


def simulated_llm_response(rendered_prompt: str) -> str:
    # The demo runner intentionally avoids calling paid inference APIs.
    tail = rendered_prompt.strip().splitlines()[-1] if rendered_prompt.strip() else rendered_prompt
    return f"{tail}".strip()


def cosine_similarity(a: str, b: str) -> float:
    ca = Counter(a.lower().split())
    cb = Counter(b.lower().split())
    if not ca or not cb:
        return 0
    terms = set(ca) | set(cb)
    dot = sum(ca[t] * cb[t] for t in terms)
    norm_a = math.sqrt(sum(v * v for v in ca.values()))
    norm_b = math.sqrt(sum(v * v for v in cb.values()))
    return round(dot / (norm_a * norm_b), 4) if norm_a and norm_b else 0


async def run_eval(db: Session, eval_run_id: str) -> None:
    run = db.get(EvalRun, eval_run_id)
    if not run:
        return
    run.status = "running"
    db.commit()

    prompt_version = db.get(PromptVersion, run.prompt_version_id)
    dataset = db.get(EvalDataset, run.dataset_id)
    if not prompt_version or not dataset:
        run.status = "failed"
        db.commit()
        return

    exact_scores: list[float] = []
    semantic_scores: list[float] = []
    judge_scores: list[float] = []
    failures: list[dict] = []

    for example in dataset.examples:
        rendered = render_prompt(prompt_version.template, example.input)
        actual = simulated_llm_response(rendered)
        exact = 1.0 if actual.strip().lower() == example.expected_output.strip().lower() else 0.0
        semantic = cosine_similarity(actual, example.expected_output)
        judge, reasoning = await judge_with_claude(rendered, example.expected_output, actual)
        normalized_judge = judge / 10

        exact_scores.append(exact)
        semantic_scores.append(semantic)
        judge_scores.append(normalized_judge)
        if exact < 1 and semantic < 0.8:
            failures.append(
                {
                    "input": example.input,
                    "expected": example.expected_output,
                    "actual": actual,
                    "semantic_similarity": semantic,
                }
            )

        db.add(
            EvalRunResult(
                eval_run_id=run.id,
                example_id=example.id,
                rendered_prompt=rendered,
                actual_output=actual,
                exact_match=exact,
                semantic_similarity=semantic,
                judge_score=normalized_judge,
                judge_reasoning=reasoning,
            )
        )

    count = max(1, len(exact_scores))
    run.exact_match = round(sum(exact_scores) / count, 4)
    run.semantic_similarity = round(sum(semantic_scores) / count, 4)
    run.judge_score = round(sum(judge_scores) / count, 4)
    run.total_score = round(
        (run.exact_match * 0.25) + (run.semantic_similarity * 0.35) + (run.judge_score * 0.4),
        4,
    )
    run.total_examples = len(exact_scores)
    run.optimizer_suggestion = await suggest_prompt(prompt_version.template, failures)
    run.status = "completed"
    run.completed_at = datetime.utcnow()
    prompt_version.avg_score = run.total_score
    db.commit()


def run_eval_sync(db: Session, eval_run_id: str) -> None:
    asyncio.run(run_eval(db, eval_run_id))
