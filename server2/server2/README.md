# Server2 - LLM Calendar Service

This is a standalone FastAPI server that provides LLM-based meeting slot extraction and creation. It's designed to run in an isolated environment separate from the main server.

## Features

- **LLM Integration**: Uses OpenAI-compatible API to extract meeting constraints from email content
- **Calendar Management**: Full calendar functionality with events, slots, and weights
- **NATS Communication**: Real-time messaging with monitoring and slot confirmation capabilities
- **Admin UI**: Web interface for testing and management
- **Isolated Database**: Uses its own SQLite database (`server2_calendar_block.db`)

## Setup

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Environment Variables** (optional):
   - `SERVER_ID`: Unique identifier for this server instance (default: `server2-12345`)
   - `NATS_SERVERS`: NATS server URLs (default: `tls://connect.ngs.global:4222`)

3. **NATS Credentials**:
   Ensure the NATS credentials file exists at `../communication/NGS-Practise-Calendar.creds`

## Running the Server

```bash
python main.py
```

The server will start on `http://localhost:8002`

## API Endpoints

### LLM Endpoints
- `POST /get_best_slot`: Extract meeting constraints and create slots

### Calendar Endpoints
- All standard calendar endpoints from the main server:
  - `/events` - Event management
  - `/agents` - Agent management
  - `/slots` - Slot management
  - `/slot_weights` - Weight management
  - `/broadcast` - NATS broadcasting
  - And more...

### Web Interface
- `GET /`: Main page
- `GET /ui`: Admin dashboard for testing

## NATS Communication

The server subscribes to:
- `calendar.server2.*`: General server messages
- `calendar.server2.monitor.{SERVER_ID}`: Health check monitoring
- `calendar.server2.slot_confirm.{SERVER_ID}`: Slot confirmation requests

## Database

Uses a separate SQLite database (`server2_calendar_block.db`) with the same schema as the main server but isolated data.

## Architecture

```
server2/
├── main.py                 # Main FastAPI application
├── requirements.txt        # Python dependencies
├── README.md              # This file
├── server2_calendar_block.db  # SQLite database
├── api/                   # API routers
├── core/                  # Business logic
├── infrastructure/        # Database and NATS clients
├── repository/           # Data access layer
├── schemas/             # Pydantic models
└── utils/               # Utility functions
```

## Integration

This server can be used alongside the main server and agent1, providing LLM-powered calendar functionality in a distributed architecture. 