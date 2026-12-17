import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from jsonschema import Draft202012Validator

from .base import McpAdapter

SERVER_URLS = {
    "food": "https://mcp.swiggy.com/food",
    "instamart": "https://mcp.swiggy.com/im",
    "dineout": "https://mcp.swiggy.com/dineout",
}
PROTOCOL_VERSION = "2025-03-26"


class McpCallError(RuntimeError):
    def __init__(self, message: str, *, status: int = 502, retry_with_mock: bool = True):
        super().__init__(message)
        self.status = status
        self.retry_with_mock = retry_with_mock


class LiveMcpAdapter(McpAdapter):
    """Raw stateless Streamable HTTP MCP adapter; tools and argument schemas are discovered per user."""
    def __init__(self, token: str = "", schema_dir: Path | None = None):
        self.token = token
        self.schema_dir = schema_dir or Path(__file__).resolve().parents[2] / "mcp_schemas"
        self.tools: dict[str, dict[str, dict[str, Any]]] = {server: {} for server in SERVER_URLS}
        self.calls: list[dict[str, Any]] = []
        self._rpc_id = 0

    async def get_seed_data(self) -> dict[str, Any]:
        raise McpCallError("Seed data is only available in mock mode", status=400)

    async def search_restaurants(self, query: str = "") -> list[dict[str, Any]]:
        result = await self.call_capability("food", "search_restaurants", {"query": query, "latitude": 12.9341, "longitude": 77.6102})
        return result.get("restaurants", []) if isinstance(result, dict) else []

    def set_token(self, token: str) -> None:
        self.token = token

    def _headers(self, *, jsonrpc: bool = True) -> dict[str, str]:
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if jsonrpc:
            headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    async def _request(self, server: str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._rpc_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if method != "notifications/initialized":
            payload["id"] = self._rpc_id
        if params is not None:
            payload["params"] = params
        started = time.perf_counter()
        call = {"id": str(uuid4()), "server": server, "tool": method, "latencyMs": 0, "ok": False,
                "timestamp": datetime.now(timezone.utc).isoformat()}
        try:
            async with httpx.AsyncClient(timeout=20) as client:
                response = await client.post(SERVER_URLS[server], headers=self._headers(), json=payload)
            if response.status_code == 401:
                raise McpCallError("Swiggy MCP sign-in expired. Reconnect to continue.", status=401)
            if response.status_code == 403:
                raise McpCallError("This Swiggy MCP account is not allowed to use that server.", status=403)
            response.raise_for_status()
            if method.startswith("notifications/") and (response.status_code in (202, 204) or not response.content):
                call["ok"] = True
                return {}
            data = response.json()
            if "error" in data:
                message = data["error"].get("message", "MCP request failed")
                raise McpCallError(message, status=401 if data["error"].get("code") == -32001 else 502)
            call["ok"] = True
            return data.get("result", {})
        except McpCallError as exc:
            call["error"] = str(exc)
            raise
        except (httpx.HTTPError, ValueError) as exc:
            call["error"] = str(exc)
            raise McpCallError("Swiggy MCP is temporarily unavailable. Switch this step to mock mode and retry.") from exc
        finally:
            call["latencyMs"] = round((time.perf_counter() - started) * 1000)
            self.calls.append(call)

    async def discover_server(self, server: str) -> list[dict[str, Any]]:
        if server not in SERVER_URLS:
            raise ValueError(f"Unknown MCP server: {server}")
        await self._request(server, "initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": {"name": "swiggy-squad", "version": "0.1.0"}})
        await self._request(server, "notifications/initialized")
        result = await self._request(server, "tools/list", {})
        tools = result.get("tools", [])
        self.tools[server] = {tool["name"]: tool for tool in tools}
        self.schema_dir.mkdir(parents=True, exist_ok=True)
        (self.schema_dir / f"{server}.json").write_text(json.dumps({"server": server, "endpoint": SERVER_URLS[server], "tools": tools}, indent=2), encoding="utf-8")
        return tools

    async def discover_all(self) -> dict[str, Any]:
        results = {}
        for server in SERVER_URLS:
            try:
                results[server] = await self.discover_server(server)
            except McpCallError as exc:
                results[server] = {"error":str(exc),"status":exc.status}
        return results

    async def call_capability(self, server: str, tool_name: str, arguments: dict[str, Any]) -> Any:
        if tool_name not in self.tools.get(server, {}):
            if not self.tools.get(server):
                await self.discover_server(server)
        tool = self.tools.get(server, {}).get(tool_name)
        if tool is None:
            raise McpCallError(f"This account does not expose {tool_name} on {server}.", status=404)
        schema = tool.get("inputSchema", {"type": "object"})
        errors = list(Draft202012Validator(schema).iter_errors(arguments))
        if errors:
            raise McpCallError(f"Arguments do not match the discovered {tool_name} schema: {errors[0].message}", status=422, retry_with_mock=False)
        result = await self._request(server, "tools/call", {"name": tool_name, "arguments": arguments})
        if result.get("isError"):
            content = result.get("content", [])
            message = content[0].get("text", "MCP tool failed") if content else "MCP tool failed"
            raise McpCallError(message)
        if result.get("structuredContent") is not None:
            structured = result["structuredContent"]
            return structured.get("data", structured) if isinstance(structured, dict) else structured
        content = result.get("content", [])
        if content and content[0].get("text"):
            try:
                envelope = json.loads(content[0]["text"])
                if envelope.get("success") is False:
                    raise McpCallError(envelope.get("error", {}).get("message", "MCP tool failed"))
                return envelope.get("data", envelope)
            except json.JSONDecodeError:
                return {"text": content[0]["text"]}
        return result

    def public_tools(self) -> dict[str, list[dict[str, Any]]]:
        return {server: list(tools.values()) for server, tools in self.tools.items()}

