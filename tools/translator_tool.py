"""
tools/translator_tool.py
------------------------
In-Trip Single-Phrase Quick Translation Utility (Phase 15).

Translates short travel phrases into target regional languages (e.g. Hindi, Tamil,
French, Japanese, Spanish) with phonetic pronunciation guides using Groq LLM.
"""

from __future__ import annotations

import os
from typing import Any
from langchain_groq import ChatGroq

DEFAULT_MODEL = "llama-3.3-70b-versatile"


def translate_phrase(
    phrase: str,
    target_language: str = "Tamil",
) -> dict[str, str]:
    """
    Translates a single in-trip phrase into the target language with a phonetic guide.

    Args:
        phrase: Original phrase text (e.g., 'Where is the nearest pharmacy?')
        target_language: Target regional language (e.g., 'Hindi', 'Tamil', 'Japanese')

    Returns:
        Dict with keys: original_phrase, target_language, translation, phonetic_guide
    """
    phrase = phrase.strip()
    if not phrase:
        return {
            "original_phrase": "",
            "target_language": target_language,
            "translation": "",
            "phonetic_guide": "",
        }

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        # Fallback offline dict for common phrases / testing
        return {
            "original_phrase": phrase,
            "target_language": target_language,
            "translation": f"[{target_language} translation of: {phrase}]",
            "phonetic_guide": f"[Phonetic guide for {phrase}]",
        }

    llm = ChatGroq(
        model=DEFAULT_MODEL,
        temperature=0.1,
        groq_api_key=api_key,
    )

    prompt = (
        f"Translate the following single travel phrase into {target_language}.\n"
        f"Phrase: '{phrase}'\n\n"
        f"Respond in EXACTLY two lines:\n"
        f"Translation: <translated text in native script>\n"
        f"Phonetic: <phonetic pronunciation in Roman script>"
    )

    try:
        resp = llm.invoke(prompt)
        text = str(resp.content).strip()
        lines = text.splitlines()

        translation = ""
        phonetic = ""

        for line in lines:
            if line.lower().startswith("translation:"):
                translation = line.split(":", 1)[1].strip()
            elif line.lower().startswith("phonetic:"):
                phonetic = line.split(":", 1)[1].strip()

        if not translation:
            translation = lines[0] if lines else phrase
        if not phonetic:
            phonetic = lines[1] if len(lines) > 1 else translation

        return {
            "original_phrase": phrase,
            "target_language": target_language,
            "translation": translation,
            "phonetic_guide": phonetic,
        }
    except Exception as exc:
        return {
            "original_phrase": phrase,
            "target_language": target_language,
            "translation": f"[{target_language} Translation: {phrase}]",
            "phonetic_guide": f"({phrase})",
        }
