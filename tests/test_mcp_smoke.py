"""
tests/test_mcp_smoke.py
------------------------
Smoke tests for Vazhikaatti_AI MCP Server and tools.

Spins up the FastMCP server in-process, connects an MCP client adapter,
and calls each of the 8 tools once with dummy input, asserting a well-formed response.
"""

from __future__ import annotations

import os
import pytest
from unittest.mock import patch, MagicMock

from mcp_server.server import mcp
from mcp_server.client import MCPClientAdapter


@pytest.fixture
def mcp_test_client():
    """Returns an MCPClientAdapter initialized directly with the in-process FastMCP server instance."""
    return MCPClientAdapter(mcp)


@pytest.mark.asyncio
async def test_tavily_search_mcp_tool(mcp_test_client):
    mock_func = MagicMock()
    mock_func.invoke.return_value = {"results": [{"title": "Test", "url": "https://example.com"}]}
    with patch("mcp_server.server._tavily_search", mock_func):
        res = await mcp_test_client.call_tool_async("tavily_search", {"query": "Paris tourism"})
        assert res is not None
        assert isinstance(res, (dict, list, str))


@pytest.mark.asyncio
async def test_serp_search_mcp_tool(mcp_test_client):
    mock_func = MagicMock()
    mock_func.invoke.return_value = {"organic_results": [{"title": "Google Test"}]}
    with patch("mcp_server.server._serp_search", mock_func):
        res = await mcp_test_client.call_tool_async("serp_search", {"query": "Tokyo hotels"})
        assert res is not None


@pytest.mark.asyncio
async def test_maps_tool_mcp_tool(mcp_test_client):
    mock_func = MagicMock()
    mock_func.invoke.return_value = {"place": "Eiffel Tower", "latitude": 48.8584, "longitude": 2.2945}
    with patch("mcp_server.server._maps_tool", mock_func):
        res = await mcp_test_client.call_tool_async("maps_tool", {"place": "Eiffel Tower"})
        assert res is not None
        assert "latitude" in str(res) or isinstance(res, dict)


@pytest.mark.asyncio
async def test_weather_tool_mcp_tool(mcp_test_client):
    res = await mcp_test_client.call_tool_async("weather_tool", {"location": "Kyoto"})
    assert res is not None
    assert "Kyoto" in str(res)


@pytest.mark.asyncio
async def test_budget_tool_mcp_tool(mcp_test_client):
    res = await mcp_test_client.call_tool_async("budget_tool", {"days": 5})
    assert res is not None
    assert "total" in str(res) or isinstance(res, dict)


@pytest.mark.asyncio
async def test_clothing_tool_mcp_tool(mcp_test_client):
    res = await mcp_test_client.call_tool_async("clothing_tool", {"weather": "Cold and rainy"})
    assert res is not None
    assert "Jacket" in str(res) or "Umbrella" in str(res) or isinstance(res, (list, dict, str))


@pytest.mark.asyncio
async def test_flight_price_tool_mcp_tool(mcp_test_client):
    res = await mcp_test_client.call_tool_async("flight_price_tool", {
        "origin": "DEL",
        "destination": "NRT",
        "departure_date": "2025-05-10",
        "adults": 1,
    })
    assert res is not None
    assert isinstance(res, dict)
    assert "origin" in res
    assert res["origin"] == "DEL"
    assert "source" in res


@pytest.mark.asyncio
async def test_visa_requirement_tool_mcp_tool(mcp_test_client):
    res = await mcp_test_client.call_tool_async("visa_requirement_tool", {
        "passport_country": "India",
        "destination_country": "Japan",
    })
    assert res is not None
    assert isinstance(res, dict)
    assert res["passport_country"] == "India"
    assert res["destination_country"] == "Japan"
    assert "requirement" in res
    assert "last_updated" in res
    assert "warning" in res


def test_sync_call_tool_helper(mcp_test_client):
    res = mcp_test_client.call_tool_sync("weather_tool", {"location": "London"})
    assert res is not None
    assert "London" in str(res)
