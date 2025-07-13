from fastapi import APIRouter, Depends, HTTPException
from server2.schemas.models import Event
from server2.repository.event_repository import EventRepository
from server2.infrastructure.nats_client import NATSClient
from server2.utils.uuid_utils import new_uuid
from fastapi import Body

router = APIRouter()
event_repo = EventRepository()

def get_nats_client():
    # Dependency for NATS client
    from server2.main import nats_client
    return nats_client

@router.post("/events", response_model=Event)
def create_event(event: Event):
    # Do not overwrite event_id; allow client to provide any string
    return event_repo.create_event(event)

@router.post("/events/{event_id}/postpone")
def postpone_event(event_id: str, nats: NATSClient = Depends(get_nats_client)):
    updated = event_repo.update_event_postponed(event_id, True)
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    event = event_repo.get_event(event_id)
    # Broadcast postponement
    msg = {
        "type": "event_postponed",
        "event_id": event_id,
        "event": event.dict()
    }
    import json
    nats.publish("calendar.client.general.broadcast", json.dumps(msg).encode())
    return {"status": "postponed", "event": event}

@router.post("/events/{event_id}/cancel")
def cancel_event(event_id: str, nats: NATSClient = Depends(get_nats_client)):
    updated = event_repo.update_event_cancelled(event_id, True)
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    event = event_repo.get_event(event_id)
    # Broadcast cancellation
    msg = {
        "type": "event_cancelled",
        "event_id": event_id,
        "event": event.dict()
    }
    import json
    nats.publish("calendar.client.general.broadcast", json.dumps(msg).encode())
    return {"status": "cancelled", "event": event}

@router.get("/events", response_model=list[Event])
def list_events():
    return event_repo.list_events()

@router.post("/events/{event_id}/finalize_slot/{slot_id}")
def finalize_slot(event_id: str, slot_id: str, nats: NATSClient = Depends(get_nats_client)):
    updated = event_repo.set_finalized_slot(event_id, slot_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    event = event_repo.get_event(event_id)
    # Broadcast finalized slot
    msg = {
        "type": "event_finalized",
        "event_id": event_id,
        "finalized_slot_id": slot_id,
        "event": event.dict()
    }
    import json
    nats.publish("calendar.client.general.broadcast", json.dumps(msg).encode())
    return {"status": "finalized", "event": event} 