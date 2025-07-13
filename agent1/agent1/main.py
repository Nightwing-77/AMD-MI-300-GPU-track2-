import asyncio
import os
import json
import requests
from fastapi import FastAPI, Request
from pydantic import BaseModel
from typing import Optional, List
# NATS imports (commented for now)
# from nats.aio.client import Client as NATS
# from nats.js.api import StreamConfig
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from datetime import datetime
import pytz
from dateutil import parser
import logging
import concurrent.futures

# NATS_SERVERS = os.environ.get("NATS_SERVERS", "tls://connect.ngs.global:4222")
# NATS_CREDS = os.path.abspath(os.path.join(os.path.dirname(__file__), "./communication/NGS-Practise-Calendar.creds"))
AGENT_ID = os.environ.get("AGENT1_ID", "agent1-fastapi")
# DEFAULT_RESPONSE_SUBJECT = "calendar.server.agent1.calendar_info"
SERVER2_URL = os.environ.get("SERVER2_URL", "http://localhost:8000")

app = FastAPI()
# nc = NATS()
# js = None
connected_events = set()
# subscribed_subjects = set()

logging.basicConfig(level=logging.INFO)

# Thread pool for parallel Google Calendar API calls
executor = concurrent.futures.ThreadPoolExecutor(max_workers=10)

# Google Calendar logic
def get_utc_offset(timezone_name):
    tz = pytz.timezone(timezone_name)
    now = datetime.now(tz)
    raw_offset = now.strftime('%z')  # e.g., '+0530'
    return f"UTC{raw_offset[:3]}:{raw_offset[3:]}"

def to_utc(dt_str, original_tz):
    tz = pytz.timezone(original_tz)
    dt = parser.parse(dt_str)
    if not dt.tzinfo:
        dt = tz.localize(dt)
    return dt.astimezone(pytz.utc).isoformat()

def retrieve_calendar_info(user, token_path, start, end):
    busy_slots = []
    user_creds = Credentials.from_authorized_user_file(token_path)
    calendar_service = build("calendar", "v3", credentials=user_creds)
    calendar_metadata = calendar_service.calendars().get(calendarId='primary').execute()
    calendar_timezone = calendar_metadata.get('timeZone', 'Unknown')
    utc_offset = get_utc_offset(calendar_timezone)
    events_result = calendar_service.events().list(
        calendarId='primary',
        timeMin=start,
        timeMax=end,
        singleEvents=True,
        orderBy='startTime'
    ).execute()
    events = events_result.get('items', [])
    for event in events:
        raw_start = event["start"].get("dateTime", event["start"].get("date"))
        raw_end = event["end"].get("dateTime", event["end"].get("date"))
        location = event.get("location", "Not specified")
        summary = event.get("summary", "No Title")
        start_utc = to_utc(raw_start, calendar_timezone)
        end_utc = to_utc(raw_end, calendar_timezone)
        busy_slots.append({
            "StartTimeUTC": start_utc,
            "EndTimeUTC": end_utc,
            "Location": location,
            "Summary": summary
        })
    return {
        "UserCalendarTimeZone": calendar_timezone,
        "UTCOffset": utc_offset,
        "BusySlots": busy_slots
    }

def process_single_attendee(attendee, start, end):
    """Process a single attendee - designed for parallel execution"""
    try:
        calendar_info = retrieve_calendar_info(
            attendee.email, 
            attendee.token_path, 
            start, 
            end
        )
        return {
            "email": attendee.email,
            "busy_slots": calendar_info.get("BusySlots", []),
            "timezone": calendar_info.get("UserCalendarTimeZone", "Unknown"),
            "success": True
        }
    except Exception as e:
        logging.error(f"Error processing attendee {attendee.email}: {e}")
        return {
            "email": attendee.email,
            "busy_slots": [],
            "timezone": "Unknown",
            "error": str(e),
            "success": False
        }

class ConnectEventRequest(BaseModel):
    event_id: str
    # Optionally, you can add more fields if needed

class CalendarInfoRequest(BaseModel):
    user_email: str
    token_path: str
    start: str
    end: str
    response_subject: Optional[str] = None
    request_id: Optional[str] = None  # For NATS request/response

class AttendeeInfo(BaseModel):
    email: str
    token_path: str

class BatchAttendeeRequest(BaseModel):
    attendees: List[AttendeeInfo]
    start: str
    end: str
    request_id: Optional[str] = None

@app.on_event("startup")
async def startup_event():
    # global js
    # await nc.connect(
    #     servers=[NATS_SERVERS],
    #     user_credentials=NATS_CREDS
    # )
    # js = nc.jetstream()
    # logging.info(f"[Agent1-FastAPI] Connected to NATS at {NATS_SERVERS}")
    # # Subscribe to function call subject from server
    # await subscribe_to_function_calls()
    # # Subscribe to monitoring and slot confirmation subjects
    # await subscribe_to_monitoring()
    # await subscribe_to_slot_confirm()
    logging.info(f"[Agent1-FastAPI] Started on HTTP mode, connecting to Server2 at {SERVER2_URL}")

async def subscribe_to_function_calls():
    subject = f"calendar.agent1.function.retrieve_calendar_info"
    if subject in subscribed_subjects:
        return
    async def handler(msg):
        try:
            data = json.loads(msg.data.decode())
            logging.info(f"[Agent1] Received function call: {data}")
            user = data.get("user_email") or data.get("user")
            token_path = data.get("token_path")
            start = data.get("start")
            end = data.get("end")
            response_subject = data.get("response_subject", DEFAULT_RESPONSE_SUBJECT)
            request_id = data.get("request_id")
            if not (user and token_path and start and end):
                logging.error("[Agent1] Missing required parameters in function call.")
                await msg.ack()
                return
            result = retrieve_calendar_info(user, token_path, start, end)
            payload = {
                "agent_id": AGENT_ID,
                "user": user,
                "calendar_info": result,
                "request_id": request_id
            }
            await nc.publish(response_subject, json.dumps(payload).encode())
            logging.info(f"[Agent1] Sent calendar info to {response_subject}")
        except Exception as e:
            logging.error(f"[Agent1] Error handling function call: {e}")
        await msg.ack()
    await js.subscribe(subject, cb=handler, durable="agent1-func-retrieve")
    subscribed_subjects.add(subject)
    logging.info(f"[Agent1] Subscribed to {subject}")

async def subscribe_to_monitoring():
    subject = f"calendar.agent1.monitor.{AGENT_ID}"
    if subject in subscribed_subjects:
        return
    async def handler(msg):
        try:
            data = json.loads(msg.data.decode())
            logging.info(f"[Agent1] Received monitoring message: {data}")
            msg_type = data.get("type")
            request_id = data.get("request_id")
            response_subject = data.get("response_subject", f"calendar.server.monitor_response.{AGENT_ID}")
            if msg_type == "health_check":
                payload = {
                    "agent_id": AGENT_ID,
                    "status": "ok",
                    "connected_events": list(connected_events),
                    "request_id": request_id
                }
                await nc.publish(response_subject, json.dumps(payload).encode())
                logging.info(f"[Agent1] Sent health check response to {response_subject}")
            else:
                logging.info(f"[Agent1] Unhandled monitoring type: {msg_type}")
        except Exception as e:
            logging.error(f"[Agent1] Error handling monitoring message: {e}")
        await msg.ack()
    await js.subscribe(subject, cb=handler, durable=f"agent1-monitor-{AGENT_ID}")
    subscribed_subjects.add(subject)
    logging.info(f"[Agent1] Subscribed to monitoring subject {subject}")

async def subscribe_to_slot_confirm():
    subject = f"calendar.agent1.slot_confirm.{AGENT_ID}"
    if subject in subscribed_subjects:
        return
    async def handler(msg):
        try:
            data = json.loads(msg.data.decode())
            logging.info(f"[Agent1] Received slot confirm request: {data}")
            slot_id = data.get("slot_id")
            event_id = data.get("event_id")
            request_id = data.get("request_id")
            response_subject = data.get("response_subject", f"calendar.server.slot_confirm_response.{AGENT_ID}")
            # Here you could add logic to actually confirm the slot (e.g., update Google Calendar)
            payload = {
                "agent_id": AGENT_ID,
                "slot_id": slot_id,
                "event_id": event_id,
                "confirmed": True,
                "request_id": request_id
            }
            await nc.publish(response_subject, json.dumps(payload).encode())
            logging.info(f"[Agent1] Sent slot confirmation to {response_subject}")
        except Exception as e:
            logging.error(f"[Agent1] Error handling slot confirm: {e}")
        await msg.ack()
    await js.subscribe(subject, cb=handler, durable=f"agent1-slot-confirm-{AGENT_ID}")
    subscribed_subjects.add(subject)
    logging.info(f"[Agent1] Subscribed to slot confirm subject {subject}")

@app.post("/connect_event")
async def connect_event(req: ConnectEventRequest):
    event_id = req.event_id
    if event_id in connected_events:
        return {"status": "already_connected", "event_id": event_id}
    # Subscribe to event-specific subject if needed
    subject = f"calendar.agent1.event.{event_id}"
    if subject not in subscribed_subjects:
        async def event_handler(msg):
            logging.info(f"[Agent1] Received event message on {subject}: {msg.data.decode()}")
            await msg.ack()
        await js.subscribe(subject, cb=event_handler, durable=f"agent1-event-{event_id}")
        subscribed_subjects.add(subject)
        logging.info(f"[Agent1] Subscribed to event subject {subject}")
    connected_events.add(event_id)
    return {"status": "connected", "event_id": event_id}

@app.get("/health")
async def health():
    return {"status": "ok", "agent_id": AGENT_ID, "connected_events": list(connected_events)}

@app.post("/run_calendar_info")
async def run_calendar_info(req: CalendarInfoRequest):
    try:
        result = retrieve_calendar_info(req.user_email, req.token_path, req.start, req.end)
        response_subject = req.response_subject or DEFAULT_RESPONSE_SUBJECT
        payload = {
            "agent_id": AGENT_ID,
            "user": req.user_email,
            "calendar_info": result,
            "request_id": req.request_id
        }
        # await nc.publish(response_subject, json.dumps(payload).encode())
        return {"status": "sent", "response_subject": response_subject, "calendar_info": result}
    except Exception as e:
        return {"error": str(e)}

@app.post("/extract_and_send_to_server2")
async def extract_and_send_to_server2(req: CalendarInfoRequest):
    """Extract calendar info and send to Server2 via HTTP"""
    try:
        # Extract calendar info
        calendar_info = retrieve_calendar_info(req.user_email, req.token_path, req.start, req.end)
        
        # Prepare data for Server2
        server2_data = {
            "Request_id": req.request_id or "req-" + str(datetime.now().timestamp()),
            "Datetime": req.start,
            "Location": "Unknown",  # Could be extracted from calendar
            "From": req.user_email,
            "Attendees": [{"email": req.user_email}],
            "Subject": "Calendar Sync",
            "EmailContent": f"Calendar sync for {req.user_email} from {req.start} to {req.end}",
            "occupied_slots": calendar_info.get("BusySlots", [])
        }
        
        # Send to Server2
        response = requests.post(f"{SERVER2_URL}/get_best_slot", json=server2_data)
        server2_result = response.json()
        
        return {
            "status": "success",
            "calendar_info": calendar_info,
            "server2_response": server2_result
        }
    except Exception as e:
        return {"error": str(e)} 

@app.post("/get_calendar_for_attendees")
async def get_calendar_for_attendees(req: BatchAttendeeRequest):
    """Get calendar info for multiple attendees - parallel processing"""
    try:
        # Process all attendees in parallel using ThreadPoolExecutor
        futures = []
        for attendee in req.attendees:
            future = executor.submit(process_single_attendee, attendee, req.start, req.end)
            futures.append(future)
        
        # Wait for all futures to complete
        attendee_slots = []
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            attendee_slots.append(result)
        
        # Sort results to maintain original order
        attendee_slots.sort(key=lambda x: req.attendees.index(next(a for a in req.attendees if a.email == x["email"])))
        
        return {
            "status": "success",
            "request_id": req.request_id,
            "attendee_slots": attendee_slots,
            "total_attendees": len(req.attendees),
            "processed_attendees": len([a for a in attendee_slots if a.get("success", False)])
        }
    except Exception as e:
        return {"error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000) 