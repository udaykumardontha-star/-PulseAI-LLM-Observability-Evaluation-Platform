from datetime import datetime

from pydantic import BaseModel, Field


class PromptVersionCreate(BaseModel):
    project: str = "demo"
    name: str
    template: str
    notes: str | None = None


class PromptVersionOut(PromptVersionCreate):
    id: str
    version: int
    avg_score: float
    created_at: datetime

    model_config = {"from_attributes": True}


class EvalExampleIn(BaseModel):
    input: str
    expected_output: str
    metadata: dict = Field(default_factory=dict)


class DatasetCreate(BaseModel):
    project: str = "demo"
    name: str
    examples: list[EvalExampleIn]


class DatasetOut(BaseModel):
    id: str
    project: str
    name: str
    created_at: datetime
    examples: list[EvalExampleIn] = Field(default_factory=list)


class EvalRunCreate(BaseModel):
    project: str = "demo"
    prompt_version_id: str
    dataset_id: str


class EvalRunOut(BaseModel):
    id: str
    project: str
    prompt_version_id: str
    dataset_id: str
    status: str
    exact_match: float
    semantic_similarity: float
    judge_score: float
    total_score: float
    total_examples: int
    optimizer_suggestion: str | None = None
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}
