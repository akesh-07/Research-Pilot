from fastapi import APIRouter, HTTPException
from app.schemas.planner import PlannerRequest, PlannerResponse
from app.agents.planner_agent import planner_agent
from app.core.logging import logger

router = APIRouter()


@router.post("/refine-and-plan", response_model=PlannerResponse)
def refine_and_plan(request: PlannerRequest):
    """Refine hypotheses using critic feedback and optionally build a research plan."""
    try:
        return planner_agent.process(request)
    except Exception as e:
        logger.error(f"Error in Refinement & Research Planner Agent: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to refine hypotheses and create research plan")
