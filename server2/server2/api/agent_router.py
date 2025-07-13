from fastapi import APIRouter, HTTPException, Path
from server2.schemas.models import Agent
from server2.repository.agent_repository import AgentRepository
from server2.utils.uuid_utils import new_uuid
from uuid import UUID

router = APIRouter()
repo = AgentRepository()

@router.post("/agents", response_model=Agent)
def create_agent(agent: Agent):
    agent.agent_id = new_uuid()
    return repo.create_agent(agent)

@router.get("/agents", response_model=list[Agent])
def list_agents():
    return repo.list_agents()

@router.get("/agents/{agent_id}", response_model=Agent)
def get_agent(agent_id: str = Path(...)):
    agent = repo.get_agent(agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent

@router.put("/agents/{agent_id}", response_model=Agent)
def update_agent(agent_id: str, agent: Agent):
    updated = repo.update_agent(agent_id, agent)
    if not updated:
        raise HTTPException(status_code=404, detail="Agent not found")
    return updated

@router.delete("/agents/{agent_id}")
def delete_agent(agent_id: str):
    if not repo.delete_agent(agent_id):
        raise HTTPException(status_code=404, detail="Agent not found")
    return {"status": "deleted"} 