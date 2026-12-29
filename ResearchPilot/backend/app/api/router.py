from fastapi import APIRouter
from app.api.routes import research, supervisor, literature, hypothesis, critic, planner, models

api_router = APIRouter()

api_router.include_router(research.router, prefix="/research", tags=["Research Input"])
api_router.include_router(supervisor.router, prefix="/supervisor", tags=["Supervisor Agent"])
api_router.include_router(literature.router, prefix="/literature", tags=["Literature Agent"])
api_router.include_router(hypothesis.router, prefix="/hypothesis", tags=["Hypothesis Generator Agent"])
api_router.include_router(critic.router, prefix="/critic", tags=["Critic & Evidence Agent"])
api_router.include_router(planner.router, prefix="/planner", tags=["Refinement & Research Planner Agent"])
api_router.include_router(models.router, prefix="/models", tags=["LM Studio Models"])
