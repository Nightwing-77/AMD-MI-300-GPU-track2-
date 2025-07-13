from fastapi import APIRouter, Body, Path, Depends
from server2.schemas.broadcast import BroadcastRequest
from server2.infrastructure.nats_client import NATSClient
import json

def get_nats_client() -> NATSClient:
    from server2.main import nats_client
    return nats_client

router = APIRouter()

@router.post("/broadcast")
async def broadcast(
    req: BroadcastRequest = Body(...),
    nats_client: NATSClient = Depends(get_nats_client)
):
    data = req.data
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    elif isinstance(data, str):
        data = data.encode()
    # bytes is sent as-is
    await nats_client.publish(
        req.subject,
        data,
        headers=req.headers,
        reply=req.reply
    )
    return {"status": "sent", "subject": req.subject}

@router.post("/broadcast/user/{user_id}")
async def broadcast_to_user(
    user_id: str,
    req: BroadcastRequest = Body(...),
    nats_client: NATSClient = Depends(get_nats_client)
):
    subject = f"calendar.client.user.{user_id}"
    data = req.data
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    elif isinstance(data, str):
        data = data.encode()
    await nats_client.publish(
        subject,
        data,
        headers=req.headers,
        reply=req.reply
    )
    return {"status": "sent", "subject": subject}

@router.post("/broadcast/general")
async def broadcast_general(
    req: BroadcastRequest = Body(...),
    nats_client: NATSClient = Depends(get_nats_client)
):
    subject = "calendar.client.general.broadcast"
    data = req.data
    if isinstance(data, dict):
        data = json.dumps(data).encode()
    elif isinstance(data, str):
        data = data.encode()
    await nats_client.publish(
        subject,
        data,
        headers=req.headers,
        reply=req.reply
    )
    return {"status": "sent", "subject": subject} 