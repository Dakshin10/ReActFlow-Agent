"""
schemas/research_schema.py
--------------------------
Schema models for Research Worker outputs and confidence tagging.
"""

from typing import Literal
from pydantic import BaseModel, Field

# ---------------------------------------------------
# SOURCE MODEL
# ---------------------------------------------------

class Source(BaseModel):
    title: str = ""
    url: str = ""
    content: str = ""


# ---------------------------------------------------
# FINDING CONFIDENCE MODEL
# ---------------------------------------------------

class FindingConfidence(BaseModel):
    finding: str = Field(description="The exact text of the research finding")
    category: Literal["visa", "medical", "border", "budget_critical", "general"] = Field(
        default="general",
        description="Category classification: 'visa', 'medical', 'border', 'budget_critical', or 'general'"
    )
    confidence: float = Field(
        default=0.5,
        description="Calculated confidence score between 0.0 and 1.0 based on source agreement and count"
    )
    source_count: int = Field(
        default=1,
        description="Number of distinct sources supporting this finding"
    )
    has_contradictions: bool = Field(
        default=False,
        description="True if sources disagree or contradict each other regarding this fact"
    )
    requires_human_review: bool = Field(
        default=False,
        description="Derived flag: True if category is non-general AND confidence < threshold"
    )


# ---------------------------------------------------
# ACTIVITY TAGS MODEL (Phase 14 Trust Discovery)
# ---------------------------------------------------

class ActivityTags(BaseModel):
    accessibility_friendly: bool | None = Field(
        default=None,
        description="True if wheelchair/step-free accessible, False if explicitly not accessible, None if unknown"
    )
    family_friendly: bool | None = Field(
        default=None,
        description="True if family/kid friendly, False if not suitable for families, None if unknown"
    )
    lgbtqia_friendly: bool | None = Field(
        default=None,
        description="True if LGBTQIA+ safe space/welcoming, None if unknown"
    )
    work_friendly: bool | None = Field(
        default=None,
        description="True if wifi/quiet/laptop friendly, None if unknown"
    )
    dietary_compatible: list[str] = Field(
        default_factory=list,
        description="List of compatible dietary tags e.g. ['vegan', 'halal', 'kosher', 'gluten_free', 'vegetarian']"
    )
    source_confidence: float = Field(
        default=0.5,
        description="Confidence score for extracted tags between 0.0 and 1.0"
    )


# ---------------------------------------------------
# RESEARCH RESULT
# ---------------------------------------------------

class ResearchResult(BaseModel):
    findings: list[str] = Field(
        description="Important research findings as bullet points"
    )

    sources: list[Source] = Field(
        description="Sources used during research"
    )

    confidence_scores: list[FindingConfidence] = Field(
        default_factory=list,
        description="Confidence tags and category classifications for each finding"
    )

    activity_tags: list[ActivityTags] = Field(
        default_factory=list,
        description="Extracted activity context tags for findings"
    )