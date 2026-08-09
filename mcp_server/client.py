"""
mcp_server/client.py
--------------------
MCP Client Adapter for Vazhikaatti_AI.

Provides pooled connection & retry logic (max_retries=6) matching the pattern
used for Groq calls.

Usage:
    from mcp_server.client import mcp_client

    # Async
    res = await mcp_client.call_tool_async("tavily_search", {"query": "Tokyo hotels"})

    # Sync (for legacy agent synchronous call sites)
    res = mcp_client.call_tool_sync("tavily_search", {"query": "Tokyo hotels"})
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from fastmcp import Client

logger = logging.getLogger("mcp_client")

# Default server URL from environment
DEFAULT_MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://localhost:8765")


class MCPClientAdapter:
    """
    Adapter around FastMCP Client supporting connection pooling,
    retries with backoff, and sync/async invocation.
    """

    def __init__(self, server_url_or_instance: Any = DEFAULT_MCP_SERVER_URL):
        self.server_target = server_url_or_instance
        self._client: Client | None = None

    def get_client(self) -> Client:
        """Return or create client instance."""
        if self._client is None:
            self._client = Client(self.server_target)
        return self._client

    @retry(
        stop=stop_after_attempt(6),
        wait=wait_exponential(min=0.5, max=5.0),
        reraise=True,
    )
    async def call_tool_async(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> Any:
        """
        Call an MCP tool asynchronously with automatic retries.

        Args:
            name: MCP tool name (e.g. "tavily_search")
            arguments: Dictionary of arguments for the tool

        Returns:
            Parsed tool output (dict, list, string, or primitive)
        """
        client = self.get_client()
        arguments = arguments or {}

        try:
            async with client:
                result = await client.call_tool(name, arguments)

            # Unpack CallToolResult
            if hasattr(result, "content") and result.content:
                # Content list from FastMCP CallToolResult
                text_items = []
                for item in result.content:
                    if hasattr(item, "text"):
                        text_items.append(item.text)
                    else:
                        text_items.append(str(item))

                combined = "\n".join(text_items)
                # Try parsing JSON if applicable
                try:
                    import json
                    return json.loads(combined)
                except Exception:
                    return combined
            elif hasattr(result, "data"):
                return result.data
            return result
        except Exception as exc:
            logger.warning("[MCP Client] Attempt failed for tool '%s': %s", name, exc)
            raise exc

    def call_tool_sync(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
    ) -> Any:
        """
        Synchronous wrapper around call_tool_async.
        """
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        if loop.is_running():
            # If called inside an existing event loop thread (e.g., async test or worker)
            import nest_asyncio
            nest_asyncio.apply()
            return loop.run_until_complete(self.call_tool_async(name, arguments))
        else:
            return loop.run_until_complete(self.call_tool_async(name, arguments))


# Global singleton client instance
mcp_client = MCPClientAdapter()
