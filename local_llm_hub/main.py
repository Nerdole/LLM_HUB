import logging
import json
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
import httpx

from config.config_manager import ConfigManager
from services.model_manager import ModelManager
from api.config_routes import create_config_routes
from api.pipeline_routes import create_pipeline_routes
from api.resource_routes import create_resource_routes

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize configuration
config_manager = ConfigManager("config.json")
config = config_manager.load_or_default()

# Initialize ModelManager with loaded configuration
manager = ModelManager(config)

# Create FastAPI app
app = FastAPI(title="LLM Hub", version="1.0.0")

# Setup templates
templates = Jinja2Templates(directory="templates")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.system.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include configuration routes
config_router = create_config_routes(config_manager, manager)
app.include_router(config_router)

# Include pipeline routes
pipeline_router = create_pipeline_routes(manager)
app.include_router(pipeline_router)

# Include resource routes (RAG + MCP)
resource_router = create_resource_routes(manager)
app.include_router(resource_router)

# ==================== ORIGINAL ENDPOINTS ====================

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    """Main dashboard page."""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/api/scan")
async def scan():
    """Scan environment for available providers and models."""
    return await manager.scan_environment()

@app.get("/api/debug/ollama")
async def debug_ollama():
    """Debug endpoint for Ollama connectivity (only available when debug mode is enabled)."""
    if not config.system.enable_debug:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Debug endpoints are disabled. Enable debug mode in settings.")
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            root_resp = await client.get("http://localhost:11434/")
            tags_resp = await client.get("http://localhost:11434/api/tags")
            return {
                "root_status": root_resp.status_code,
                "tags_status": tags_resp.status_code,
                "tags_data": tags_resp.json() if tags_resp.status_code == 200 else None,
            }
        except Exception as e:
            return {"error": str(e)}

# ==================== CHAT ENDPOINTS ====================

@app.post("/api/chat")
async def chat(request: Request):
    """Send a single chat request to a model and get a full response."""
    body = await request.json()
    provider_name = body.get("provider")
    model = body.get("model")
    messages = body.get("messages", [])

    provider = manager.get_provider_by_name(provider_name)
    if not provider:
        return {"error": f"Provider '{provider_name}' not found"}

    response = await provider.chat(model, messages)
    return {"response": response}


@app.post("/api/chat/stream")
async def chat_stream_endpoint(request: Request):
    """Stream a chat response from a model using Server-Sent Events."""
    body = await request.json()
    provider_name = body.get("provider")
    model = body.get("model")
    messages = body.get("messages", [])

    provider = manager.get_provider_by_name(provider_name)
    if not provider:
        async def error_gen():
            yield f"data: {json.dumps({'error': f'Provider not found: {provider_name}'})}\n\n"
        return StreamingResponse(error_gen(), media_type="text/event-stream")

    if not hasattr(provider, "chat_stream"):
        async def fallback_gen():
            result = await provider.chat(model, messages)
            yield f"data: {json.dumps({'content': result})}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        return StreamingResponse(fallback_gen(), media_type="text/event-stream")

    async def generate():
        try:
            async for chunk in provider.chat_stream(model, messages):
                yield f"data: {json.dumps({'content': chunk})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
        yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    import uvicorn
    logger.info(f"Starting LLM Hub with config: {config.app_name}")
    logger.info(f"Providers configured: {len(manager.providers)}")
    uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=True)
