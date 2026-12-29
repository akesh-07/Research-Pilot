from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.local_llm_service import local_llm_service
from app.core.logging import logger

router = APIRouter()


class SwitchModelRequest(BaseModel):
    model: str


@router.get("")
def get_models():
    """List installed LM Studio models and their current load state."""
    return local_llm_service.list_available_models()


@router.post("/switch")
def switch_model(request: SwitchModelRequest):
    """Load the requested LM Studio model and return the refreshed model list."""
    try:
        result = local_llm_service.ensure_model_loaded(request.model)
        return {
            **result,
            **local_llm_service.list_available_models(),
        }
    except Exception as e:
        logger.error(f"Failed to switch LM Studio model to {request.model}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to load model '{request.model}': {str(e)}")
