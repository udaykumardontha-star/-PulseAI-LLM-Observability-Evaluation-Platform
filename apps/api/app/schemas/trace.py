from datetime import datetime

from pydantic import BaseModel, Field


class TraceCreate(BaseModel):
    id: str | None = None
    project: str
    name: str = "llm_call"
    prompt: str
    response: str | None = None
    model: str = "unknown"
    provider: str = "unknown"
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0
    latency_ms: float = 0
    status: str = "success"
    error: str | None = None
    session_id: str | None = None
    user_id: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)
    started_at: datetime


class TraceOut(TraceCreate):
    id: str
    metadata: dict = Field(
        default_factory=dict,
        validation_alias="metadata_json",
        serialization_alias="metadata",
    )
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}
