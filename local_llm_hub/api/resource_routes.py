"""REST endpoints for RAG indexes and MCP servers."""

import json
import logging
import pathlib

from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from resources.resource_models import RAGDocument, RAGIndex, MCPServer, ResourceStore
from resources import rag_manager, mcp_client
from services.model_manager import ModelManager

logger = logging.getLogger(__name__)

_STORE_FILE = pathlib.Path("resources.json")


# ── Persistence ────────────────────────────────────────────────────────────────

def _load() -> ResourceStore:
    if not _STORE_FILE.exists():
        return ResourceStore()
    try:
        return ResourceStore.model_validate_json(
            _STORE_FILE.read_text(encoding="utf-8")
        )
    except Exception as e:
        logger.error("Failed to read resources.json: %s", e)
        return ResourceStore()


def _save(store: ResourceStore) -> None:
    _STORE_FILE.write_text(store.model_dump_json(indent=2), encoding="utf-8")


def _find_rag(store: ResourceStore, idx_id: str) -> RAGIndex:
    for r in store.rag_indexes:
        if r.id == idx_id:
            return r
    raise HTTPException(status_code=404, detail="RAG index not found")


def _find_mcp(store: ResourceStore, srv_id: str) -> MCPServer:
    for s in store.mcp_servers:
        if s.id == srv_id:
            return s
    raise HTTPException(status_code=404, detail="MCP server not found")


# ── Route factory ──────────────────────────────────────────────────────────────

def create_resource_routes(model_manager: ModelManager) -> APIRouter:
    router = APIRouter()

    # ── RAG ───────────────────────────────────────────────────────────────

    @router.get("/api/resources/rag")
    async def list_rag():
        store = _load()
        return {"rag_indexes": [r.model_dump() for r in store.rag_indexes]}

    @router.post("/api/resources/rag", status_code=201)
    async def create_rag(index: RAGIndex):
        store = _load()
        store.rag_indexes = [r for r in store.rag_indexes if r.id != index.id]
        store.rag_indexes.append(index)
        _save(store)
        return {"ok": True, "id": index.id}

    @router.delete("/api/resources/rag/{idx_id}")
    async def delete_rag(idx_id: str):
        store = _load()
        if not any(r.id == idx_id for r in store.rag_indexes):
            raise HTTPException(status_code=404, detail="Not found")
        store.rag_indexes = [r for r in store.rag_indexes if r.id != idx_id]
        rag_manager.delete_index_data(idx_id)
        _save(store)
        return {"ok": True}

    @router.post("/api/resources/rag/{idx_id}/upload")
    async def upload_doc(idx_id: str, file: UploadFile = File(...)):
        store = _load()
        idx = _find_rag(store, idx_id)
        content  = await file.read()
        filename = file.filename or "document.txt"
        size = rag_manager.save_document(idx_id, filename, content)
        doc  = RAGDocument(filename=filename, size=size)
        idx.documents = [d for d in idx.documents if d.filename != filename]
        idx.documents.append(doc)
        idx.status = "empty"
        _save(store)
        return {"ok": True, "doc_id": doc.id, "filename": filename, "size": size}

    @router.delete("/api/resources/rag/{idx_id}/docs/{doc_id}")
    async def remove_doc(idx_id: str, doc_id: str):
        store = _load()
        idx = _find_rag(store, idx_id)
        if not any(d.id == doc_id for d in idx.documents):
            raise HTTPException(status_code=404, detail="Document not found")
        idx.documents = [d for d in idx.documents if d.id != doc_id]
        idx.status = "empty"
        _save(store)
        return {"ok": True}

    @router.post("/api/resources/rag/{idx_id}/build")
    async def build_rag(idx_id: str):
        """Stream SSE progress while building the vector index."""
        store = _load()
        idx = _find_rag(store, idx_id)
        if not idx.documents:
            raise HTTPException(status_code=400, detail="No documents to index")

        provider = model_manager.get_provider_by_name(idx.embedding_provider)
        if not provider:
            raise HTTPException(
                status_code=400,
                detail=f"Provider '{idx.embedding_provider}' not found or offline",
            )
        base_url = provider.base_url

        async def gen():
            progress_msgs: list = []

            def on_progress(msg: str) -> None:
                progress_msgs.append(msg)

            idx.status = "indexing"
            _save(store)
            yield f"data: {json.dumps({'type': 'progress', 'message': 'Starting indexing…'})}\n\n"

            count, err = await rag_manager.build_index(idx, base_url, on_progress)

            for msg in progress_msgs:
                yield f"data: {json.dumps({'type': 'progress', 'message': msg})}\n\n"

            if err:
                idx.status = "error"
                idx.error  = err
                _save(store)
                yield f"data: {json.dumps({'type': 'error', 'message': err})}\n\n"
            else:
                idx.status      = "ready"
                idx.chunk_count = count
                idx.error       = ""
                _save(store)
                yield f"data: {json.dumps({'type': 'done', 'chunk_count': count})}\n\n"

        return StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ── MCP ───────────────────────────────────────────────────────────────

    @router.get("/api/resources/mcp")
    async def list_mcp():
        store = _load()
        return {"mcp_servers": [s.model_dump() for s in store.mcp_servers]}

    @router.post("/api/resources/mcp", status_code=201)
    async def create_mcp(server: MCPServer):
        store = _load()
        store.mcp_servers = [s for s in store.mcp_servers if s.id != server.id]
        store.mcp_servers.append(server)
        _save(store)
        return {"ok": True, "id": server.id}

    @router.delete("/api/resources/mcp/{srv_id}")
    async def delete_mcp(srv_id: str):
        store = _load()
        if not any(s.id == srv_id for s in store.mcp_servers):
            raise HTTPException(status_code=404, detail="Not found")
        store.mcp_servers = [s for s in store.mcp_servers if s.id != srv_id]
        _save(store)
        return {"ok": True}

    @router.post("/api/resources/mcp/{srv_id}/connect")
    async def connect_mcp(srv_id: str):
        store = _load()
        srv = _find_mcp(store, srv_id)
        tools, err = await mcp_client.discover_tools(srv)
        if err:
            srv.status = "error"
            srv.error  = err
            srv.tools  = []
        else:
            srv.status = "connected"
            srv.error  = ""
            srv.tools  = tools
        _save(store)
        return {
            "ok": not bool(err),
            "tools_count": len(tools),
            "error": err,
            "tools": [t.model_dump() for t in tools],
        }

    class ToolCallRequest(BaseModel):
        tool_name: str
        arguments: dict = {}

    @router.post("/api/resources/mcp/{srv_id}/call")
    async def call_mcp_tool(srv_id: str, req: ToolCallRequest):
        store = _load()
        srv = _find_mcp(store, srv_id)
        result, err = await mcp_client.call_tool(srv, req.tool_name, req.arguments)
        if err:
            raise HTTPException(status_code=500, detail=err)
        return {"result": result}

    return router
