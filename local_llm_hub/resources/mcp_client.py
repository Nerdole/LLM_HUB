"""MCP client — HTTP/SSE and stdio transports."""

import asyncio
import json
import logging
from typing import Any, Dict, List, Tuple

import httpx

from resources.resource_models import MCPServer, MCPTool

logger = logging.getLogger(__name__)

_PROTO = "2024-11-05"


def _init_msg(rpc_id: int) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": rpc_id,
        "method": "initialize",
        "params": {
            "protocolVersion": _PROTO,
            "capabilities": {},
            "clientInfo": {"name": "llm-hub", "version": "1.0"},
        },
    }


def _parse_tools(raw: List[dict]) -> List[MCPTool]:
    return [
        MCPTool(
            name=t["name"],
            description=t.get("description", ""),
            input_schema=t.get("inputSchema", {}),
        )
        for t in raw
    ]


# ── HTTP/SSE transport ────────────────────────────────────────────────────────

async def _rpc_http(base: str, msg: dict) -> dict:
    async with httpx.AsyncClient(timeout=20.0) as c:
        r = await c.post(f"{base}/messages", json=msg)
        r.raise_for_status()
        return r.json()


async def discover_tools_http(server: MCPServer) -> Tuple[List[MCPTool], str]:
    base = server.url.rstrip("/")
    try:
        await _rpc_http(base, _init_msg(1))
        resp = await _rpc_http(
            base,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        return _parse_tools(resp.get("result", {}).get("tools", [])), ""
    except Exception as e:
        return [], str(e)


async def call_tool_http(
    server: MCPServer, name: str, args: Dict[str, Any]
) -> Tuple[str, str]:
    base = server.url.rstrip("/")
    try:
        await _rpc_http(base, _init_msg(1))
        resp = await _rpc_http(
            base,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            },
        )
        content = resp.get("result", {}).get("content", [])
        return "\n".join(c.get("text", "") for c in content if c.get("type") == "text"), ""
    except Exception as e:
        return "", str(e)


# ── stdio transport ────────────────────────────────────────────────────────────

async def _rpc_stdio(proc: "asyncio.subprocess.Process", msg: dict) -> dict:
    proc.stdin.write((json.dumps(msg) + "\n").encode())
    await proc.stdin.drain()
    line = await asyncio.wait_for(proc.stdout.readline(), timeout=15.0)
    return json.loads(line.decode())


async def discover_tools_stdio(server: MCPServer) -> Tuple[List[MCPTool], str]:
    if not server.command:
        return [], "No command specified"
    try:
        proc = await asyncio.create_subprocess_exec(
            server.command,
            *server.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        await _rpc_stdio(proc, _init_msg(1))
        resp = await _rpc_stdio(
            proc,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        proc.terminate()
        await proc.wait()
        return _parse_tools(resp.get("result", {}).get("tools", [])), ""
    except Exception as e:
        return [], str(e)


async def call_tool_stdio(
    server: MCPServer, name: str, args: Dict[str, Any]
) -> Tuple[str, str]:
    if not server.command:
        return "", "No command specified"
    try:
        proc = await asyncio.create_subprocess_exec(
            server.command,
            *server.args,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        await _rpc_stdio(proc, _init_msg(1))
        resp = await _rpc_stdio(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            },
        )
        proc.terminate()
        await proc.wait()
        content = resp.get("result", {}).get("content", [])
        return "\n".join(c.get("text", "") for c in content if c.get("type") == "text"), ""
    except Exception as e:
        return "", str(e)


# ── Unified API ────────────────────────────────────────────────────────────────

async def discover_tools(server: MCPServer) -> Tuple[List[MCPTool], str]:
    if server.transport == "stdio":
        return await discover_tools_stdio(server)
    return await discover_tools_http(server)


async def call_tool(
    server: MCPServer, name: str, args: Dict[str, Any]
) -> Tuple[str, str]:
    if server.transport == "stdio":
        return await call_tool_stdio(server, name, args)
    return await call_tool_http(server, name, args)
