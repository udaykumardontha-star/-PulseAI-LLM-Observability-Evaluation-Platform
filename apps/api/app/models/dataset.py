from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class EvalDataset(Base):
    __tablename__ = "eval_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project: Mapped[str] = mapped_column(String(120), index=True)
    name: Mapped[str] = mapped_column(String(160), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    examples: Mapped[list["EvalExample"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class EvalExample(Base):
    __tablename__ = "eval_examples"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("eval_datasets.id", ondelete="CASCADE"))
    input: Mapped[str] = mapped_column(Text)
    expected_output: Mapped[str] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    dataset: Mapped[EvalDataset] = relationship(back_populates="examples")


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project: Mapped[str] = mapped_column(String(120), index=True)
    prompt_version_id: Mapped[str] = mapped_column(ForeignKey("prompt_versions.id"))
    dataset_id: Mapped[str] = mapped_column(ForeignKey("eval_datasets.id"))
    status: Mapped[str] = mapped_column(String(40), default="queued")
    exact_match: Mapped[float] = mapped_column(Float, default=0)
    semantic_similarity: Mapped[float] = mapped_column(Float, default=0)
    judge_score: Mapped[float] = mapped_column(Float, default=0)
    total_score: Mapped[float] = mapped_column(Float, default=0)
    total_examples: Mapped[int] = mapped_column(Integer, default=0)
    optimizer_suggestion: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvalRunResult(Base):
    __tablename__ = "eval_run_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    eval_run_id: Mapped[str] = mapped_column(ForeignKey("eval_runs.id", ondelete="CASCADE"))
    example_id: Mapped[str] = mapped_column(ForeignKey("eval_examples.id"))
    rendered_prompt: Mapped[str] = mapped_column(Text)
    actual_output: Mapped[str] = mapped_column(Text)
    exact_match: Mapped[float] = mapped_column(Float, default=0)
    semantic_similarity: Mapped[float] = mapped_column(Float, default=0)
    judge_score: Mapped[float] = mapped_column(Float, default=0)
    judge_reasoning: Mapped[str] = mapped_column(Text, default="")
