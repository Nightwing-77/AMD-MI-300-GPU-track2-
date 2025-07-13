import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "server2_calendar_block.db"

def get_connection():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('''
    CREATE TABLE IF NOT EXISTS events (
      event_id        TEXT PRIMARY KEY,
      name            TEXT NOT NULL,
      about           TEXT,
      type            TEXT,
      additional_bias TEXT,
      creator_id      TEXT NOT NULL,
      start_date      TEXT,
      postponed       BOOLEAN DEFAULT 0,
      threshold       REAL DEFAULT NULL,
      cancelled       BOOLEAN DEFAULT 0,
      finalized_slot_id TEXT DEFAULT NULL,
      FOREIGN KEY (finalized_slot_id) REFERENCES slots(slot_id)
    );''')
    try:
        cur.execute('ALTER TABLE events ADD COLUMN threshold REAL DEFAULT NULL')
    except sqlite3.OperationalError:
        pass
    try:
        cur.execute('ALTER TABLE events ADD COLUMN cancelled BOOLEAN DEFAULT 0')
    except sqlite3.OperationalError:
        pass
    try:
        cur.execute('ALTER TABLE events ADD COLUMN finalized_slot_id TEXT DEFAULT NULL')
    except sqlite3.OperationalError:
        pass
    cur.execute('''
    CREATE TABLE IF NOT EXISTS agents (
      agent_id     TEXT PRIMARY KEY,
      name         TEXT,
      timezone     TEXT,
      personality  TEXT,
      preference   TEXT,
      BlackListed_Slots TEXT,
      Green_Slots  TEXT,
      last_active  TEXT
    );''')
    try:
        cur.execute('ALTER TABLE agents ADD COLUMN preference TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        cur.execute('ALTER TABLE agents ADD COLUMN BlackListed_Slots TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        cur.execute('ALTER TABLE agents ADD COLUMN Green_Slots TEXT')
    except sqlite3.OperationalError:
        pass
    cur.execute('''
    CREATE TABLE IF NOT EXISTS event_participants (
      event_id   TEXT,
      agent_id   TEXT,
      PRIMARY KEY (event_id, agent_id),
      FOREIGN KEY (event_id) REFERENCES events(event_id),
      FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
    );''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS slots (
      slot_id     TEXT PRIMARY KEY,
      event_id    TEXT,
      start_time  TEXT,
      end_time    TEXT,
      duration    INTEGER,
      status      TEXT DEFAULT 'available',
      FOREIGN KEY (event_id) REFERENCES events(event_id)
    );''')
    cur.execute('''
    CREATE TABLE IF NOT EXISTS slot_weights (
      weight_id   TEXT PRIMARY KEY,
      slot_id     TEXT,
      agent_id    TEXT,
      weight      REAL,
      timestamp   TEXT,
      FOREIGN KEY (slot_id) REFERENCES slots(slot_id),
      FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
    );''')
    
    # Add time-based indexes for faster queries
    try:
        cur.execute('CREATE INDEX IF NOT EXISTS idx_slots_start_time ON slots(start_time)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_slots_end_time ON slots(end_time)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_slots_time_range ON slots(start_time, end_time)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_slots_event_time ON slots(event_id, start_time)')
        
        cur.execute('CREATE INDEX IF NOT EXISTS idx_weights_slot_id ON slot_weights(slot_id)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_weights_agent_id ON slot_weights(agent_id)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_weights_timestamp ON slot_weights(timestamp)')
        
        cur.execute('CREATE INDEX IF NOT EXISTS idx_events_start_date ON events(start_date)')
        cur.execute('CREATE INDEX IF NOT EXISTS idx_events_creator ON events(creator_id)')
        
        print("[DB] Time-based indexes created successfully")
    except Exception as e:
        print(f"[DB] Error creating indexes: {e}")
    
    conn.commit()
    conn.close() 