from fastapi import APIRouter, HTTPException, Path
from server2.schemas.models import SlotWeight
from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository
from server2.utils.uuid_utils import new_uuid

router = APIRouter()
repo = SlotWeightCrudRepository()

@router.post("/slots/{slot_id}/weights", response_model=SlotWeight)
def create_weight(slot_id: str, weight: SlotWeight):
    weight.weight_id = new_uuid()
    weight.slot_id = slot_id
    return repo.create_weight(weight)

@router.get("/slots/{slot_id}/weights", response_model=list[SlotWeight])
def list_weights(slot_id: str):
    return repo.list_weights(slot_id)

@router.get("/slot_weights/{weight_id}", response_model=SlotWeight)
def get_weight(weight_id: str = Path(...)):
    weight = repo.get_weight(weight_id)
    if not weight:
        raise HTTPException(status_code=404, detail="Weight not found")
    return weight

@router.put("/slot_weights/{weight_id}", response_model=SlotWeight)
def update_weight(weight_id: str, weight: SlotWeight):
    updated = repo.update_weight(weight_id, weight)
    if not updated:
        raise HTTPException(status_code=404, detail="Weight not found")
    return updated

@router.delete("/slot_weights/{weight_id}")
def delete_weight(weight_id: str):
    if not repo.delete_weight(weight_id):
        raise HTTPException(status_code=404, detail="Weight not found")
    return {"status": "deleted"} 