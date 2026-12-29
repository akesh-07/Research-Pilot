from pydantic import BaseModel
from typing import List, Optional
from app.schemas.hypothesis import HypothesisItem, ResearchGap
from app.schemas.literature import PaperSummary


class CriticRequest(BaseModel):
    research_question: str
    goals: Optional[str] = None
    constraints: Optional[str] = None
    supervisor_task: Optional[str] = None
    hypotheses: List[HypothesisItem] = []
    research_gaps: List[ResearchGap] = []
    literature_summaries: List[PaperSummary] = []
    literature_synthesis: Optional[str] = ""
    fast_mode: bool = False
    model: Optional[str] = None


class HypothesisCritique(BaseModel):
    hypothesis_id: str
    hypothesis_title: str
    verdict: str  # e.g., "Strongly Supported", "Moderately Supported", "Speculative / High Risk", "Weak / Refuted"
    overall_score: float
    summary: str = ""
    scientific_plausibility: str = ""
    plausibility_score: Optional[float] = None
    supporting_evidence: List[str] = []
    contradicting_evidence: List[str] = []
    novelty_check: str = ""
    novelty_score: Optional[float] = None
    assumption_checking: List[str] = []
    testability: str = ""
    testability_score: Optional[float] = None
    weaknesses: List[str] = []
    evidence_gaps: List[str] = []
    recommended_mitigations: List[str] = []


class CriticResponse(BaseModel):
    research_question: str
    critiques: List[HypothesisCritique] = []
    ranked_hypothesis_ids: List[str] = []
    top_recommended_hypothesis_id: Optional[str] = None
    overall_critique_summary: str = ""
