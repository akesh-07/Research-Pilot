from pydantic import BaseModel, Field
from typing import List, Optional
from app.schemas.literature import PaperSummary


class HypothesisRequest(BaseModel):
    research_question: str
    goals: Optional[str] = None
    constraints: Optional[str] = None
    supervisor_task: Optional[str] = None
    literature_summaries: List[PaperSummary] = []
    literature_synthesis: Optional[str] = ""
    num_hypotheses: Optional[int] = Field(default=4, ge=1, le=6)
    fast_mode: bool = False
    model: Optional[str] = None


class ResearchGap(BaseModel):
    gap_id: str
    title: str
    description: str
    supporting_sources: List[str] = []


class CrossPaperConnection(BaseModel):
    connection_id: str
    theme: str
    papers_involved: List[str] = []
    insight: str


class HypothesisItem(BaseModel):
    id: str
    title: str
    statement: str
    perspective: str
    is_primary: bool = False
    mechanistic_rationale: str
    evidence_basis: List[str] = []
    addressed_gap: Optional[str] = None
    cross_paper_synthesis: Optional[str] = None
    testable_predictions: List[str] = []
    potential_risks: List[str] = []
    confidence_score: Optional[float] = None


class HypothesisResponse(BaseModel):
    research_question: str
    research_gaps: List[ResearchGap] = []
    cross_paper_connections: List[CrossPaperConnection] = []
    hypotheses: List[HypothesisItem] = []
    overall_reasoning_summary: str = ""
