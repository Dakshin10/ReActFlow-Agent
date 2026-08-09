"""
agents/vision_agent.py
----------------------
Multimodal Vision Agent for Vazhikaatti_AI.

Extracts aesthetic tags, inferred travel style, and climate preferences from
uploaded moodboard / reference images using Qwen2.5-VL / Llama-3.2 Vision.
"""

from __future__ import annotations

import base64
import logging
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
load_dotenv()

from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

logger = logging.getLogger("vision_agent")

# Initialize Vision LLM (Groq Llama-3.2 Vision)
vision_llm = ChatGroq(
    model="llama-3.2-11b-vision-preview",
    temperature=0.1,
    max_retries=6,
)


class VisionProfileSignals(BaseModel):
    inferred_travel_style: str | None = Field(
        default=None,
        description="Inferred travel style from photos (e.g. 'adventure' for hiking/mountains, 'luxury' for resorts, 'backpacker' for hostels)"
    )

    inferred_climate_preference: str | None = Field(
        default=None,
        description="Inferred climate preference from photos (e.g. 'cold' for snow/ice, 'tropical' for beaches, 'temperate' for forests)"
    )

    inferred_aesthetic_tags: list[str] = Field(
        default_factory=list,
        description="Aesthetic & activity tags (e.g. ['minimalist', 'coastal', 'urban nightlife', 'alpine', 'ancient architecture'])"
    )

    confidence: float = Field(
        default=0.0,
        description="Confidence score 0.0 to 1.0 based on clarity and travel relevance of the images. Return < 0.3 if images are non-travel or ambiguous."
    )


structured_vision_llm = vision_llm.with_structured_output(VisionProfileSignals)


def encode_image_to_base64(image_path: str) -> str | None:
    """Read a local image file and encode to base64 string."""
    try:
        path = Path(image_path)
        if not path.exists():
            return None
        with path.open("rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    except Exception as exc:
        logger.warning("[Vision Agent] Failed to encode image '%s': %s", image_path, exc)
        return None


def run_vision_agent(images: list[str] | list[Any] | None) -> VisionProfileSignals:
    """
    Analyzes 1-5 uploaded reference images and extracts aesthetic/travel signals.

    Args:
        images: List of local image file paths or base64 data strings

    Returns:
        VisionProfileSignals object
    """
    if not images:
        return VisionProfileSignals(confidence=0.0)

    # Process up to 5 images
    valid_b64: list[str] = []
    for img in images[:5]:
        if isinstance(img, str):
            if img.startswith("data:image"):
                # Already base64 data URL
                b64_str = img.split(",", 1)[-1]
                valid_b64.append(b64_str)
            elif os.path.exists(img):
                encoded = encode_image_to_base64(img)
                if encoded:
                    valid_b64.append(encoded)

    if not valid_b64:
        return VisionProfileSignals(confidence=0.0)

    prompt_text = (
        "Analyze these reference travel moodboard photos. "
        "Extract inferred travel style (e.g. adventure, luxury, backpacker), "
        "climate preference (e.g. cold, tropical, temperate), and 2-5 aesthetic/activity tags. "
        "If the images are not travel-related or ambiguous, set confidence < 0.3."
    )

    content: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
    for b64 in valid_b64:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
        })

    try:
        msg = HumanMessage(content=content)
        result: VisionProfileSignals = structured_vision_llm.invoke([msg])
        logger.info("[Vision Agent] Extracted signals (conf=%.2f): tags=%s", result.confidence, result.inferred_aesthetic_tags)
        return result
    except Exception as exc:
        logger.warning("[Vision Agent] Vision LLM invocation failed (%s); returning low confidence.", exc)
        return VisionProfileSignals(confidence=0.0)
