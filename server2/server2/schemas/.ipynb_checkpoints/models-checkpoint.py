from pydantic import BaseModel, Field, validator
from typing import Optional, List
import re

UTC_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})$")

def validate_utc(value: Optional[str]) -> Optional[str]:
    if value is not None and not UTC_REGEX.match(value):
        raise ValueError("Datetime must be in UTC ISO 8601 format (e.g., 2024-06-01T10:00:00Z or 2024-06-01T10:00:00+00:00)")
    return value

class Event(BaseModel):
    event_id: str
    name: str
    about: Optional[str] = None
    type: Optional[str] = None
    additional_bias: Optional[str] = None  # JSON string
    creator_id: str
    start_date: Optional[str] = None  # ISO format
    postponed: Optional[bool] = False
    threshold: Optional[float] = None
    cancelled: Optional[bool] = False
    finalized_slot_id: Optional[str] = None

    _validate_start_date = validator('start_date', allow_reuse=True)(validate_utc)

class Agent(BaseModel):
    agent_id: str
    name: Optional[str] = None
    timezone: Optional[str] = None
    personality: Optional[str] = None
    last_active: Optional[str] = None  # ISO format

    _validate_last_active = validator('last_active', allow_reuse=True)(validate_utc)

class EventParticipant(BaseModel):
    event_id: str
    agent_id: str

class Slot(BaseModel):
    slot_id: str
    event_id: str
    start_time: str  # ISO format
    end_time: str    # ISO format
    duration: int    # minutes
    status: Optional[str] = "available"

    _validate_start_time = validator('start_time', allow_reuse=True)(validate_utc)
    _validate_end_time = validator('end_time', allow_reuse=True)(validate_utc)

class SlotWeight(BaseModel):
    weight_id: str
    slot_id: str
    agent_id: str
    weight: float
    timestamp: str  # ISO format

    _validate_timestamp = validator('timestamp', allow_reuse=True)(validate_utc) 