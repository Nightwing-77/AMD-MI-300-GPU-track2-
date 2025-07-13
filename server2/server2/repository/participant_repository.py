from typing import List
from server2.schemas.models import EventParticipant
from server2.infrastructure.db import get_connection

class ParticipantRepository:
    def add_participant(self, event_id: str, agent_id: str) -> EventParticipant:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            INSERT OR IGNORE INTO event_participants (event_id, agent_id)
            VALUES (?, ?)
        ''', (event_id, agent_id))
        conn.commit()
        conn.close()
        return EventParticipant(event_id=event_id, agent_id=agent_id)

    def list_participants(self, event_id: str) -> List[EventParticipant]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT event_id, agent_id FROM event_participants WHERE event_id = ?', (event_id,))
        rows = cur.fetchall()
        conn.close()
        return [EventParticipant(event_id=row[0], agent_id=row[1]) for row in rows] 