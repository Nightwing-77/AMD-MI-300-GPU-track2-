import asyncio
from nats.aio.client import Client as NATS
from nats.js.api import StreamConfig
import os

print("PYTHON EXECUTABLE:", os.sys.executable)
print("WORKING DIR:", os.getcwd())
print("NATS_SERVERS:", os.environ.get("NATS_SERVERS"))
creds_abs_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../communication/NGS-Practise-Calendar.creds"))
print("CREDS_FILE EXISTS:", os.path.exists(creds_abs_path))

CREDS_FILE = creds_abs_path

NATS_SERVERS = os.environ.get("NATS_SERVERS", "tls://connect.ngs.global:4222")
NATS_SERVERS = [s.strip() for s in NATS_SERVERS.split(",") if s.strip()]

STREAM_NAME = "practise_1"
STREAM_SUBJECTS = [
    "calendar.client.user.*",
    "calendar.server.*",
    "calendar.client.general.*"
]

class NATSClient:
    def __init__(self):
        self.nc = NATS()
        self.js = None

    async def connect(self, max_retries=10, retry_delay=3):
        last_exc = None
        for attempt in range(1, max_retries + 1):
            try:
                await self.nc.connect(
                    servers=NATS_SERVERS,
                    user_credentials=CREDS_FILE
                )
                self.js = self.nc.jetstream()
                # Ensure stream exists
                streams = await self.js.streams_info()
                if not any(s.config.name == STREAM_NAME for s in streams):
                    await self.js.add_stream(
                        name=STREAM_NAME,
                        subjects=STREAM_SUBJECTS
                    )
                print(f"[NATS] Connected to {NATS_SERVERS} and stream {STREAM_NAME}")
                return
            except Exception as e:
                print(f"[NATS] Connection attempt {attempt} failed: {e}")
                last_exc = e
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay)
        print(f"[NATS] Failed to connect after {max_retries} attempts.")
        raise last_exc

    async def subscribe(self, subject, cb, durable=None):
        return await self.js.subscribe(subject, cb=cb, durable=durable)

    async def publish(self, subject, data: bytes, headers=None, reply=None):
        return await self.js.publish(subject, data, headers=headers) 