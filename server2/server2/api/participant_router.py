from fastapi import APIRouter, Path
from server2.schemas.models import EventParticipant
from server2.repository.participant_repository import ParticipantRepository
from pydantic import BaseModel

router = APIRouter()
repo = ParticipantRepository()

class AddParticipantRequest(BaseModel):
    agent_id: str

@router.post("/events/{event_id}/participants", response_model=EventParticipant)
def add_participant(event_id: str = Path(...), req: AddParticipantRequest = None):
    return repo.add_participant(event_id, req.agent_id)

@router.get("/events/{event_id}/participants", response_model=list[EventParticipant])
def list_participants(event_id: str = Path(...)):
    return repo.list_participants(event_id) 