"""
tests/test_vision_agent.py
---------------------------
Unit tests for Phase 6 Vision Agent and Multimodal Preference Merging.

Tests:
1. VisionProfileSignals extraction.
2. Explicit text preference overriding conflicting inferred image signal.
3. Low confidence (<0.3) vision output discard.
"""

from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from schemas.user_profile import UserProfile
from agents.vision_agent import VisionProfileSignals, run_vision_agent
from graph.workflow import profile_node


class TestVisionProfileSignals:
    """Test VisionProfileSignals model instantiation and defaults."""

    def test_default_signals(self):
        signals = VisionProfileSignals()
        assert signals.confidence == 0.0
        assert signals.inferred_travel_style is None
        assert signals.inferred_climate_preference is None
        assert signals.inferred_aesthetic_tags == []

    def test_custom_signals(self):
        signals = VisionProfileSignals(
            inferred_travel_style="adventure",
            inferred_climate_preference="cold",
            inferred_aesthetic_tags=["alpine", "hiking"],
            confidence=0.85,
        )
        assert signals.confidence == 0.85
        assert signals.inferred_travel_style == "adventure"
        assert "alpine" in signals.inferred_aesthetic_tags


class TestVisionMergeAndPriorityRules:
    """Test priority rules for explicit text vs inferred image preferences."""

    def test_explicit_text_overrides_inferred_image_signal(self):
        existing_profile = UserProfile()
        mock_text_profile = UserProfile(
            travel_style="luxury",  # Explicit text preference
            climate_preference="tropical",
        )

        mock_vision_signals = VisionProfileSignals(
            inferred_travel_style="adventure",  # Conflicting image signal
            inferred_climate_preference="cold",   # Conflicting image signal
            inferred_aesthetic_tags=["coastal", "minimalist"],
            confidence=0.9,
        )

        mock_agent = MagicMock()
        mock_agent.invoke.return_value = mock_text_profile

        with patch("graph.workflow.load_profile", return_value=existing_profile), \
             patch("graph.workflow.profile_agent", mock_agent), \
             patch("graph.workflow.run_vision_agent", return_value=mock_vision_signals), \
             patch("graph.workflow.save_profile"):

            res = profile_node({
                "user_query": "Luxury trip to Maldives",
                "uploaded_images": ["dummy_image.jpg"],
            })

            profile = res["user_profile"]

            # Explicit text MUST override conflicting image signal
            assert profile["travel_style"] == "luxury", "Explicit text 'luxury' MUST override inferred 'adventure'"
            assert profile["climate_preference"] == "tropical", "Explicit text 'tropical' MUST override inferred 'cold'"

            # Aesthetic tags (no conflict) should be merged
            assert "coastal" in profile["aesthetic_tags"]
            assert profile["profile_source"]["travel_style"] == "explicit"
            assert profile["profile_source"]["aesthetic_tags"] == "inferred"

    def test_inferred_signal_seeds_empty_fields(self):
        existing_profile = UserProfile()
        mock_text_profile = UserProfile()  # No explicit travel_style in text

        mock_vision_signals = VisionProfileSignals(
            inferred_travel_style="backpacker",
            inferred_climate_preference="temperate",
            inferred_aesthetic_tags=["urban nightlife"],
            confidence=0.8,
        )

        mock_agent = MagicMock()
        mock_agent.invoke.return_value = mock_text_profile

        with patch("graph.workflow.load_profile", return_value=existing_profile), \
             patch("graph.workflow.profile_agent", mock_agent), \
             patch("graph.workflow.run_vision_agent", return_value=mock_vision_signals), \
             patch("graph.workflow.save_profile"):

            res = profile_node({
                "user_query": "Explore cities",
                "uploaded_images": ["dummy_city.jpg"],
            })

            profile = res["user_profile"]

            # Inferred signal seeds empty fields
            assert profile["travel_style"] == "backpacker"
            assert profile["climate_preference"] == "temperate"
            assert profile["profile_source"]["travel_style"] == "inferred"

    def test_low_confidence_vision_output_is_discarded(self):
        existing_profile = UserProfile()
        mock_text_profile = UserProfile(travel_style="mid-range")

        mock_low_conf_vision = VisionProfileSignals(
            inferred_travel_style="luxury",
            inferred_aesthetic_tags=["irrelevant"],
            confidence=0.15,  # Low confidence < 0.3
        )

        mock_agent = MagicMock()
        mock_agent.invoke.return_value = mock_text_profile

        with patch("graph.workflow.load_profile", return_value=existing_profile), \
             patch("graph.workflow.profile_agent", mock_agent), \
             patch("graph.workflow.run_vision_agent", return_value=mock_low_conf_vision), \
             patch("graph.workflow.save_profile"):

            res = profile_node({
                "user_query": "Trip to Paris",
                "uploaded_images": ["blurry_photo.jpg"],
            })

            profile = res["user_profile"]

            # Low confidence vision output MUST be discarded
            assert profile["travel_style"] == "mid-range"
            assert "irrelevant" not in profile["aesthetic_tags"]
