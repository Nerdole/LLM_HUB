"""Pydantic models for RAG indexes and MCP servers."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class RAGDocument(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    filename: str
    size: int = 0
    added_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class RAGIndex(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str
    description: str = ""
    embedding_provider: str = "ollama-local"
    embedding_model: str = "nomic-embed-text"
    chunk_size: int = Field(500, ge=100, le=4000)
    chunk_overlap: int = Field(50, ge=0, le=500)
    top_k: int = Field(5, ge=1, le=20)
    documents: List[RAGDocument] = Field(default_factory=list)
    chunk_count: int = 0
    status: str = "empty"   # empty | indexing | ready | error
    error: str = ""
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class MCPTool(BaseModel):
    name: str
    description: str = ""
    input_schema: Dict[str, Any] = Field(default_factory=dict)


class MCPServer(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str
    description: str = ""
    transport: str = "http_sse"   # http_sse | stdio
    url: str = ""
    command: str = ""
    args: List[str] = Field(default_factory=list)
    tools: List[MCPTool] = Field(default_factory=list)
    status: str = "disconnected"  # disconnected | connected | error
    error: str = ""
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class ResourceStore(BaseModel):
    rag_indexes: List[RAGIndex] = Field(default_factory=list)
    mcp_servers: List[MCPServer] = Field(default_factory=list)
