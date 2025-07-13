import sys
import asyncio
import os
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import List, Optional
import json
import datetime
from datetime import timezone
import re
from openai import OpenAI
from geopy.geocoders import Nominatim
from timezonefinder import TimezoneFinder
from zoneinfo import ZoneInfo
import uvicorn
import requests

# Import DB components from server2
from server2.infrastructure.db import init_db, get_connection
from server2.api import event_router, participant_router, recommendation_router, broadcast_router, agent_router, slot_router, slot_weight_router, generic_router
from server2.infrastructure.nats_client import NATSClient
from server2.repository.agent_repository import AgentRepository
from server2.repository.participant_repository import ParticipantRepository
from server2.utils.uuid_utils import new_uuid
from server2.schemas.models import Agent
from server2.api.function_router import initialize_function_handler

app = FastAPI()
nats_client = NATSClient()

agent_repo = AgentRepository()
participant_repo = ParticipantRepository()

SERVER_ID = os.environ.get('SERVER_ID', 'server2-12345')

# ------------------ LLM Setup ------------------ #
client = OpenAI(api_key="NULL", base_url="http://localhost:3000/v1", timeout=None, max_retries=0)
MODEL_PATH = "/home/user/Models/deepseek-ai/DeepSeek-R1-Distill-Llama-70B"

# ------------------ Pydantic Models ------------------ #
class Attendee(BaseModel):
    email: str

class MeetingRequest(BaseModel):
    Request_id: str
    Datetime: str
    Location: str
    From: str
    Attendees: List[Attendee]
    Subject: str
    EmailContent: str
    occupied_slots: Optional[List[dict]] = None  # From Agent1

async def call_llm_extract_parallel(email_text):
    """Send 3 parallel requests to vLLM and use the first valid response"""
    import asyncio
    import aiohttp
    
    # Quick health check
    try:
        import requests
        print("[LLM] Checking vLLM server health...")
        health_response = requests.get("http://localhost:3000/v1/models", timeout=3)
        print(f"[LLM] Health check status: {health_response.status_code}")
        if health_response.status_code != 200:
            print(f"[LLM] vLLM server health check failed, using default values")
            return {
                "time_constraint": "next week",
                "duration": 30,
                "meeting_mode": "normal"
            }
    except Exception as e:
        print(f"[LLM] vLLM server health check failed: {e}")
        return {
            "time_constraint": "next week",
            "duration": 30,
            "meeting_mode": "normal"
        }
    
    # Get current date and time
    current_datetime = datetime.datetime.now()
    current_date = current_datetime.strftime("%Y-%m-%d")
    current_time = current_datetime.strftime("%H:%M:%S")
    current_month = current_datetime.strftime("%B")
    current_year = current_datetime.strftime("%Y")
    
    # Define the prompt
    # Define the prompt
    prompt = f"""
You are an AI assistant. Extract the following from the input EmailContent:
Current Context:
- Date: {current_date}
- Time: {current_time}
- Month: {current_month}
- Year: {current_year}

1. `time_constraint`: (e.g., "Thursday", "next week", "tomorrow")
2. `duration`: (in minutes, default to 30 if not mentioned)
3. `meeting_mode`: Analyze the urgency and tone of the email to determine the meeting mode:
   - "urgent": For emails with words like "ASAP", "immediately", "urgent", "critical", "emergency", "right away"
   - "very_urgent": For emails with extreme urgency like "CRITICAL", "EMERGENCY", "drop everything", "life or death", "immediate action required"
   - "best_availability": For emails requesting the best time for everyone, "whenever works", "flexible", "convenient time"
   - "precise_time": For emails with specific time requests like "9 AM", "3:30 PM", "Thursday 2 PM", "Friday 10:30"
   - "normal": Default mode for regular meeting requests
4. `precise_time`: If the user requests a specific time, extract it as an ISO 8601 string (e.g., "2025-07-18T09:00:00+05:30"). Otherwise, leave as null.

IMPORTANT: Return ONLY a valid JSON object. No explanations, no comments, no additional text.

{{
  "time_constraint": "<string>",
  "duration": <integer>,
  "meeting_mode": "<urgent|very_urgent|best_availability|precise_time|normal>",
  "precise_time": "<ISO8601 string or null>"
}}

EmailContent: {email_text}
"""
    # Prepare the request payload
    payload = {
        "model": MODEL_PATH,
        "temperature": 0.0,
        "max_tokens": 400,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }

    async def make_single_request(session, request_id):
        """Make a single request to vLLM"""
        try:
            print(f"[LLM] Making request {request_id} to vLLM server...")
            async with session.post(
                "http://localhost:3000/v1/chat/completions",
                json=payload,
                timeout=aiohttp.ClientTimeout(total=15)  # Increased timeout to 15 seconds
            ) as response:
                print(f"[LLM] Request {request_id} got response status: {response.status}")
                if response.status == 200:
                    data = await response.json()
                    content = data["choices"][0]["message"]["content"].strip()
                    print(f"[LLM] Request {request_id} raw response: {content[:200]}...")
                    
                    # Try to extract JSON
                    try:
                        match = re.search(r"\{[\s\S]*\}", content)
                        if match:
                            result = json.loads(match.group(0))
                            # Validate required fields
                            if all(key in result for key in ["time_constraint", "duration", "meeting_mode"]):
                                print(f"[LLM] Request {request_id} succeeded with valid JSON: {result}")
                                return result
                            else:
                                print(f"[LLM] Request {request_id} returned incomplete JSON: {result}")
                        else:
                            print(f"[LLM] Request {request_id} returned no JSON in response")
                    except json.JSONDecodeError as json_err:
                        print(f"[LLM] Request {request_id} returned invalid JSON: {json_err}")
                else:
                    print(f"[LLM] Request {request_id} failed with status {response.status}")
                    try:
                        error_text = await response.text()
                        print(f"[LLM] Request {request_id} error response: {error_text}")
                    except:
                        pass
        except asyncio.TimeoutError:
            print(f"[LLM] Request {request_id} timed out after 15 seconds")
        except Exception as e:
            print(f"[LLM] Request {request_id} failed with error: {type(e).__name__}: {e}")
        
        return None

    # Make 3 parallel requests
    async with aiohttp.ClientSession() as session:
        tasks = [
            make_single_request(session, i+1) 
            for i in range(3)
        ]
        
        # Wait for the first valid response
        for completed_task in asyncio.as_completed(tasks):
            result = await completed_task
            if result is not None:
                print(f"[LLM] Using first valid response from parallel requests")
                return result
    
    # If all requests failed, return default
    print("[LLM] All parallel requests failed, using default values")
    return {
        "time_constraint": "next week",
        "duration": 30,
        "meeting_mode": "normal"
    }

def call_llm_extract_sync(email_text):
    """Synchronous version of LLM extraction using requests"""
    import requests
    import time
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed
    
    # Quick health check
    try:
        print("[LLM] Checking vLLM server health...")
        health_response = requests.get("http://localhost:3000/v1/models", timeout=3)
        print(f"[LLM] Health check status: {health_response.status_code}")
        if health_response.status_code != 200:
            print(f"[LLM] vLLM server health check failed, using default values")
            return {
                "time_constraint": "next week",
                "duration": 30,
                "meeting_mode": "normal"
            }
    except Exception as e:
        print(f"[LLM] vLLM server health check failed: {e}")
        return {
            "time_constraint": "next week",
            "duration": 30,
            "meeting_mode": "normal"
        }
    
    # Get current date and time
    current_datetime = datetime.datetime.now()
    current_date = current_datetime.strftime("%Y-%m-%d")
    current_time = current_datetime.strftime("%H:%M:%S")
    current_month = current_datetime.strftime("%B")
    current_year = current_datetime.strftime("%Y")
    # Define the prompt
    prompt = f"""
You are an AI assistant. Extract the following from the input EmailContent:
Current Context:
- Date: {current_date}
- Time: {current_time}
- Month: {current_month}
- Year: {current_year}

1. `time_constraint`: (e.g., "Thursday", "next week", "tomorrow")
2. `duration`: (in minutes, default to 30 if not mentioned)
3. `meeting_mode`: Analyze the urgency and tone of the email to determine the meeting mode:
   - "urgent": For emails with words like "ASAP", "immediately", "urgent", "critical", "emergency", "right away"
   - "very_urgent": For emails with extreme urgency like "CRITICAL", "EMERGENCY", "drop everything", "life or death", "immediate action required"
   - "best_availability": For emails requesting the best time for everyone, "whenever works", "flexible", "convenient time"
   - "precise_time": For emails with specific time requests like "9 AM", "3:30 PM", "Thursday 2 PM", "Friday 10:30"
   - "normal": Default mode for regular meeting requests
4. `precise_time`: If the user requests a specific time, extract it as an ISO 8601 string (e.g., "2025-07-18T09:00:00+05:30"). Otherwise, leave as null.

IMPORTANT: Return ONLY a valid JSON object. No explanations, no comments, no additional text.

{{
  "time_constraint": "<string>",
  "duration": <integer>,
  "meeting_mode": "<urgent|very_urgent|best_availability|precise_time|normal>",
  "precise_time": "<ISO8601 string or null>"
}}

EmailContent: {email_text}
"""

    # Prepare the request payload
    payload = {
        "model": MODEL_PATH,
        "temperature": 0.0,
        "max_tokens": 400,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }

    def make_single_request(request_id):
        """Make a single request to vLLM"""
        try:
            print(f"[LLM] Making request {request_id} to vLLM server...")
            response = requests.post(
                "http://localhost:3000/v1/chat/completions",
                json=payload,
                timeout=15  # Increased timeout to 15 seconds
            )
            print(f"[LLM] Request {request_id} got response status: {response.status_code}")
            if response.status_code == 200:
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
                print(f"[LLM] Request {request_id} raw response: {content[:200]}...")
                
                # Try to extract JSON
                try:
                    match = re.search(r"\{[\s\S]*\}", content)
                    if match:
                        result = json.loads(match.group(0))
                        # Validate required fields
                        if all(key in result for key in ["time_constraint", "duration", "meeting_mode"]):
                            print(f"[LLM] Request {request_id} succeeded with valid JSON: {result}")
                            return result
                        else:
                            print(f"[LLM] Request {request_id} returned incomplete JSON: {result}")
                    else:
                        print(f"[LLM] Request {request_id} returned no JSON in response")
                except json.JSONDecodeError as json_err:
                    print(f"[LLM] Request {request_id} returned invalid JSON: {json_err}")
            else:
                print(f"[LLM] Request {request_id} failed with status {response.status_code}")
                try:
                    error_text = response.text
                    print(f"[LLM] Request {request_id} error response: {error_text}")
                except:
                    pass
        except requests.exceptions.Timeout:
            print(f"[LLM] Request {request_id} timed out after 15 seconds")
        except Exception as e:
            print(f"[LLM] Request {request_id} failed with error: {type(e).__name__}: {e}")
        
        return None

    # Make 3 parallel requests using ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = [
            executor.submit(make_single_request, i+1) 
            for i in range(3)
        ]
        
        # Wait for the first valid response
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                print(f"[LLM] Using first valid response from parallel requests")
                return result
    
    # If all requests failed, return default
    print("[LLM] All parallel requests failed, using default values")
    return {
        "time_constraint": "next week",
        "duration": 30,
        "meeting_mode": "normal"
    }

async def call_llm_extract(email_text):
    """Async function to extract meeting info from email content"""
    return call_llm_extract_sync(email_text)

def get_timezone_from_location(location_text):
    try:
        geolocator = Nominatim(user_agent="calendar_agent")
        location = geolocator.geocode(location_text)
        if not location:
            return ZoneInfo("Asia/Kolkata")
        tf = TimezoneFinder()
        tz_str = tf.timezone_at(lat=location.latitude, lng=location.longitude)
        return ZoneInfo(tz_str if tz_str else "Asia/Kolkata")
    except Exception:
        return ZoneInfo("Asia/Kolkata")

def overlaps(slot_start, slot_end, busy_start, busy_end):
    """Check if two time ranges overlap"""
    return slot_start < busy_end and slot_end > busy_start

def merge_busy_slots(attendee_slots):
    """Merge overlapping busy times into consolidated ranges - O(n log n)"""
    all_busy_times = []
    
    # Collect all busy times from all attendees
    for attendee_data in attendee_slots:
        for busy_slot in attendee_data.get("busy_slots", []):
            try:
                start = datetime.datetime.fromisoformat(busy_slot["StartTimeUTC"].replace("Z", "+00:00"))
                end = datetime.datetime.fromisoformat(busy_slot["EndTimeUTC"].replace("Z", "+00:00"))
                all_busy_times.append((start, end))
            except Exception as e:
                print(f"Error parsing busy slot: {e}")
    
    if not all_busy_times:
        return []
    
    # Sort by start time (required for merging) - O(n log n)
    all_busy_times.sort(key=lambda x: x[0])
    
    # Merge overlapping ranges - O(n)
    merged = []
    for start, end in all_busy_times:
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            # Extend the last range
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    
    return merged

def binary_search_overlap(slot_start, slot_end, merged_busy_times):
    """Binary search for overlap detection - O(log n)"""
    if not merged_busy_times:
        return False  # No conflicts
    
    left, right = 0, len(merged_busy_times) - 1
    
    while left <= right:
        mid = (left + right) // 2
        busy_start, busy_end = merged_busy_times[mid]
        
        if overlaps(slot_start, slot_end, busy_start, busy_end):
            return True  # Conflict found!
        
        if slot_start < busy_start:
            right = mid - 1  # Search left half
        else:
            left = mid + 1   # Search right half
    
    return False  # No conflicts

def calculate_slot_weight_optimized(slot_start, slot_end, attendee_slots):
    """Calculate weight for a slot using optimized time-based indexing"""
    weight = 0.0
    
    # Step 1: Merge all busy slots into consolidated ranges - O(m log m)
    merged_busy_times = merge_busy_slots(attendee_slots)
    
    # Step 2: Binary search for conflicts - O(log m)
    has_conflict = binary_search_overlap(slot_start, slot_end, merged_busy_times)
    
    if has_conflict:
        weight -= 0.7 # Single conflict penalty
        
        # Enhanced conflict penalty based on event summary
        # Find the conflicting event details
        for attendee_data in attendee_slots:
            for busy_slot in attendee_data.get("busy_slots", []):
                try:
                    busy_start = datetime.datetime.fromisoformat(busy_slot["StartTimeUTC"].replace("Z", "+00:00"))
                    busy_end = datetime.datetime.fromisoformat(busy_slot["EndTimeUTC"].replace("Z", "+00:00"))
                    
                    # Check if this busy slot conflicts with our slot
                    if overlaps(slot_start, slot_end, busy_start, busy_end):
                        event_summary = busy_slot.get("Summary", "").lower()
                        
                        # Check for casual/daily keywords
                        casual_keywords = ["casual", "daily", "routine", "regular", "weekly", "monthly", "recurring", "standup", "check-in", "sync"]
                        has_casual_keywords = any(keyword in event_summary for keyword in casual_keywords)
                        
                        if has_casual_keywords:
                            weight -= 0.5  # Additional penalty for casual/daily events
                            print(f"Casual event conflict: '{event_summary}' - additional -0.5 penalty")
                        else:
                            weight -= 1.0  # Higher penalty for non-casual events
                            print(f"Non-casual event conflict: '{event_summary}' - additional -1.0 penalty")
                        
                        # Only process the first conflict found (to avoid double-counting)
                        break
                except Exception as e:
                    print(f"Error processing conflict event: {e}")
    
    # Time-based preferences (3-6 PM UTC is less preferred)
    hour = slot_start.hour
    
    # Weekend penalty (Saturday = 5, Sunday = 6)
    weekday = slot_start.weekday()
    if weekday >= 5:  # Weekend
        weight -= 0.8  # Weekend penalty
    
    return weight
def handle_special_slot_types(slot_start, slot_end, slot_duration, all_slots=None, local_tz=None):
    """Handle special slot types like weekend slots, all-day slots, etc."""
    special_weights = {}
    if local_tz:
        slot_start_local = slot_start.astimezone(local_tz)
        slot_end_local = slot_end.astimezone(local_tz)
    else:
        # Fallback to UTC if no local timezone provided
        slot_start_local = slot_start
        slot_end_local = slot_end

    weekday = slot_start_local.weekday()
    if weekday >= 5:  
        start_hour = slot_start_local.hour
        end_hour = slot_end_local.hour
        if start_hour <= 9 and end_hour >= 18:
            special_weights["weekend_full_day"] = -1
        else:
            special_weights["weekend_partial"] = -1 
    
    if slot_start_local.hour < 8:
        special_weights["early_morning"] = -0.3
    
    # Late evening slots (after 6 PM)
    if slot_end_local.hour > 20:
        special_weights["late_evening"] = -0.3
    
    
    duration_hours = slot_duration / 60
    if duration_hours > 2:
        special_weights["long_duration"] = -0.1 * duration_hours
    
    return special_weights

def add_slot_weight(slot_id, weight, agent_id="system"):
    """Add weight to a slot"""
    from server2.schemas.models import SlotWeight
    from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository
    
    weight_repo = SlotWeightCrudRepository()
    
    # Create proper UTC ISO timestamp without microseconds
    utc_now = datetime.datetime.now(timezone.utc)
    # Format as YYYY-MM-DDTHH:MM:SSZ (no microseconds)
    utc_timestamp = utc_now.strftime("%Y-%m-%dT%H:%M:%SZ")
    
    slot_weight = SlotWeight(
        weight_id=new_uuid(),
        slot_id=slot_id,
        agent_id=agent_id,
        weight=weight,
        timestamp=utc_timestamp
    )
    
    return weight_repo.create_weight(slot_weight)

def add_slot_weights_batch(weights_data):
    """Add multiple weights in one database transaction - much faster than individual inserts"""
    from server2.schemas.models import SlotWeight
    from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository
    
    weight_repo = SlotWeightCrudRepository()
    
    # Create proper UTC ISO timestamp without microseconds
    utc_now = datetime.datetime.now(timezone.utc)
    utc_timestamp = utc_now.strftime("%Y-%m-%dT%H:%M:%SZ")
    
    # Prepare all weights for batch insertion
    slot_weights = []
    for slot_id, weight, agent_id in weights_data:
        slot_weight = SlotWeight(
            weight_id=new_uuid(),
            slot_id=slot_id,
            agent_id=agent_id,
            weight=weight,
            timestamp=utc_timestamp
        )
        slot_weights.append(slot_weight)
    
    # Use batch insertion method
    return weight_repo.create_weights_batch(slot_weights)

def calculate_mode_based_weights(slot_start, slot_end, mode_config, base_time):
    """Calculate weights based on meeting mode and time progression"""
    mode_weights = {}
    
    if mode_config.get("meeting_mode") == "urgent":
        # Calculate distance from start time (current time + 1 hour)
        if base_time:
            time_diff = (slot_start - base_time).total_seconds() / 3600  # hours
            progression_penalty = time_diff * 0.02  # -0.02 per hour
            mode_weights["urgent_progression"] = -progression_penalty
            print(f"Urgent mode: {time_diff:.1f} hours later = {progression_penalty:.3f} penalty")
        
    elif mode_config.get("meeting_mode") == "very_urgent":
        # Higher progression penalty for very urgent meetings
        if base_time:
            time_diff = (slot_start - base_time).total_seconds() / 3600  # hours
            progression_penalty = time_diff * 0.05  # -0.05 per hour
            mode_weights["very_urgent_progression"] = -progression_penalty
            print(f"Very urgent mode: {time_diff:.1f} hours later = {progression_penalty:.3f} penalty")
        
    elif mode_config.get("meeting_mode") == "best_availability":
        # No time-based penalties, focus on availability only
        mode_weights["best_availability"] = 0.0
        print("Best availability mode: No time penalties applied")
        
    elif mode_config.get("meeting_mode") == "normal":
        # Standard penalties apply (handled by other functions)
        mode_weights["normal_mode"] = 0.0
        print("Normal mode: Standard penalties apply")
    
    return mode_weights

# ------------------ Meeting Management Endpoints ------------------ #

class PostponeRequest(BaseModel):
    new_date: str  # YYYY-MM-DD format
    new_time: str  # HH:MM format (24-hour)
    reason: Optional[str] = "Meeting postponed"

@app.post("/postpone_meeting/{event_id}")
async def postpone_meeting(event_id: str, postpone_req: PostponeRequest):
    """Postpone a finalized meeting to a new date/time"""
    try:
        # Step 1: Get the event and its finalized slot
        from server2.repository.event_repository import EventRepository
        from server2.repository.slot_crud_repository import SlotCrudRepository
        
        event_repo = EventRepository()
        slot_repo = SlotCrudRepository()
        
        event = event_repo.get_event(event_id)
        if not event:
            return {"success": False, "error": "Event not found"}
        
        if not event.finalized_slot_id:
            return {"success": False, "error": "Event has no finalized slot"}
        
        # Get the current finalized slot
        current_slot = slot_repo.get_slot(event.finalized_slot_id)
        if not current_slot:
            return {"success": False, "error": "Finalized slot not found"}
        
        # Step 2: Calculate new slot time
        local_tz = get_timezone_from_location("Unknown")  # Could be enhanced to get from event
        utc_tz = ZoneInfo("UTC")
        
        # Parse new date and time
        new_datetime_str = f"{postpone_req.new_date}T{postpone_req.new_time}:00"
        new_local = datetime.datetime.fromisoformat(new_datetime_str)
        new_local = local_tz.localize(new_local)
        new_utc = new_local.astimezone(utc_tz)
        
        # Calculate end time based on original duration
        new_end_utc = new_utc + datetime.timedelta(minutes=current_slot.duration)
        
        # Step 3: Create new slot
        new_slot = Slot(
            slot_id=new_uuid(),
            event_id=event_id,
            start_time=new_utc.isoformat(),
            end_time=new_end_utc.isoformat(),
            duration=current_slot.duration,
            status="available"
        )
        
        new_slot_created = slot_repo.create_slot(new_slot)
        
        # Step 4: Update event with new finalized slot
        event_repo.set_finalized_slot(event_id, new_slot_created.slot_id)
        
        # Step 5: Mark event as postponed
        event_repo.update_event_postponed(event_id, True)
        
        # Step 6: Notify attendees via NATS (if connected)
        try:
            postpone_notification = {
                "type": "meeting_postponed",
                "event_id": event_id,
                "event_name": event.name,
                "old_slot": {
                    "start_time": current_slot.start_time,
                    "end_time": current_slot.end_time,
                    "duration": current_slot.duration
                },
                "new_slot": {
                    "start_time": new_slot_created.start_time,
                    "end_time": new_slot_created.end_time,
                    "duration": new_slot_created.duration
                },
                "reason": postpone_req.reason,
                "postponed_at": datetime.datetime.now(timezone.utc).isoformat()
            }
            
            await nats_client.publish(
                "calendar.client.general.broadcast",
                json.dumps(postpone_notification).encode()
            )
            print(f"[Postpone] Sent postponement notification for event {event_id}")
            
        except Exception as e:
            print(f"[Postpone] Error sending NATS notification: {e}")
        
        return {
            "success": True,
            "message": "Meeting postponed successfully",
            "event_id": event_id,
            "old_slot": current_slot.dict(),
            "new_slot": new_slot_created.dict(),
            "reason": postpone_req.reason
        }
        
    except Exception as e:
        return {"success": False, "error": f"Error postponing meeting: {str(e)}"}

@app.post("/finalize_slot/{event_id}/{slot_id}")
async def finalize_slot(event_id: str, slot_id: str):
    """Manually finalize a specific slot for an event"""
    try:
        from server2.repository.event_repository import EventRepository
        from server2.repository.slot_crud_repository import SlotCrudRepository
        
        event_repo = EventRepository()
        slot_repo = SlotCrudRepository()
        
        # Verify event exists
        event = event_repo.get_event(event_id)
        if not event:
            return {"success": False, "error": "Event not found"}
        
        # Verify slot exists and belongs to this event
        slot = slot_repo.get_slot(slot_id)
        if not slot:
            return {"success": False, "error": "Slot not found"}
        
        if slot.event_id != event_id:
            return {"success": False, "error": "Slot does not belong to this event"}
        
        # Update slot status to finalized
        slot_repo.update_slot_status(slot_id, "finalized")
        
        # Set this slot as the finalized slot for the event
        event_repo.set_finalized_slot(event_id, slot_id)
        
        # Notify via NATS
        try:
            finalize_notification = {
                "type": "slot_finalized",
                "event_id": event_id,
                "slot_id": slot_id,
                "event_name": event.name,
                "slot": slot.dict(),
                "finalized_at": datetime.datetime.now(timezone.utc).isoformat()
            }
            
            await nats_client.publish(
                "calendar.client.general.broadcast",
                json.dumps(finalize_notification).encode()
            )
            print(f"[Finalize] Sent slot finalization notification for event {event_id}")
            
        except Exception as e:
            print(f"[Finalize] Error sending NATS notification: {e}")
        
        return {
            "success": True,
            "message": "Slot finalized successfully",
            "event_id": event_id,
            "slot_id": slot_id,
            "slot": slot.dict()
        }
        
    except Exception as e:
        return {"success": False, "error": f"Error finalizing slot: {str(e)}"}

def resolve_precise_slot_conflict(requested_start_iso, duration_minutes, occupied_times, start_of_day_utc, end_of_day_utc):
    """
    Resolves conflicts for a precise_time slot by finding the nearest available slot.
    Returns a tuple (resolved_start_utc, resolved_end_utc, strategy)
    """
    requested_start = datetime.datetime.fromisoformat(requested_start_iso)
    requested_end = requested_start + datetime.timedelta(minutes=duration_minutes)
    
    # If the requested slot is outside the day's bounds, return an error
    if requested_start < start_of_day_utc or requested_end > end_of_day_utc:
        return None, None, "Requested slot is outside day's bounds"
    
    # If the requested slot is already occupied, find the nearest available slot
    if any(overlaps(requested_start, requested_end, busy_start, busy_end) for busy_start, busy_end in occupied_times):
        # Sort occupied times by start time for efficient search
        sorted_occupied_times = sorted(occupied_times, key=lambda x: x[0])
        
        # Find the first occupied time that starts after the requested start
        first_occupied_after_requested = next((ot for ot in sorted_occupied_times if ot[0] > requested_start), None)
        
        if first_occupied_after_requested:
            # The nearest available slot is the start of the first occupied time
            resolved_start = first_occupied_after_requested[0]
            resolved_end = resolved_start + datetime.timedelta(minutes=duration_minutes)
            return resolved_start.isoformat(), resolved_end.isoformat(), "Nearest available slot"
        else:
            # If no occupied time starts after the requested start, the nearest available slot is the end of the day
            resolved_start = end_of_day_utc
            resolved_end = resolved_start + datetime.timedelta(minutes=duration_minutes)
            return resolved_start.isoformat(), resolved_end.isoformat(), "End of day slot"
    else:
        # If the requested slot is not occupied, use it directly
        return requested_start.isoformat(), requested_end.isoformat(), "Exact match"

@app.post("/get_best_slot")
async def get_best_slot(request: MeetingRequest):
    # Step 1: Extract from LLM
    parsed_info = call_llm_extract_sync(request.EmailContent)
    duration = parsed_info.get("duration", 30)
    time_constraint = parsed_info.get("time_constraint", "next week")
    meeting_mode = parsed_info.get("meeting_mode", "normal")
    precise_time = parsed_info.get("precise_time")
    
    print(f"LLM extracted: duration={duration}, constraint={time_constraint}, mode={meeting_mode}, precise_time={precise_time}")

    # Step 2: Get timezone
    local_tz = get_timezone_from_location(request.Location)
    utc_tz = ZoneInfo("UTC")

    # Step 3: Calculate meeting day
    today_local = datetime.datetime.now(tz=local_tz)
    weekday_map = {
        "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
        "friday": 4, "saturday": 5, "sunday": 6
    }

    weekday_target = next((i for day, i in weekday_map.items() if day in time_constraint.lower()), None)
    if weekday_target is not None:
        days_ahead = (weekday_target - today_local.weekday() + 7) % 7
        meeting_day_local = today_local + datetime.timedelta(days=days_ahead)
    else:
        meeting_day_local = today_local + datetime.timedelta(days=3)

    # Step 4: Create local datetimes
    start_local = datetime.datetime.combine(meeting_day_local.date(), datetime.time(9, 0), tzinfo=local_tz)
    end_local = datetime.datetime.combine(meeting_day_local.date(), datetime.time(18, 0), tzinfo=local_tz)

    # Step 5: Convert to UTC
    start_utc = start_local.astimezone(utc_tz)
    end_utc = end_local.astimezone(utc_tz)

    # Step 6: Create event and slots using the imported logic
    from server2.schemas.models import Event, Slot
    from server2.repository.event_repository import EventRepository
    from server2.repository.slot_crud_repository import SlotCrudRepository
    
    event_repo = EventRepository()
    slot_repo = SlotCrudRepository()
    
    # Create event
    event = Event(
        event_id=new_uuid(),
        name=request.Subject,
        about=f"Meeting requested by {request.From}",
        type="meeting",
        creator_id=request.From,
        start_date=start_utc.isoformat(),
        threshold=0.5
    )
    created_event = event_repo.create_event(event)
    
    # Step 7: Handle occupied slots from Agent1
    occupied_slots = request.occupied_slots or []
    occupied_times = []
    
    # Convert occupied slots to datetime objects for comparison
    for slot in occupied_slots:
        try:
            start_time = datetime.datetime.fromisoformat(slot["StartTimeUTC"].replace("Z", "+00:00"))
            end_time = datetime.datetime.fromisoformat(slot["EndTimeUTC"].replace("Z", "+00:00"))
            occupied_times.append((start_time, end_time))
        except Exception as e:
            print(f"Error parsing occupied slot: {e}")

    # Step 8: Create slots
    created_slots = []
    slot_duration = duration
    slot_shift_info = None
    if precise_time:
        # Create 5 slots before and 5 slots after the target time
        try:
            requested_start = datetime.datetime.fromisoformat(precise_time)
            requested_end = requested_start + datetime.timedelta(minutes=slot_duration)
            
            # Create slots around the target time (5 before, 5 after)
            slot_interval = 30  # 30 minutes between slots
            slots_to_create = []
            
            # Add 5 slots before the target time
            for i in range(5, 0, -1):  # 5, 4, 3, 2, 1
                slot_start = requested_start - datetime.timedelta(minutes=i * slot_interval)
                slot_end = slot_start + datetime.timedelta(minutes=slot_duration)
                slots_to_create.append((slot_start, slot_end))
            
            # Add the target slot
            slots_to_create.append((requested_start, requested_end))
            
            # Add 5 slots after the target time
            for i in range(1, 6):  # 1, 2, 3, 4, 5
                slot_start = requested_start + datetime.timedelta(minutes=i * slot_interval)
                slot_end = slot_start + datetime.timedelta(minutes=slot_duration)
                slots_to_create.append((slot_start, slot_end))
            
            # Create slots and check for conflicts
            for slot_start, slot_end in slots_to_create:
                # Check if this slot is within the day's bounds
                if slot_start >= start_utc and slot_end <= end_utc:
                    # Check if this slot overlaps with any occupied time
                    is_available = True
                    for occupied_start, occupied_end in occupied_times:
                        if (slot_start < occupied_end and slot_end > occupied_start):
                            is_available = False
                            break
                    
                    if is_available:
                        slot = Slot(
                            slot_id=new_uuid(),
                            event_id=created_event.event_id,
                            start_time=slot_start.isoformat(),
                            end_time=slot_end.isoformat(),
                            duration=slot_duration,
                            status="available"
                        )
                        created_slot = slot_repo.create_slot(slot)
                        created_slots.append(created_slot)
                        print(f"Created precise slot: {slot_start.strftime('%H:%M')} - {slot_end.strftime('%H:%M')}")
                    else:
                        print(f"Skipped occupied slot: {slot_start.strftime('%H:%M')} - {slot_end.strftime('%H:%M')}")
                else:
                    print(f"Skipped out-of-bounds slot: {slot_start.strftime('%H:%M')} - {slot_end.strftime('%H:%M')}")
            
            print(f"Created {len(created_slots)} slots around target time {requested_start.strftime('%H:%M')}")
            
        except Exception as e:
            print(f"Error handling precise_time mode: {e}")
    else:
        # Normal slot creation logic (full day)
        current_time = start_utc
        end_time = end_utc
        while current_time + datetime.timedelta(minutes=slot_duration) <= end_time:
            slot_end = current_time + datetime.timedelta(minutes=slot_duration)
            # Check if this slot overlaps with any occupied time
            is_available = True
            for occupied_start, occupied_end in occupied_times:
                if (current_time < occupied_end and slot_end > occupied_start):
                    is_available = False
                    break
            if is_available:
                slot = Slot(
                    slot_id=new_uuid(),
                    event_id=created_event.event_id,
                    start_time=current_time.isoformat(),
                    end_time=slot_end.isoformat(),
                    duration=slot_duration,
                    status="available"
                )
                created_slot = slot_repo.create_slot(slot)
                created_slots.append(created_slot)
            current_time += datetime.timedelta(minutes=30)

    # Step 9: Get calendar info for all attendees from Agent1
    attendee_slots = []
    if request.Attendees:
        try:
            # Prepare attendee data for Agent1
            attendee_data = []
            for attendee in request.Attendees:
                # Construct token path from email
                email_prefix = attendee.email.split('@')[0]
                token_path = f"Keys/{email_prefix}.token"
                attendee_data.append({
                    "email": attendee.email,
                    "token_path": token_path
                })
            
            # Call Agent1 for calendar info
            agent1_request = {
                "attendees": attendee_data,
                "start": start_utc.isoformat(),
                "end": end_utc.isoformat(),
                "request_id": request.Request_id
            }
            
            response = requests.post("http://localhost:5000/get_calendar_for_attendees", json=agent1_request)
            if response.status_code == 200:
                agent1_result = response.json()
                attendee_slots = agent1_result.get("attendee_slots", [])
                print(f"Got calendar info for {len(attendee_slots)} attendees from Agent1")
            else:
                print(f"Error calling Agent1: {response.status_code}")
        except Exception as e:
            print(f"Error getting attendee calendar info: {e}")

    # Step 10: Calculate and add weights to slots
    weights_added = 0
    weights_to_insert = []  # Collect all weights for batch insertion
    
    if precise_time:
        # Handle precise time mode (can be combined with urgency)
        precise_requested_start = datetime.datetime.fromisoformat(precise_time)
        
        for slot in created_slots:
            slot_start = datetime.datetime.fromisoformat(slot.start_time.replace("Z", "+00:00"))
            slot_end = datetime.datetime.fromisoformat(slot.end_time.replace("Z", "+00:00"))
            
            # Calculate precise time weight based on distance from requested time
            time_diff_hours = abs((slot_start - precise_requested_start).total_seconds() / 3600)
            precise_weight = 1.0 - (time_diff_hours * 0.1)  # Closer = higher weight
            precise_weight = max(precise_weight, -1.0)  # Ensure minimum weight
            
            # Calculate other weights if not in precise-only mode
            total_weight = precise_weight
            
            if meeting_mode != "precise_time":
                # Add base weight using optimized approach
                base_weight = calculate_slot_weight_optimized(slot_start, slot_end, attendee_slots)
                
                # Add special slot type weights
                special_weights = handle_special_slot_types(slot_start, slot_end, slot.duration, created_slots, local_tz)
                
                # Add mode-based weights (urgency, etc.)
                mode_config = {"meeting_mode": meeting_mode}
                base_time = start_utc
                mode_weights = calculate_mode_based_weights(slot_start, slot_end, mode_config, base_time)
                
                # Combine all weights
                total_weight = (precise_weight + 
                               base_weight + 
                               sum(special_weights.values()) + 
                               sum(mode_weights.values()))
                
                print(f"Precise+{meeting_mode} mode: Slot {slot.slot_id} ({slot_start.strftime('%H:%M')}) - Precise={precise_weight:.3f}, Base={base_weight:.2f}, Special={special_weights}, Mode={mode_weights}, Total={total_weight:.2f}")
            else:
                print(f"Precise-only mode: Slot {slot.slot_id} ({slot_start.strftime('%H:%M')}) - {time_diff_hours:.1f}h from requested = {precise_weight:.3f} weight")
            
            weights_to_insert.append((slot.slot_id, total_weight, "system"))
    
    else:
        # Normal mode: Calculate all the complex weights (no precise time)
        base_time = start_utc 
        
        for slot in created_slots:
            slot_start = datetime.datetime.fromisoformat(slot.start_time.replace("Z", "+00:00"))
            slot_end = datetime.datetime.fromisoformat(slot.end_time.replace("Z", "+00:00"))
            
            # Calculate base weight using optimized approach
            base_weight = calculate_slot_weight_optimized(slot_start, slot_end, attendee_slots)
            
            # Add special slot type weights
            special_weights = handle_special_slot_types(slot_start, slot_end, slot.duration, created_slots, local_tz)
            
            # Add mode-based weights
            mode_config = {"meeting_mode": meeting_mode}
            mode_weights = calculate_mode_based_weights(slot_start, slot_end, mode_config, base_time)
            
            # Calculate total weight
            total_weight = (base_weight + 
                           sum(special_weights.values()) + 
                           sum(mode_weights.values()))
            
            # Collect weight for batch insertion if it's not zero
            if total_weight != 0:
                weights_to_insert.append((slot.slot_id, total_weight, "system"))
                
            # Log all weight types for debugging
            print(f"Normal mode: Slot {slot.slot_id} ({slot_start.strftime('%H:%M')}): Base={base_weight:.2f}, Special={special_weights}, Mode={mode_weights}, Total={total_weight:.2f}")
    
    # Batch insert all weights at once
    if weights_to_insert:
        add_slot_weights_batch(weights_to_insert)
        weights_added = len(weights_to_insert)

    # Step 11: Get the best slot recommendation based on meeting mode
    from server2.core.recommendation import RecommendationEngine
    recommendation_engine = RecommendationEngine()
    recommendation_result = recommendation_engine.recommend_slot_by_mode(created_event.event_id, meeting_mode)
    
    recommended_slot = None
    if recommendation_result:
        recommended_slot = recommendation_result["slot"]
        slot_start_time = datetime.datetime.fromisoformat(recommended_slot.start_time.replace("Z", "+00:00"))
        print(f"Recommended slot using {recommendation_result['algorithm']}: {recommendation_result['total_weight']:.3f} weight")
        print(f"Selected slot time: {slot_start_time.strftime('%Y-%m-%d %H:%M')} (UTC)")
        print(f"Selected slot time: {slot_start_time.astimezone(local_tz).strftime('%Y-%m-%d %H:%M')} (Local)")
        
        # Step 11.5: Finalize the recommended slot
        try:
            # Update the slot status to finalized
            slot_repo.update_slot_status(recommended_slot.slot_id, "finalized")
            
            # Set this slot as the finalized slot for the event
            event_repo.set_finalized_slot(created_event.event_id, recommended_slot.slot_id)
            
            print(f"✅ Finalized slot {recommended_slot.slot_id} for event {created_event.event_id}")
            
        except Exception as e:
            print(f"❌ Error finalizing slot: {e}")
    
    # Step 12: Format response according to required output format
    response_data = {
        "Request_id": request.Request_id,
        "Datetime": request.Datetime,
        "Location": request.Location,
        "From": request.From,
        "Attendees": [],
        "Subject": request.Subject,
        "EmailContent": request.EmailContent,
        "EventStart": None,
        "EventEnd": None,
        "Duration_mins": str(duration)
    }
    
    # Add recommended slot timing if available
    if recommended_slot:
        # Convert UTC to local timezone for display
        slot_start_utc = datetime.datetime.fromisoformat(recommended_slot.start_time.replace("Z", "+00:00"))
        slot_end_utc = datetime.datetime.fromisoformat(recommended_slot.end_time.replace("Z", "+00:00"))
        
        # Convert to local timezone
        slot_start_local = slot_start_utc.astimezone(local_tz)
        slot_end_local = slot_end_utc.astimezone(local_tz)
        
        response_data["EventStart"] = slot_start_local.strftime("%Y-%m-%dT%H:%M:%S%z")
        response_data["EventEnd"] = slot_end_local.strftime("%Y-%m-%dT%H:%M:%S%z")
    
    # Process attendee calendar events
    for attendee in request.Attendees:
        attendee_data = {
            "email": attendee.email,
            "events": []
        }
        
        # Find this attendee's calendar data from Agent1 response
        attendee_calendar = None
        for calendar_data in attendee_slots:
            if calendar_data.get("email") == attendee.email:
                attendee_calendar = calendar_data
                break
        
        if attendee_calendar and attendee_calendar.get("success", False):
            # Process busy slots from this attendee's calendar
            for busy_slot in attendee_calendar.get("busy_slots", []):
                try:
                    # Parse UTC times
                    start_utc = datetime.datetime.fromisoformat(busy_slot["StartTimeUTC"].replace("Z", "+00:00"))
                    end_utc = datetime.datetime.fromisoformat(busy_slot["EndTimeUTC"].replace("Z", "+00:00"))
                    
                    # Convert to local timezone
                    start_local = start_utc.astimezone(local_tz)
                    end_local = end_utc.astimezone(local_tz)
                    
                    # Format event data
                    event_data = {
                        "StartTime": start_local.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        "EndTime": end_local.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        "NumAttendees": 1,  # Default to 1, could be enhanced
                        "Attendees": ["SELF"],  # Default to SELF, could be enhanced
                        "Summary": busy_slot.get("Summary", "No Title")
                    }
                    
                    attendee_data["events"].append(event_data)
                    
                except Exception as e:
                    print(f"Error processing event for {attendee.email}: {e}")
        
        # Add the recommended slot to this attendee's events (NEW)
        if recommended_slot:
            try:
                # Convert UTC to local timezone for display
                slot_start_utc = datetime.datetime.fromisoformat(recommended_slot.start_time.replace("Z", "+00:00"))
                slot_end_utc = datetime.datetime.fromisoformat(recommended_slot.end_time.replace("Z", "+00:00"))
                
                # Convert to local timezone
                slot_start_local = slot_start_utc.astimezone(local_tz)
                slot_end_local = slot_end_utc.astimezone(local_tz)
                
                # Create attendee list for the new meeting
                attendee_emails = [attendee.email for attendee in request.Attendees]
                
                # Add the recommended slot as a new event for this attendee
                recommended_event = {
                    "StartTime": slot_start_local.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "EndTime": slot_end_local.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "NumAttendees": len(request.Attendees),
                    "Attendees": attendee_emails,
                    "Summary": request.Subject  # Use the meeting subject as the event summary
                }
                
                attendee_data["events"].append(recommended_event)
                print(f"Added recommended slot to {attendee.email}'s events: {request.Subject}")
                
            except Exception as e:
                print(f"Error adding recommended slot to {attendee.email}'s events: {e}")
        
        response_data["Attendees"].append(attendee_data)
    
    return response_data


@app.on_event("startup")
def startup_event():
    init_db()
    loop = asyncio.get_event_loop()
    loop.create_task(start_nats())

async def start_nats():
    await nats_client.connect()
    
    # Subscribe to general server2 messages
    async def handle_client_message(msg):
        print(f"[Server2-NATS] Received on {msg.subject}: {msg.data.decode()}")
        await msg.ack()
    await nats_client.subscribe("calendar.server.*", cb=handle_client_message, durable=f"server-sub-{SERVER_ID}")
    
    # Subscribe to monitoring messages
    async def handle_monitoring_message(msg):
        try:
            data = json.loads(msg.data.decode())
            print(f"[Server2] Received monitoring message: {data}")
            msg_type = data.get("type")
            request_id = data.get("request_id")
            response_subject = data.get("response_subject", f"calendar.server.monitor_response.{SERVER_ID}")
            
            if msg_type == "health_check":
                payload = {
                    "server_id": SERVER_ID,
                    "status": "ok",
                    "request_id": request_id
                }
                await nats_client.publish(response_subject, json.dumps(payload).encode())
                print(f"[Server2] Sent health check response to {response_subject}")
            else:
                print(f"[Server2] Unhandled monitoring type: {msg_type}")
        except Exception as e:
            print(f"[Server2] Error handling monitoring message: {e}")
        await msg.ack()
    
    await nats_client.subscribe(f"calendar.server.monitor.{SERVER_ID}", cb=handle_monitoring_message, durable=f"server-monitor-{SERVER_ID}")
    
    # Subscribe to slot confirmation messages
    async def handle_slot_confirm_message(msg):
        try:
            data = json.loads(msg.data.decode())
            print(f"[Server2] Received slot confirm request: {data}")
            slot_id = data.get("slot_id")
            event_id = data.get("event_id")
            request_id = data.get("request_id")
            response_subject = data.get("response_subject", f"calendar.server.slot_confirm_response.{SERVER_ID}")
            
            # Here you could add logic to actually confirm the slot (e.g., update Google Calendar)
            payload = {
                "server_id": SERVER_ID,
                "slot_id": slot_id,
                "event_id": event_id,
                "confirmed": True,
                "request_id": request_id
            }
            await nats_client.publish(response_subject, json.dumps(payload).encode())
            print(f"[Server2] Sent slot confirmation to {response_subject}")
        except Exception as e:
            print(f"[Server2] Error handling slot confirm: {e}")
        await msg.ack()
    
    await nats_client.subscribe(f"calendar.server.slot_confirm.{SERVER_ID}", cb=handle_slot_confirm_message, durable=f"server-slot-confirm-{SERVER_ID}")

app.include_router(event_router)
app.include_router(participant_router)
app.include_router(recommendation_router)
app.include_router(broadcast_router)
app.include_router(agent_router)
app.include_router(slot_router)
app.include_router(slot_weight_router)
app.include_router(generic_router)


@app.get("/health")
def health():
    return {"status": "ok", "server_id": SERVER_ID}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000) 