from typing import Any
from dotenv import load_dotenv

load_dotenv()

from pydantic import BaseModel, Field
from services.completeness_evaluator import (
    ResearchCompletenessResult,
    evaluate_research_completeness,
)


# ---------------------------------------------------
# OUTPUT SCHEMA
# ---------------------------------------------------

class SupervisorDecision(BaseModel):
    decision: str = Field(
        description="Either 'approve' or 'retry'"
    )
    feedback: str = Field(
        description="Detailed completeness breakdown and explanation of decision"
    )
    completeness_result: ResearchCompletenessResult | None = Field(
        default=None,
        description="Structured ResearchCompletenessResult output"
    )


# ---------------------------------------------------
# STRUCTURED SUPERVISOR EVALUATOR CLASS
# ---------------------------------------------------

class StructuredSupervisorAgent:
    """
    Supervisor Agent powered by deterministic ResearchCompletenessEvaluator.
    Prevents LLMs from using non-deterministic math for completeness aggregation.
    """

    def invoke(self, input_data: dict[str, Any]) -> SupervisorDecision:
        if isinstance(input_data, dict):
            user_query = input_data.get("user_query", "")
            research_results = input_data.get("research_results", [])
            tasks = input_data.get("tasks", [])
            verified_claims = input_data.get("verified_claims", [])
            confidence_scores = input_data.get("confidence_scores", [])
            retry_count = input_data.get("retry_count", 0)
        else:
            user_query = str(input_data)
            research_results = []
            tasks = []
            verified_claims = []
            confidence_scores = []
            retry_count = 0

        eval_res = evaluate_research_completeness(
            research_results=research_results,
            tasks=tasks,
            verified_claims=verified_claims,
            confidence_scores=confidence_scores,
            user_query=user_query,
            retry_count=retry_count,
        )

        decision = "approve" if eval_res.recommendation in ("APPROVED", "HUMAN_REVIEW_REQUIRED") else "retry"
        feedback = (
            f"[{eval_res.recommendation}] {eval_res.recommendation_reason} | "
            f"Scores: {eval_res.category_scores}"
        )

        return SupervisorDecision(
            decision=decision,
            feedback=feedback,
            completeness_result=eval_res,
        )


supervisor_agent = StructuredSupervisorAgent()