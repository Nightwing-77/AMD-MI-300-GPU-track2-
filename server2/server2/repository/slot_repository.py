from typing import List, Optional
from server2.schemas.models import Slot
from server2.infrastructure.db import get_connection

class SlotRepository:
    def list_slots(self, event_id: str) -> List[Slot]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM slots WHERE event_id = ?', (event_id,))
        rows = cur.fetchall()
        conn.close()
        return [Slot(
            slot_id=row[0], event_id=row[1], start_time=row[2], end_time=row[3], duration=row[4], status=row[5]
        ) for row in rows]

    def get_slot(self, slot_id: str) -> Optional[Slot]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM slots WHERE slot_id = ?', (slot_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return Slot(
                slot_id=row[0], event_id=row[1], start_time=row[2], end_time=row[3], duration=row[4], status=row[5]
            )
        return None 