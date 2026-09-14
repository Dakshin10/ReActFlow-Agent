"""
config/model_provider.py
-----------------------
Centralized LLM Model Factory for Vazhikaatti_AI.
Provides ChatGroq models with full structured output support.
"""

import os
import logging
from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

logger = logging.getLogger("model_provider")

def get_llm(model_name: str = "llama-3.1-8b-instant", temperature: float = 0.0, max_retries: int = 3):
    """
    Returns ChatGroq model instance supporting with_structured_output.
    """
    api_key = os.getenv("GROQ_API_KEY", "")
    return ChatGroq(
        model=model_name,
        temperature=temperature,
        max_retries=max_retries,
        groq_api_key=api_key if api_key and not api_key.startswith("gsk_dummy") else None,
    )
