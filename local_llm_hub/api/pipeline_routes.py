"""Pipeline CRUD and streaming execution API routes."""

import logging
import pathlib

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agents.pipeline_models import Pipeline, PipelineStore
from services.model_manager import ModelManager
from services.pipeline_runner import PipelineRunner

logger = logging.getLogger(__name__)

_STORE_FILE = pathlib.Path("pipelines.json")


# ── Persistence helpers ──────────────────────────────────────────────────────

def _load() -> PipelineStore:
    if not _STORE_FILE.exists():
        return PipelineStore()
    try:
        return PipelineStore.model_validate_json(
            _STORE_FILE.read_text(encoding="utf-8")
        )
    except Exception as e:
        logger.error("Failed to read pipelines.json: %s", e)
        return PipelineStore()


def _save(store: PipelineStore) -> None:
    _STORE_FILE.write_text(store.model_dump_json(indent=2), encoding="utf-8")


# ── Request models ───────────────────────────────────────────────────────────

class RunRequest(BaseModel):
    input: str


class InlineRunRequest(BaseModel):
    pipeline: Pipeline
    input: str


# ── Route factory ────────────────────────────────────────────────────────────

def create_pipeline_routes(model_manager: ModelManager) -> APIRouter:
    router = APIRouter()
    runner = PipelineRunner()

    # ── CRUD ─────────────────────────────────────────────────────────────

    @router.get("/api/pipelines")
    async def list_pipelines():
        """List all saved pipelines."""
        store = _load()
        return {"pipelines": [p.model_dump() for p in store.pipelines]}

    @router.post("/api/pipelines", status_code=201)
    async def save_pipeline(pipeline: Pipeline):
        """Create or update a pipeline (matched by id)."""
        store = _load()
        store.pipelines = [p for p in store.pipelines if p.id != pipeline.id]
        store.pipelines.append(pipeline)
        _save(store)
        return {"ok": True, "id": pipeline.id}

    @router.delete("/api/pipelines/{pipeline_id}")
    async def delete_pipeline(pipeline_id: str):
        """Delete a pipeline by id."""
        store = _load()
        before = len(store.pipelines)
        store.pipelines = [p for p in store.pipelines if p.id != pipeline_id]
        if len(store.pipelines) == before:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        _save(store)
        return {"ok": True}

    # ── Execution ─────────────────────────────────────────────────────────

    @router.post("/api/pipelines/run-inline")
    async def run_pipeline_inline(req: InlineRunRequest):
        """
        Run a pipeline definition without saving it first (live preview / testing).
        Body: { pipeline: {...}, input: "..." }
        """
        async def gen():
            async for chunk in runner.run_stream(req.pipeline, req.input, model_manager):
                yield chunk

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.post("/api/pipelines/{pipeline_id}/run")
    async def run_saved_pipeline(pipeline_id: str, req: RunRequest):
        """Run a previously saved pipeline by id."""
        store = _load()
        pipeline = next((p for p in store.pipelines if p.id == pipeline_id), None)
        if pipeline is None:
            raise HTTPException(status_code=404, detail="Pipeline not found")

        async def gen():
            async for chunk in runner.run_stream(pipeline, req.input, model_manager):
                yield chunk

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    return router
