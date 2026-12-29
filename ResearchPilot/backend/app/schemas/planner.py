from pydantic import BaseModel
from typing import List, Optional
from app.schemas.critic import HypothesisCritique
from app.schemas.hypothesis import HypothesisItem
from app.schemas.literature import PaperSummary


class PlannerRequest(BaseModel):
    research_question: str
    goals: Optional[str] = None
    constraints: Optional[str] = None
    supervisor_task: Optional[str] = None
    compilation_task: Optional[str] = None
    hypotheses: List[HypothesisItem] = []
    critiques: List[HypothesisCritique] = []
    top_recommended_hypothesis_id: Optional[str] = None
    literature_summaries: List[PaperSummary] = []
    literature_synthesis: Optional[str] = ""
    fast_mode: bool = False
    model: Optional[str] = None


class RefinedHypothesis(BaseModel):
    hypothesis_id: str
    original_title: str
    refined_title: str
    refined_statement: str
    refinement_rationale: str
    critic_feedback_addressed: List[str] = []
    evidence_integration: List[str] = []
    is_primary_refined: bool = False
    updated_confidence: Optional[float] = None


class PlanPhase(BaseModel):
    phase_id: str
    phase_name: str
    timeline: str
    methods: List[str] = []
    assays_or_tools: List[str] = []
    deliverables: List[str] = []
    success_criteria: str = ""


class DetailedResearchPlan(BaseModel):
    plan_title: str
    objective: str
    primary_hypothesis: str
    methodology_phases: List[PlanPhase] = []
    required_resources: List[str] = []
    expected_results: List[str] = []
    interpretation_guide: str = ""
    next_steps: List[str] = []
    timeline_summary: str = ""
    risk_mitigations: List[str] = []


class PlannerResponse(BaseModel):
    research_question: str
    refined_hypotheses: List[RefinedHypothesis] = []
    research_plan: Optional[DetailedResearchPlan] = None
    overall_summary: str = ""
