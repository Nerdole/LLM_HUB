"""Streaming pipeline executor — runs agent steps with RAG injection and MCP tool calling."""

import json
import logging
import pathlib
from typing import AsyncGenerator, Dict, Any, List

from agents.pipeline_models import Pipeline
from services.model_manager import ModelManager

logger = logging.getLogger(__name__)


def _sse(data: Dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


def _load_resource_store():
    """Load ResourceStore from disk (returns None if unavailable)."""
    try:
        from resources.resource_models import ResourceStore
        p = pathlib.Path("resources.json")
        if not p.exists():
            return ResourceStore()
        return ResourceStore.model_validate_json(p.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning("Could not load resources.json: %s", e)
        return None


async def _augment_with_rag(
    system_prompt: str,
    user_input: str,
    rag_index_ids: List[str],
    provider,
    resource_store,
) -> tuple:
    """
    Retrieve RAG chunks and prepend to system_prompt.
    Returns (augmented_system_prompt, chunks_count).
    """
    if not rag_index_ids or resource_store is None:
        return system_prompt, 0
    try:
        from resources import rag_manager
        all_chunks: List[str] = []
        for rag_id in rag_index_ids:
            idx = next(
                (r for r in resource_store.rag_indexes if r.id == rag_id), None
            )
            if idx and idx.status == "ready":
                chunks = await rag_manager.retrieve(idx, user_input, provider.base_url)
                all_chunks.extend(chunks)
        if all_chunks:
            context_block = "\n\n---\n".join(all_chunks)
            return (
                f"{system_prompt}\n\n"
                f"## Relevant Context (from knowledge base)\n\n{context_block}",
                len(all_chunks),
            )
    except Exception as e:
        logger.warning("RAG augmentation failed: %s", e)
    return system_prompt, 0


async def _run_with_mcp(
    step,
    messages: List[Dict],
    provider,
    resource_store,
) -> str:
    """
    Agentic tool-calling loop (non-streaming).
    Runs until the model produces a final text response (max 10 rounds).
    """
    try:
        from resources import mcp_client
    except ImportError:
        return await provider.chat(step.model, messages)

    ollama_tools: list = []
    server_map: dict = {}
    for srv_id in step.mcp_servers:
        srv = next(
            (s for s in resource_store.mcp_servers if s.id == srv_id), None
        )
        if srv and srv.status == "connected" and srv.tools:
            for tool in srv.tools:
                ollama_tools.append({
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.input_schema
                        or {"type": "object", "properties": {}},
                    },
                })
                server_map[tool.name] = srv

    if not ollama_tools:
        return await provider.chat(step.model, messages)

    import httpx

    loop_messages = list(messages)
    for _ in range(10):
        payload: dict = {
            "model": step.model,
            "messages": loop_messages,
            "stream": False,
            "tools": ollama_tools,
        }
        if step.temperature is not None:
            payload["temperature"] = step.temperature
        if step.max_tokens is not None:
            payload["num_predict"] = step.max_tokens

        async with httpx.AsyncClient(
            base_url=provider.base_url,
            timeout=float(provider.config.timeout),
        ) as client:
            resp = await client.post("/api/chat", json=payload)
            data = resp.json()

        msg        = data.get("message", {})
        tool_calls = msg.get("tool_calls", [])

        if not tool_calls:
            return msg.get("content", "")

        loop_messages.append({
            "role": "assistant",
            "content": msg.get("content", ""),
            "tool_calls": tool_calls,
        })

        for tc in tool_calls:
            fn   = tc.get("function", {})
            name = fn.get("name", "")
            args = fn.get("arguments", {})
            srv  = server_map.get(name)
            if srv:
                result, err = await mcp_client.call_tool(srv, name, args)
                tool_content = result if not err else f"Tool error: {err}"
            else:
                tool_content = f"Tool '{name}' not found."
            loop_messages.append({"role": "tool", "content": tool_content})

    return ""


class PipelineRunner:
    """
    Execute a Pipeline step-by-step.

    Per-step augmentations:
    - RAG  → embed input → retrieve chunks → prepend to system prompt
    - MCP  → expose LLM tools → agentic tool-call loop → final text output
    """

    async def run_stream(
        self,
        pipeline: Pipeline,
        initial_input: str,
        model_manager: ModelManager,
    ) -> AsyncGenerator[str, None]:
        """
        Yield SSE strings while executing all steps and loops.

        Event types: start | step_start | rag_context | chunk | step_done | loop_done | done | error
        """
        if not pipeline.steps:
            yield _sse({"type": "error", "step_idx": -1, "loop": 0,
                        "message": "Pipeline has no steps."})
            return

        resource_store = _load_resource_store()

        yield _sse({
            "type": "start",
            "name": pipeline.name,
            "total_steps": len(pipeline.steps),
            "loop_count": pipeline.loop_count,
        })

        context: List[Dict[str, str]] = []
        next_input = initial_input

        for loop_idx in range(pipeline.loop_count):
            for step_idx, step in enumerate(pipeline.steps):

                provider = model_manager.get_provider_by_name(step.provider)
                if provider is None:
                    yield _sse({
                        "type": "error", "step_idx": step_idx, "loop": loop_idx,
                        "message": f"Provider '{step.provider}' not found.",
                    })
                    return

                yield _sse({
                    "type": "step_start", "step_idx": step_idx, "loop": loop_idx,
                    "step_name": step.name, "model": step.model,
                })

                # RAG augmentation
                aug_system, rag_chunks = await _augment_with_rag(
                    step.system_prompt, next_input,
                    getattr(step, "rag_indexes", []),
                    provider, resource_store,
                )
                if rag_chunks:
                    yield _sse({
                        "type": "rag_context", "step_idx": step_idx,
                        "loop": loop_idx, "chunks": rag_chunks,
                    })

                # Build messages
                messages: List[Dict[str, str]] = [
                    {"role": "system", "content": aug_system}
                ]
                if step.pass_full_history and context:
                    for c in context:
                        messages.append({
                            "role": "assistant",
                            "content": f"[{c['step']}]:\n{c['output']}",
                        })
                messages.append({"role": "user", "content": next_input})

                # Execute
                full_output = ""
                has_mcp = bool(getattr(step, "mcp_servers", None))

                try:
                    if has_mcp and resource_store:
                        full_output = await _run_with_mcp(
                            step, messages, provider, resource_store
                        )
                        yield _sse({"type": "chunk", "step_idx": step_idx,
                                    "loop": loop_idx, "content": full_output})
                    elif hasattr(provider, "chat_stream"):
                        async for chunk in provider.chat_stream(step.model, messages):
                            full_output += chunk
                            yield _sse({"type": "chunk", "step_idx": step_idx,
                                        "loop": loop_idx, "content": chunk})
                    else:
                        full_output = await provider.chat(step.model, messages)
                        yield _sse({"type": "chunk", "step_idx": step_idx,
                                    "loop": loop_idx, "content": full_output})
                except Exception as e:
                    logger.error(
                        "Pipeline '%s' step %d loop %d: %s",
                        pipeline.name, step_idx, loop_idx, e,
                    )
                    yield _sse({"type": "error", "step_idx": step_idx,
                                "loop": loop_idx, "message": str(e)})
                    return

                context.append({"step": step.name, "output": full_output})
                next_input = full_output

                yield _sse({"type": "step_done", "step_idx": step_idx,
                            "loop": loop_idx, "output": full_output})

            yield _sse({"type": "loop_done", "loop": loop_idx})

        yield _sse({"type": "done"})
    """
    Executes a Pipeline by calling each step's LLM provider in order.

    Each step's output becomes the next step's user input.
    With loop_count > 1 the full step sequence repeats that many times,
    so the final step of loop N feeds the first step of loop N+1.
    """

    async def run_stream(
        self,
        pipeline: Pipeline,
        initial_input: str,
        model_manager: ModelManager,
    ) -> AsyncGenerator[str, None]:
        """
        Yield SSE-formatted strings while executing the pipeline.

        Event shapes
        ────────────
        {type:"start",     name:str,  total_steps:int, loop_count:int}
        {type:"step_start",step_idx:int, loop:int, step_name:str, model:str}
        {type:"chunk",     step_idx:int, loop:int, content:str}
        {type:"step_done", step_idx:int, loop:int, output:str}
        {type:"loop_done", loop:int}
        {type:"done"}
        {type:"error",     step_idx:int, loop:int, message:str}
        """
        if not pipeline.steps:
            yield _sse({
                "type": "error", "step_idx": -1, "loop": 0,
                "message": "Pipeline has no steps.",
            })
            return

        yield _sse({
            "type": "start",
            "name": pipeline.name,
            "total_steps": len(pipeline.steps),
            "loop_count": pipeline.loop_count,
        })

        # Running context: list of {step, output} across all executed steps
        context: List[Dict[str, str]] = []
        next_input = initial_input

        for loop_idx in range(pipeline.loop_count):
            for step_idx, step in enumerate(pipeline.steps):

                provider = model_manager.get_provider_by_name(step.provider)
                if provider is None:
                    yield _sse({
                        "type": "error",
                        "step_idx": step_idx,
                        "loop": loop_idx,
                        "message": f"Provider '{step.provider}' not found. "
                                   "Check that the provider is online in the Configure tab.",
                    })
                    return

                yield _sse({
                    "type": "step_start",
                    "step_idx": step_idx,
                    "loop": loop_idx,
                    "step_name": step.name,
                    "model": step.model,
                })

                # Build message list for this step
                messages: List[Dict[str, str]] = [
                    {"role": "system", "content": step.system_prompt}
                ]
                if step.pass_full_history and context:
                    # Inject all previous outputs as assistant turns for full context
                    for c in context:
                        messages.append({
                            "role": "assistant",
                            "content": f"[{c['step']}]:\n{c['output']}",
                        })
                messages.append({"role": "user", "content": next_input})

                # Stream (or fall back to regular chat)
                full_output = ""
                try:
                    if hasattr(provider, "chat_stream"):
                        async for chunk in provider.chat_stream(step.model, messages):
                            full_output += chunk
                            yield _sse({
                                "type": "chunk",
                                "step_idx": step_idx,
                                "loop": loop_idx,
                                "content": chunk,
                            })
                    else:
                        full_output = await provider.chat(step.model, messages)
                        yield _sse({
                            "type": "chunk",
                            "step_idx": step_idx,
                            "loop": loop_idx,
                            "content": full_output,
                        })
                except Exception as e:
                    logger.error(
                        "Pipeline '%s' step %d loop %d failed: %s",
                        pipeline.name, step_idx, loop_idx, e,
                    )
                    yield _sse({
                        "type": "error",
                        "step_idx": step_idx,
                        "loop": loop_idx,
                        "message": str(e),
                    })
                    return

                context.append({"step": step.name, "output": full_output})
                next_input = full_output  # feed this step's output to the next

                yield _sse({
                    "type": "step_done",
                    "step_idx": step_idx,
                    "loop": loop_idx,
                    "output": full_output,
                })

            yield _sse({"type": "loop_done", "loop": loop_idx})

        yield _sse({"type": "done"})
