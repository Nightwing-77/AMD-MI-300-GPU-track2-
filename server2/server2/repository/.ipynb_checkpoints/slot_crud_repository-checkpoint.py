from typing import List, Optional
from server2.schemas.models import Slot
from server2.infrastructure.db import get_connection

class SlotCrudRepository:
    def create_slot(self, slot: Slot) -> Slot:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO slots (slot_id, event_id, start_time, end_time, duration, status)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            str(slot.slot_id), slot.event_id, slot.start_time, slot.end_time, slot.duration, slot.status
        ))
        conn.commit()
        conn.close()
        return slot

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

    def list_slots(self, event_id: str) -> List[Slot]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM slots WHERE event_id = ?', (event_id,))
        rows = cur.fetchall()
        conn.close()
        return [Slot(
            slot_id=row[0], event_id=row[1], start_time=row[2], end_time=row[3], duration=row[4], status=row[5]
        ) for row in rows]

    def update_slot(self, slot_id: str, slot: Slot) -> Optional[Slot]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            UPDATE slots SET start_time=?, end_time=?, duration=?, status=? WHERE slot_id=?
        ''', (slot.start_time, slot.end_time, slot.duration, slot.status, slot_id))
        conn.commit()
        conn.close()
        return self.get_slot(slot_id)

    def delete_slot(self, slot_id: str) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('DELETE FROM slots WHERE slot_id=?', (slot_id,))
        affected = cur.rowcount
        conn.commit()
        conn.close()
        return affected > 0

    def update_slot_status(self, slot_id: str, status: str) -> bool:
        """Update the status of a slot (e.g., 'available', 'finalized', 'cancelled')"""
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('UPDATE slots SET status=? WHERE slot_id=?', (status, slot_id))
        affected = cur.rowcount
        conn.commit()
        conn.close()
        return affected > 0 