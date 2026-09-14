"""
tools/browser_tool.py
---------------------
DEPRECATED: Browser web scraping tool.

This tool has been deprecated in Vazhikaatti_AI v2.0 in favor of direct
Tavily & SerpAPI search results over MCP (Model Context Protocol).
Web scraping full pages introduced high latency and fragile parsing.

Do not use in new workflows. Retained only for legacy reference.
"""

import warnings
import requests
from bs4 import BeautifulSoup
from langchain_core.tools import tool

warnings.warn(
    "tools.browser_tool is deprecated. Use MCP search tools instead.",
    DeprecationWarning,
    stacklevel=2,
)

@tool
def browser_tool(url: str) -> str:
    """
    DEPRECATED: Open and extract text content from webpages.
    """
    warnings.warn("browser_tool is deprecated.", DeprecationWarning)
    try:
        response = requests.get(url, timeout=10)
        soup = BeautifulSoup(response.text, "html.parser")
        for script in soup(["script", "style"]):
            script.extract()
        text = soup.get_text(separator=" ", strip=True)
        return text[:5000]
    except Exception as e:
        return str(e)