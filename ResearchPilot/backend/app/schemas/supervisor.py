from pydantic import BaseModel
from typing import List, Optional

class AgentTask(BaseModel):
    agent: str
    task: str

class SupervisorResponse(BaseModel):
    is_relevant: bool = True
    rejection_reason: Optional[str] = None
    workflow_name: str = ""
    agent_tasks: List[AgentTask] = []
