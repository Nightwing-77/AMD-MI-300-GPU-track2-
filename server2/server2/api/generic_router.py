from fastapi import APIRouter, Path
from server2.repository.slot_crud_repository import SlotCrudRepository
from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository

router = APIRouter()
slot_repo = SlotCrudRepository()
weight_repo = SlotWeightCrudRepository()

@router.get("/slots")
def get_all_slots():
    # Returns all slots in the system (across all events)
    # slot_repo.list_slots(event_id) expects event_id, so we need to fetch all slots
    # We'll use a direct query for all slots
    import sqlite3
    from server2.infrastructure.db import DB_PATH
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('SELECT * FROM slots')
    rows = cur.fetchall()
    conn.close()
    from server2.schemas.models import Slot
    return [Slot(
        slot_id=row[0], event_id=row[1], start_time=row[2], end_time=row[3], duration=row[4], status=row[5]
    ) for row in rows]

@router.get("/events/{event_id}/slots_with_weights")
def get_slots_with_weights(event_id: str = Path(...)):
    slots = slot_repo.list_slots(event_id)
    result = []
    for slot in slots:
        weights = weight_repo.list_weights(slot.slot_id)
        result.append({
            "slot": slot,
            "weights": weights
        })
    return result 