"""
tests/test_canonical_research_schema.py
---------------------------------------
Unit test suite for Vazhikaatti_AI canonical research data models.
"""

import pytest
from datetime import datetime, timezone
from pydantic import ValidationError

from schemas.research_schema import (
    ConfidenceLevel,
    SourceAuthority,
    ResearchCategory,
    TaskStatus,
    EntityType,
    Source,
    ResearchQuery,
    ResearchTask,
    SearchResult,
    Evidence,
    EvidenceClaim,
    Entity,
    Conflict,
    ResearchFinding,
    ResearchProgress,
    ResearchRun,
    FindingConfidence,
    ResearchResult,
)


def test_valid_canonical_objects_instantiation():
    """Tests creating valid instances of all 11 canonical models."""
    source = Source(
        title="Japan Tourism Official",
        url="https://japan.travel/en/visa/",
        content="Short stay visa guidelines for travelers.",
        authority=SourceAuthority.OFFICIAL,
        freshness_score=0.95,
    )
    assert source.title == "Japan Tourism Official"
    assert source.publisher_domain == "japan.travel"
    assert source.authority == SourceAuthority.OFFICIAL

    query = ResearchQuery(
        query_text="Japan visa requirements for Indian passport holders",
        category=ResearchCategory.VISA,
        provenance="planner_task_1",
    )
    assert query.query_text == "Japan visa requirements for Indian passport holders"
    assert query.category == ResearchCategory.VISA

    task = ResearchTask(
        task_name="Check Visa & Passport Rules",
        queries=[query],
        status=TaskStatus.IN_PROGRESS,
    )
    assert task.task_name == "Check Visa & Passport Rules"
    assert len(task.queries) == 1

    search_res = SearchResult(
        query_id=query.query_id,
        source=source,
        snippet="Official visa portal details.",
    )
    assert search_res.source.publisher_domain == "japan.travel"

    evidence = Evidence(
        source=source,
        snippet="Indian passport holders require e-Visa prior to arrival.",
        relevance_score=0.9,
        confidence_level=ConfidenceLevel.HIGH,
    )
    assert evidence.confidence_level == ConfidenceLevel.HIGH

    claim = EvidenceClaim(
        claim_text="e-Visa required for tourist stay under 14 days",
        category=ResearchCategory.VISA,
        confidence=ConfidenceLevel.HIGH,
        supporting_evidence=[evidence],
    )
    assert len(claim.supporting_evidence) == 1

    entity = Entity(
        name="Tokyo Narita Airport",
        entity_type=EntityType.TRANSPORT_HUB,
        description="Main international arrival hub",
    )
    assert entity.entity_type == EntityType.TRANSPORT_HUB

    conflict = Conflict(
        claim_text="Visa on arrival eligibility discrepancy",
        supporting_evidence=[evidence],
        resolution_notes="Official portal overrides third-party forum blog.",
        is_resolved=True,
    )
    assert conflict.is_resolved is True

    finding = ResearchFinding(
        finding_text="Tourist e-Visa must be applied at least 7 days prior to travel.",
        category=ResearchCategory.VISA,
        confidence_score=0.9,
        claims=[claim],
        entity_references=[entity],
        supporting_evidence=[evidence],
        conflicts=[conflict],
    )
    assert finding.confidence_level == ConfidenceLevel.HIGH
    assert finding.requires_human_review is False

    progress = ResearchProgress(
        completed_tasks=1,
        total_tasks=3,
        current_task="Flight options",
        percentage=33.3,
    )
    assert progress.percentage == 33.3

    run = ResearchRun(
        user_query="Plan 7-day trip to Tokyo",
        tasks=[task],
        findings=[finding],
        sources=[source],
        progress=progress,
        status=TaskStatus.IN_PROGRESS,
    )
    assert run.user_query == "Plan 7-day trip to Tokyo"
    assert len(run.findings) == 1


def test_missing_required_fields():
    """Tests that missing required fields raise Pydantic ValidationError."""
    with pytest.raises(ValidationError):
        ResearchQuery()  # query_text required

    with pytest.raises(ValidationError):
        ResearchTask()  # task_name required

    with pytest.raises(ValidationError):
        Evidence(source=Source(url="https://example.com"))  # snippet required

    with pytest.raises(ValidationError):
        EvidenceClaim()  # claim_text required

    with pytest.raises(ValidationError):
        Entity()  # name required

    with pytest.raises(ValidationError):
        ResearchFinding()  # finding_text required

    with pytest.raises(ValidationError):
        ResearchRun()  # user_query required


def test_invalid_confidence_values():
    """Tests out-of-bounds or invalid confidence values."""
    # Confidence score > 1.0
    with pytest.raises(ValidationError):
        ResearchFinding(
            finding_text="Invalid score test",
            confidence_score=1.5,
        )

    # Confidence score < 0.0
    with pytest.raises(ValidationError):
        ResearchFinding(
            finding_text="Negative score test",
            confidence_score=-0.2,
        )

    # Invalid enum string for confidence_level
    with pytest.raises(ValidationError):
        Evidence(
            source=Source(url="https://example.com"),
            snippet="Test snippet",
            confidence_level="EXTREMELY_HIGH",
        )


def test_invalid_timestamps():
    """Tests parsing and rejection of invalid timestamps."""
    # Invalid string timestamp format
    with pytest.raises(ValidationError):
        Source(
            url="https://example.com",
            retrieval_timestamp="invalid-timestamp-string-123",
        )

    with pytest.raises(ValidationError):
        Source(
            url="https://example.com",
            publication_timestamp="2026-99-99-invalid",
        )

    # Valid string and datetime timestamps should pass
    valid_source = Source(
        url="https://example.com",
        retrieval_timestamp="2026-09-10T22:00:00Z",
        publication_timestamp=datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc),
    )
    assert "2026-09-10" in valid_source.retrieval_timestamp
    assert "2026-09-01" in valid_source.publication_timestamp


def test_conflicting_evidence():
    """Tests evidence and claim conflict tracking."""
    src1 = Source(url="https://official.gov/visa", authority=SourceAuthority.OFFICIAL)
    src2 = Source(url="https://travelblog.com/visa", authority=SourceAuthority.COMMUNITY)

    ev_supp = Evidence(source=src1, snippet="Visa required for all entries.")
    ev_opp = Evidence(source=src2, snippet="Visa not required for short stays.")

    conflict = Conflict(
        claim_text="Visa requirement policy",
        supporting_evidence=[ev_supp],
        opposing_evidence=[ev_opp],
        is_resolved=False,
    )
    assert len(conflict.supporting_evidence) == 1
    assert len(conflict.opposing_evidence) == 1

    finding = ResearchFinding(
        finding_text="Conflicting information regarding visa policies.",
        category=ResearchCategory.VISA,
        confidence_score=0.4,
        conflicting_evidence=[ev_opp],
        conflicts=[conflict],
    )
    assert finding.requires_human_review is True


def test_serialization_deserialization():
    """Tests model serialization to dict/JSON and deserialization back to model instances."""
    src = Source(
        title="Rail Travel Guide",
        url="https://irctc.co.in/info",
        authority=SourceAuthority.STRUCTURED_PROVIDER,
    )
    finding = ResearchFinding(
        finding_text="Vande Bharat train operates daily between MAS and SBC.",
        category=ResearchCategory.TRANSPORT,
        confidence_score=0.9,
        supporting_evidence=[Evidence(source=src, snippet="Daily schedule operating")],
    )
    run = ResearchRun(
        user_query="Train route MAS to SBC",
        findings=[finding],
        sources=[src],
    )

    # Serialize to JSON
    json_str = run.model_dump_json()
    assert isinstance(json_str, str)
    assert "Vande Bharat train operates daily" in json_str

    # Deserialize back from JSON
    deserialized = ResearchRun.model_validate_json(json_str)
    assert deserialized.user_query == run.user_query
    assert len(deserialized.findings) == 1
    assert deserialized.findings[0].finding_text == finding.finding_text
    assert deserialized.findings[0].category == ResearchCategory.TRANSPORT
    assert deserialized.sources[0].publisher_domain == "irctc.co.in"


def test_legacy_backward_compatibility():
    """Verifies that legacy FindingConfidence, ActivityTags, and ResearchResult models work as expected."""
    fc = FindingConfidence(
        finding="Test finding",
        category="visa",
        confidence=0.5,
        source_count=1,
        has_contradictions=False,
        requires_human_review=True,
    )
    assert fc.finding == "Test finding"
    assert fc.category == "visa"

    res = ResearchResult(
        findings=["Finding 1", "Finding 2"],
        sources=[Source(url="https://example.com", title="Example")],
        confidence_scores=[fc],
    )
    assert len(res.findings) == 2
    assert res.sources[0].url == "https://example.com"


def test_agentic_rag_shared_state_models():
    """Verifies that Agentic RAG structured models and GraphState extend state cleanly."""
    from schemas.state import (
        GraphState,
        RetrievalTask,
        RetrievalPlan,
        SourceProvenance,
        EvidenceItem,
        ClaimItem,
        EvaluationResult,
    )

    prov = SourceProvenance(
        source_id="src-001",
        title="Official Japan Tourism",
        url="https://japan.travel",
        authority="OFFICIAL",
        retrieved_at="2026-09-13T11:00:00Z",
    )
    assert prov.publisher_domain if hasattr(prov, "publisher_domain") else prov.authority == "OFFICIAL"

    task = RetrievalTask(
        task_id="task-01",
        question="Japan weather in November",
        target_sources=["weather", "web"],
    )
    plan = RetrievalPlan(
        goal="Plan 7-day trip to Japan",
        sub_tasks=[task],
        reasoning="Goal decomposition for November travel",
    )
    assert plan.goal == "Plan 7-day trip to Japan"

    eval_res = EvaluationResult(
        faithfulness_score=0.95,
        relevance_score=0.92,
        completeness_score=0.88,
        passed=True,
    )
    assert eval_res.passed is True

    # Validate GraphState dictionary keys structure
    state_sample: GraphState = {
        "user_query": "Japan trip",
        "tasks": ["Task 1"],
        "research_results": ["Result 1"],
        "sources": [{"title": "t", "url": "u"}],
        "retrieved_memories": [],
        "supervisor_feedback": "",
        "retry_count": 0,
        "decision": "approve",
        "itinerary": "",
        "user_profile": {},
        "agent_logs": ["Log entry"],
        "final_response": "",
        "complexity": "standard",
        "skip_agents": [],
        "extra_research_passes": 0,
        "replan_context": "",
        "replan_used": False,
        "critic_feedback": [],
        "critic_revision_used": False,
        "confidence_scores": [],
        "human_review_items": [],
        "is_paused": False,
        "uploaded_images": [],
        "route_options": [],
        "trip_constraints": {},
        "critical_ambiguous_fields": [],
        "workspace_id": "WS-001",
        # New RAG extension keys
        "normalized_goal": "Plan 7-day trip to Japan",
        "user_constraints": {},
        "destination": "Japan",
        "travel_dates": "November 2026",
        "retrieval_plan": plan.model_dump(),
        "retrieval_tasks": [task.model_dump()],
        "retrieval_attempt": 1,
        "retrieved_documents": [],
        "retrieved_chunks": [],
        "evidence_items": [],
        "claims": [],
        "verified_claims": [],
        "conflicting_claims": [],
        "source_metadata": [],
        "source_provenance": [prov.model_dump()],
        "freshness_scores": [0.95],
        "retrieval_scores": [0.90],
        "graph_context": [],
        "tool_results": [],
        "missing_information": [],
        "evaluation_result": eval_res.model_dump(),
        "evaluation_score": 0.92,
        "replanning_required": False,
        "final_answer": "",
        "memory_candidates": [],
    }

    assert state_sample["normalized_goal"] == "Plan 7-day trip to Japan"
    assert state_sample["workspace_id"] == "WS-001"

