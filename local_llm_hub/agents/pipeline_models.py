"""Data models for agent pipelines (agent loops / model chains)."""

import uuid
from datetime import datetime, timezone
from typing import List

from pydantic import BaseModel, Field


class PipelineStep(BaseModel):
    """One agent step within a pipeline."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = Field(..., description="Step label, e.g. 'Researcher'")
    provider: str = Field(..., description="Provider key (e.g. ollama-local)")
    model: str = Field(..., description="Model name (e.g. llama3:latest)")
    system_prompt: str = Field(
        "You are a helpful assistant.",
        description="System prompt injected before the user input at this step.",
    )
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(2048, ge=1)
    pass_full_history: bool = Field(
        False,
        description=(
            "If True, all previous steps' outputs are sent as context. "
            "If False, only the immediately preceding step's output is passed."
        ),
    )
    # Resource attachments (IDs from ResourceStore)
    rag_indexes: List[str] = Field(
        default_factory=list,
        description="RAGIndex IDs to inject as context before this step.",
    )
    mcp_servers: List[str] = Field(
        default_factory=list,
        description="MCPServer IDs whose tools are made available to this step.",
    )


class Pipeline(BaseModel):
    """Named, ordered sequence of agent steps with optional looping."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str = Field(..., description="Pipeline name")
    description: str = Field("", description="What this pipeline does")
    steps: List[PipelineStep] = Field(default_factory=list)
    loop_count: int = Field(1, ge=1, le=20, description="How many times to loop through all steps")
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class PipelineStore(BaseModel):
    """Root container for persisted pipelines."""

    pipelines: List[Pipeline] = Field(default_factory=list)
