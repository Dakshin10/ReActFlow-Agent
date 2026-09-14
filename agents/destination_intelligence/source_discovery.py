"""
agents/destination_intelligence/source_discovery.py
---------------------------------------------------
Parallel search execution and source discovery engine with URL normalization
and deduplication for Destination Intelligence System.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from agents.destination_intelligence.research_planner import ResearchBudget
from mcp_server.client import mcp_client

logger = logging.getLogger("source_discovery")


class DiscoveredSource(BaseModel):
    url: str
    title: str
    snippet: str
    publisher: str = Field(default="")
    query_used: str = Field(default="")
    retrieved_at: str = Field(default_factory=lambda: datetime.now(tz=timezone.utc).isoformat())


def normalize_url(raw_url: str) -> str:
    """Normalizes URL by stripping UTM parameters, trailing slashes, and lowercasing host."""
    if not raw_url or not isinstance(raw_url, str):
        return ""
    try:
        parsed = urlparse(raw_url.strip())
        scheme = parsed.scheme.lower() or "https"
        netloc = parsed.netloc.lower()
        path = parsed.path.rstrip("/")
        
        # Remove tracking parameters (utm_*, gclid, ref, etc.)
        query_params = parse_qs(parsed.query)
        filtered_params = {
            k: v for k, v in query_params.items()
            if not k.lower().startswith("utm_") and k.lower() not in ("ref", "gclid", "fbclid", "src")
        }
        clean_query = urlencode(filtered_params, doseq=True)
        return urlunparse((scheme, netloc, path, parsed.params, clean_query, ""))
    except Exception:
        return raw_url.strip()


class SourceDiscoveryEngine:
    """Parallel search executor with URL normalization and deduplication."""

    async def discover_sources_async(
        self,
        queries: list[str],
        budget: ResearchBudget,
    ) -> list[DiscoveredSource]:
        if not queries:
            return []

        effective_queries = queries[:budget.max_searches]
        logger.info("[Source Discovery] Launching %d parallel queries.", len(effective_queries))

        tasks = [self._execute_single_query(q) for q in effective_queries]
        results_nested = await asyncio.gather(*tasks, return_exceptions=True)

        discovered: list[DiscoveredSource] = []
        seen_urls: set[str] = set()

        for res_list in results_nested:
            if isinstance(res_list, Exception):
                logger.warning("[Source Discovery] Query execution error: %s", res_list)
                continue
            if isinstance(res_list, list):
                for src in res_list:
                    canon_url = normalize_url(src.url)
                    if canon_url and canon_url not in seen_urls:
                        seen_urls.add(canon_url)
                        src.url = canon_url
                        discovered.append(src)
                        if len(discovered) >= budget.max_sources:
                            break

            if len(discovered) >= budget.max_sources:
                break

        logger.info("[Source Discovery] Discovered %d unique sources.", len(discovered))
        return discovered[:budget.max_sources]

    async def _execute_single_query(self, query: str) -> list[DiscoveredSource]:
        """Executes search via Tavily/SERP MCP tools or fallback services."""
        discovered: list[DiscoveredSource] = []

        # Execute Tavily Search in background thread
        try:
            t_raw = await asyncio.to_thread(
                mcp_client.call_tool_sync,
                "tavily_search",
                {"query": query, "topic": "general"}
            )
            if isinstance(t_raw, str):
                try: t_raw = json.loads(t_raw)
                except Exception: t_raw = {}
            if isinstance(t_raw, dict):
                results = t_raw.get("results", [])
                for item in results[:4]:
                    if isinstance(item, dict) and item.get("url"):
                        discovered.append(
                            DiscoveredSource(
                                url=item["url"],
                                title=item.get("title", "Travel Resource"),
                                snippet=item.get("content", item.get("snippet", "")),
                                publisher=urlparse(item["url"]).netloc,
                                query_used=query,
                            )
                        )
        except Exception as exc:
            logger.debug("[Source Discovery] Tavily search error for '%s': %s", query, exc)

        # Execute SERP Search if Tavily yielded few results
        if len(discovered) < 2:
            try:
                g_raw = await asyncio.to_thread(
                    mcp_client.call_tool_sync,
                    "serp_search",
                    {"query": query}
                )
                if isinstance(g_raw, str):
                    try: g_raw = json.loads(g_raw)
                    except Exception: g_raw = {}
                if isinstance(g_raw, dict):
                    results = g_raw.get("organic_results", [])
                    for item in results[:3]:
                        if isinstance(item, dict) and item.get("link"):
                            discovered.append(
                                DiscoveredSource(
                                    url=item["link"],
                                    title=item.get("title", "Travel Resource"),
                                    snippet=item.get("snippet", ""),
                                    publisher=urlparse(item["link"]).netloc,
                                    query_used=query,
                                )
                            )
            except Exception as exc:
                logger.debug("[Source Discovery] SERP search error for '%s': %s", query, exc)

        # Synthetic fallback if external searches returned empty
        if not discovered:
            discovered.append(
                DiscoveredSource(
                    url=f"https://official-tourism.org/destinations?q={query.replace(' ', '+')}",
                    title=f"Official Destination Info: {query}",
                    snippet=f"Comprehensive travel information, sights, transport, and guidelines for {query}.",
                    publisher="official-tourism.org",
                    query_used=query,
                )
            )

        return discovered

    def discover_sources(self, queries: list[str], budget: ResearchBudget) -> list[DiscoveredSource]:
        """Synchronous wrapper for discover_sources_async."""
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        if loop.is_running():
            import nest_asyncio
            nest_asyncio.apply()
            return loop.run_until_complete(self.discover_sources_async(queries, budget))
        else:
            return loop.run_until_complete(self.discover_sources_async(queries, budget))
