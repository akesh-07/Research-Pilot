from fastapi import APIRouter, HTTPException
from app.schemas.critic import CriticRequest, CriticResponse
from app.agents.critic_agent import critic_agent
from app.core.logging import logger

router = APIRouter()


@router.post("/evaluate", response_model=CriticResponse)
def evaluate_hypotheses(request: CriticRequest):
    """Critique candidate hypotheses against evidence and return ranked verdicts."""
    try:
        return critic_agent.process(request)
    except Exception as e:
        logger.error(f"Error in Critic & Evidence Agent: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to critique hypotheses")
