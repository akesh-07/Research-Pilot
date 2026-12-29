from fastapi import APIRouter, HTTPException
from app.schemas.hypothesis import HypothesisRequest, HypothesisResponse
from app.agents.hypothesis_agent import hypothesis_agent
from app.core.logging import logger

router = APIRouter()


@router.post("/generate", response_model=HypothesisResponse)
def generate_hypotheses(request: HypothesisRequest):
    """Identify research gaps and generate testable drug discovery hypotheses."""
    try:
        return hypothesis_agent.process(request)
    except Exception as e:
        logger.error(f"Error in Hypothesis Generator Agent: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to generate hypotheses")
