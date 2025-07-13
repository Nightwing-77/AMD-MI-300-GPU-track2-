from fastapi import APIRouter, HTTPException, Path, Body
from server2.schemas.models import Slot
from server2.repository.slot_crud_repository import SlotCrudRepository
from server2.utils.uuid_utils import new_uuid
from pydantic import BaseModel
from datetime import datetime, timedelta

router = APIRouter()
repo = SlotCrudRepository()

class BulkSlotCreateRequest(BaseModel):
    start_date: str  # YYYY-MM-DD
    end_date: str = None  # YYYY-MM-DD, optional
    start_hour: int = 0
    end_hour: int = 24
    slot_duration_minutes: int = 60
    status: str = "available"

@router.post("/events/{event_id}/slots", response_model=Slot)
def create_slot(event_id: str, slot: Slot):
    slot.slot_id = new_uuid()
    slot.event_id = event_id
    return repo.create_slot(slot)

@router.post("/events/{event_id}/slots/bulk_create")
def bulk_create_slots(event_id: str, req: BulkSlotCreateRequest = Body(...)):
    # Parse dates
    start_date = datetime.strptime(req.start_date, "%Y-%m-%d")
    end_date = datetime.strptime(req.end_date, "%Y-%m-%d") if req.end_date else start_date
    slots = []
    curr_date = start_date
    while curr_date <= end_date:
        for hour in range(req.start_hour, req.end_hour):
            slot_start = curr_date.replace(hour=hour, minute=0, second=0, microsecond=0)
            slot_end = slot_start + timedelta(minutes=req.slot_duration_minutes)
            # Only create slots that fit within the hour range
            if slot_end.hour > req.end_hour or (slot_end.date() > curr_date.date()):
                continue
            slot = Slot(
                slot_id=new_uuid(),
                event_id=event_id,
                start_time=slot_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                end_time=slot_end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                duration=req.slot_duration_minutes,
                status=req.status
            )
            repo.create_slot(slot)
            slots.append(slot)
        curr_date += timedelta(days=1)
    return {"created": len(slots), "slots": slots}

@router.get("/events/{event_id}/slots", response_model=list[Slot])
def list_slots(event_id: str):
    return repo.list_slots(event_id)

@router.get("/slots/{slot_id}", response_model=Slot)
def get_slot(slot_id: str = Path(...)):
    slot = repo.get_slot(slot_id)
    if not slot:
        raise HTTPException(status_code=404, detail="Slot not found")
    return slot

@router.put("/slots/{slot_id}", response_model=Slot)
def update_slot(slot_id: str, slot: Slot):
    updated = repo.update_slot(slot_id, slot)
    if not updated:
        raise HTTPException(status_code=404, detail="Slot not found")
    return updated

@router.delete("/slots/{slot_id}")
def delete_slot(slot_id: str):
    if not repo.delete_slot(slot_id):
        raise HTTPException(status_code=404, detail="Slot not found")
    return {"status": "deleted"} 