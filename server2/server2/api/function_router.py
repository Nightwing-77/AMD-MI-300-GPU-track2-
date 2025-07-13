from fastapi import APIRouter, Depends
from server2.infrastructure.nats_client import NATSClient
from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository
from server2.repository.slot_crud_repository import SlotCrudRepository
from server2.repository.event_repository import EventRepository
from server2.core.recommendation import RecommendationEngine
from datetime import datetime, timedelta
import json
import uuid
from typing import Dict, List, Optional
import inspect

router = APIRouter()
weight_repo = SlotWeightCrudRepository()
slot_repo = SlotCrudRepository()
event_repo = EventRepository()
recommendation_engine = RecommendationEngine()

def get_nats_client():
    from server2.main import nats_client
    return nats_client

# Function registry for NATS-based calls
FUNCTION_REGISTRY = {}

def register_function(name: str):
    """Decorator to register functions for NATS calls"""
    def decorator(func):
        FUNCTION_REGISTRY[name] = func
        return func
    return decorator

@register_function("get_weights_for_day")
async def get_weights_for_day(date: str, event_id: str) -> List[Dict]:
    """Get all weights for a specific day"""
    # Get all slots for the event on that date
    slots = slot_repo.list_slots(event_id)
    day_slots = [slot for slot in slots if slot.start_time.startswith(date)]
    
    result = []
    for slot in day_slots:
        weights = weight_repo.list_weights(slot.slot_id)
        result.append({
            "slot": slot.dict(),
            "weights": [weight.dict() for weight in weights]
        })
    return result

@register_function("get_weights_for_duration")
async def get_weights_for_duration(start_time: str, end_time: str, event_id: str) -> List[Dict]:
    """Get weights for a specific time duration"""
    slots = slot_repo.list_slots(event_id)
    duration_slots = [
        slot for slot in slots 
        if slot.start_time >= start_time and slot.end_time <= end_time
    ]
    
    result = []
    for slot in duration_slots:
        weights = weight_repo.list_weights(slot.slot_id)
        result.append({
            "slot": slot.dict(),
            "weights": [weight.dict() for weight in weights]
        })
    return result

@register_function("get_available_slots")
async def get_available_slots(event_id: str, date: str = None) -> List[Dict]:
    """Get all available slots for an event"""
    slots = slot_repo.list_slots(event_id)
    if date:
        slots = [slot for slot in slots if slot.start_time.startswith(date)]
    
    available_slots = [slot for slot in slots if slot.status == "available"]
    return [slot.dict() for slot in available_slots]

@register_function("get_connected_agents")
async def get_connected_agents(event_id: str) -> List[Dict]:
    """Get all agents connected to an event"""
    # This would need to be implemented based on your agent tracking
    # For now, return empty list
    return []

@register_function("get_all_slots_for_event")
async def get_all_slots_for_event(event_id: str) -> list:
    """Return all slots for the given event (no weights)."""
    slots = slot_repo.list_slots(event_id)
    return [slot.dict() for slot in slots]

@register_function("get_slots_above_threshold")
async def get_slots_above_threshold(event_id: str) -> list:
    """Return all slots for the event where the sum of weights for the slot exceeds the event's threshold."""
    event = event_repo.get_event(event_id)
    if not event or event.threshold is None:
        return []
    threshold = event.threshold
    slots = slot_repo.list_slots(event_id)
    result = []
    for slot in slots:
        weights = weight_repo.list_weights(slot.slot_id)
        total_weight = sum(w.weight for w in weights)
        if total_weight > threshold:
            result.append({
                "slot": slot.dict(),
                "total_weight": total_weight,
                "weights": [w.dict() for w in weights]
            })
    return result

async def handle_function_request(msg):
    """Handle incoming function requests from agents"""
    nats_client = get_nats_client()
    try:
        data = json.loads(msg.data.decode())
        request_id = data.get("request_id")
        function_name = data.get("function")
        params = data.get("params", {})
        agent_id = data.get("agent_id")
        
        if not function_name or function_name not in FUNCTION_REGISTRY:
            response = {
                "request_id": request_id,
                "status": "error",
                "error": f"Function '{function_name}' not found",
                "data": None
            }
        else:
            func = FUNCTION_REGISTRY[function_name]
            sig = inspect.signature(func)
            missing = [p for p in sig.parameters if p not in params and sig.parameters[p].default == inspect.Parameter.empty]
            if missing:
                response = {
                    "request_id": request_id,
                    "status": "error",
                    "error": f"Missing required params: {missing}",
                    "data": None
                }
            else:
                try:
                    result = await func(**params)
                    response = {
                        "request_id": request_id,
                        "status": "success",
                        "data": result,
                        "error": None
                    }
                except Exception as e:
                    response = {
                        "request_id": request_id,
                        "status": "error",
                        "error": f"Function execution error: {str(e)}",
                        "data": None
                    }
        # Send response back to the requesting agent
        response_subject = f"calendar.server.response.{agent_id}"
        await nats_client.publish(response_subject, json.dumps(response).encode())
        
    except Exception as e:
        # Send error response
        response = {
            "request_id": data.get("request_id") if 'data' in locals() else None,
            "status": "error",
            "error": f"Internal server error: {str(e)}",
            "data": None
        }
        response_subject = f"calendar.server.response.{data.get('agent_id') if 'data' in locals() else ''}"
        try:
            await nats_client.publish(response_subject, json.dumps(response).encode())
        except Exception as pub_e:
            # Log but do not crash
            print(f"[NATS] Failed to publish error response: {pub_e}")
    finally:
        try:
            await msg.ack()
        except Exception as ack_e:
            print(f"[NATS] Failed to ack message: {ack_e}")

# Register the handler with NATS
async def setup_function_handler(nats_client: NATSClient):
    """Setup NATS subscription for function requests"""
    await nats_client.subscribe("calendar.server.function.*", handle_function_request)

# Export for main.py to call
async def initialize_function_handler():
    """Initialize the function handler"""
    nats_client = get_nats_client()
    await setup_function_handler(nats_client) 