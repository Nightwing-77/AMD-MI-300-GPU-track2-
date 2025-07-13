from typing import List, Optional
from uuid import uuid4
from server2.schemas.models import Event
from server2.infrastructure.db import get_connection

class EventRepository:
    def create_event(self, event: Event) -> Event:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO events (event_id, name, about, type, additional_bias, creator_id, start_date, postponed, threshold, cancelled, finalized_slot_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            str(event.event_id), event.name, event.about, event.type, event.additional_bias,
            event.creator_id, event.start_date, int(event.postponed or 0), event.threshold,
            int(event.cancelled or 0), event.finalized_slot_id
        ))
        conn.commit()
        conn.close()
        return event

    def get_event(self, event_id: str) -> Optional[Event]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM events WHERE event_id = ?', (event_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return Event(
                event_id=row[0], name=row[1], about=row[2], type=row[3], additional_bias=row[4],
                creator_id=row[5], start_date=row[6], postponed=bool(row[7]), threshold=row[8],
                cancelled=bool(row[9]), finalized_slot_id=row[10]
            )
        return None

    def list_events(self) -> List[Event]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM events')
        rows = cur.fetchall()
        conn.close()
        return [Event(
            event_id=row[0], name=row[1], about=row[2], type=row[3], additional_bias=row[4],
            creator_id=row[5], start_date=row[6], postponed=bool(row[7]), threshold=row[8],
            cancelled=bool(row[9]), finalized_slot_id=row[10]
        ) for row in rows]

    def update_event_postponed(self, event_id: str, postponed: bool) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('UPDATE events SET postponed=? WHERE event_id=?', (int(postponed), event_id))
        conn.commit()
        affected = cur.rowcount
        conn.close()
        return affected > 0

    def update_event_cancelled(self, event_id: str, cancelled: bool) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('UPDATE events SET cancelled=? WHERE event_id=?', (int(cancelled), event_id))
        conn.commit()
        affected = cur.rowcount
        conn.close()
        return affected > 0

    def set_finalized_slot(self, event_id: str, slot_id: str) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('UPDATE events SET finalized_slot_id=? WHERE event_id=?', (slot_id, event_id))
        conn.commit()
        affected = cur.rowcount
        conn.close()
        return affected > 0 