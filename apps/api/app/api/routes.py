from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import case, desc, func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_api_key
from app.core.db import SessionLocal, get_db
from app.models import EvalDataset, EvalExample, EvalRun, PromptVersion, Trace
from app.schemas.prompt import (
    DatasetCreate,
    DatasetOut,
    EvalRunCreate,
    EvalRunOut,
    PromptVersionCreate,
    PromptVersionOut,
)
from app.schemas.trace import TraceCreate, TraceOut
from app.services.evaluation import run_eval

router = APIRouter()


async def run_eval_background(eval_run_id: str) -> None:
    db = SessionLocal()
    try:
        await run_eval(db, eval_run_id)
    finally:
        db.close()


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "pulseai-api"}


@router.post("/traces", response_model=TraceOut, dependencies=[Depends(require_api_key)])
def ingest_trace(payload: TraceCreate, db: Session = Depends(get_db)) -> Trace:
    trace = Trace(
        id=payload.id or str(uuid4()),
        project=payload.project,
        name=payload.name,
        prompt=payload.prompt,
        response=payload.response,
        model=payload.model,
        provider=payload.provider,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        total_tokens=payload.total_tokens or payload.input_tokens + payload.output_tokens,
        cost_usd=payload.cost_usd,
        latency_ms=payload.latency_ms,
        status=payload.status,
        error=payload.error,
        session_id=payload.session_id,
        user_id=payload.user_id,
        tags=payload.tags,
        metadata_json=payload.metadata,
        started_at=payload.started_at,
    )
    db.add(trace)
    db.commit()
    db.refresh(trace)
    return trace


@router.get("/traces", response_model=list[TraceOut])
def list_traces(
    project: str | None = None,
    user_id: str | None = None,
    tag: str | None = None,
    q: str | None = None,
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
) -> list[Trace]:
    stmt = select(Trace).order_by(desc(Trace.started_at)).limit(limit)
    if project:
        stmt = stmt.where(Trace.project == project)
    if user_id:
        stmt = stmt.where(Trace.user_id == user_id)
    if tag:
        stmt = stmt.where(Trace.tags.contains([tag]))
    if q:
        stmt = stmt.where(Trace.prompt.ilike(f"%{q}%"))
    return list(db.scalars(stmt))


@router.get("/sessions/{session_id}", response_model=list[TraceOut])
def session_replay(session_id: str, db: Session = Depends(get_db)) -> list[Trace]:
    stmt = select(Trace).where(Trace.session_id == session_id).order_by(Trace.started_at.asc())
    return list(db.scalars(stmt))


@router.get("/metrics/summary")
def metrics_summary(
    project: str | None = None,
    days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
) -> dict:
    since = datetime.utcnow() - timedelta(days=days)
    stmt = select(
        func.count(Trace.id),
        func.coalesce(func.sum(Trace.total_tokens), 0),
        func.coalesce(func.sum(Trace.cost_usd), 0),
        func.coalesce(func.avg(Trace.latency_ms), 0),
        func.coalesce(func.sum(case((Trace.status == "error", 1), else_=0)), 0),
    ).where(Trace.started_at >= since)
    if project:
        stmt = stmt.where(Trace.project == project)
    count, tokens, cost, avg_latency, errors = db.execute(stmt).one()
    return {
        "trace_count": count,
        "total_tokens": int(tokens),
        "cost_usd": round(float(cost), 4),
        "avg_latency_ms": round(float(avg_latency), 2),
        "error_rate": round((errors / count) if count else 0, 4),
    }


@router.get("/metrics/timeseries")
def metrics_timeseries(
    days: int = Query(default=14, ge=1, le=90),
    db: Session = Depends(get_db),
) -> list[dict]:
    since = datetime.utcnow() - timedelta(days=days)
    bucket = func.date_trunc("day", Trace.started_at).label("day")
    stmt = (
        select(
            bucket,
            func.count(Trace.id).label("traces"),
            func.coalesce(func.sum(Trace.total_tokens), 0).label("tokens"),
            func.coalesce(func.sum(Trace.cost_usd), 0).label("cost"),
            func.coalesce(func.avg(Trace.latency_ms), 0).label("latency"),
            func.coalesce(func.sum(case((Trace.status == "error", 1), else_=0)), 0).label("errors"),
        )
        .where(Trace.started_at >= since)
        .group_by(bucket)
        .order_by(bucket)
    )
    rows = db.execute(stmt).all()
    return [
        {
            "date": row.day.date().isoformat(),
            "traces": row.traces,
            "tokens": int(row.tokens),
            "cost": round(float(row.cost), 4),
            "latency": round(float(row.latency), 2),
            "errorRate": round((row.errors / row.traces) if row.traces else 0, 4),
        }
        for row in rows
    ]


@router.get("/metrics/breakdown")
def metrics_breakdown(
    by: str = Query(default="project", pattern="^(project|model|user)$"),
    db: Session = Depends(get_db),
) -> list[dict]:
    column = {"project": Trace.project, "model": Trace.model, "user": Trace.user_id}[by]
    stmt = (
        select(
            column.label("name"),
            func.sum(Trace.cost_usd),
            func.sum(Trace.total_tokens),
            func.count(Trace.id),
        )
        .group_by(column)
        .order_by(desc(func.sum(Trace.cost_usd)))
        .limit(20)
    )
    return [
        {
            "name": row.name or "unknown",
            "cost": round(float(row[1] or 0), 4),
            "tokens": int(row[2] or 0),
            "traces": row[3],
        }
        for row in db.execute(stmt).all()
    ]


@router.post("/prompts", response_model=PromptVersionOut)
def create_prompt(payload: PromptVersionCreate, db: Session = Depends(get_db)) -> PromptVersion:
    latest = db.scalar(
        select(func.max(PromptVersion.version)).where(
            PromptVersion.project == payload.project,
            PromptVersion.name == payload.name,
        )
    )
    prompt = PromptVersion(
        project=payload.project,
        name=payload.name,
        version=(latest or 0) + 1,
        template=payload.template,
        notes=payload.notes,
    )
    db.add(prompt)
    db.commit()
    db.refresh(prompt)
    return prompt


@router.get("/prompts", response_model=list[PromptVersionOut])
def list_prompts(project: str | None = None, db: Session = Depends(get_db)) -> list[PromptVersion]:
    stmt = select(PromptVersion).order_by(desc(PromptVersion.created_at))
    if project:
        stmt = stmt.where(PromptVersion.project == project)
    return list(db.scalars(stmt))


@router.post("/datasets", response_model=DatasetOut)
def create_dataset(payload: DatasetCreate, db: Session = Depends(get_db)) -> dict:
    dataset = EvalDataset(project=payload.project, name=payload.name)
    dataset.examples = [
        EvalExample(input=e.input, expected_output=e.expected_output, metadata_json=e.metadata)
        for e in payload.examples
    ]
    db.add(dataset)
    db.commit()
    db.refresh(dataset)
    return {
        "id": dataset.id,
        "project": dataset.project,
        "name": dataset.name,
        "created_at": dataset.created_at,
        "examples": [
            {"input": e.input, "expected_output": e.expected_output, "metadata": e.metadata_json}
            for e in dataset.examples
        ],
    }


@router.get("/datasets", response_model=list[DatasetOut])
def list_datasets(db: Session = Depends(get_db)) -> list[dict]:
    datasets = db.scalars(select(EvalDataset).options(selectinload(EvalDataset.examples))).all()
    return [
        {
            "id": d.id,
            "project": d.project,
            "name": d.name,
            "created_at": d.created_at,
            "examples": [
                {
                    "input": e.input,
                    "expected_output": e.expected_output,
                    "metadata": e.metadata_json,
                }
                for e in d.examples
            ],
        }
        for d in datasets
    ]


@router.post("/eval-runs", response_model=EvalRunOut)
async def create_eval_run(
    payload: EvalRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> EvalRun:
    run = EvalRun(
        project=payload.project,
        prompt_version_id=payload.prompt_version_id,
        dataset_id=payload.dataset_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(run_eval_background, run.id)
    return run


@router.get("/eval-runs", response_model=list[EvalRunOut])
def list_eval_runs(db: Session = Depends(get_db)) -> list[EvalRun]:
    return list(db.scalars(select(EvalRun).order_by(desc(EvalRun.created_at)).limit(50)))
