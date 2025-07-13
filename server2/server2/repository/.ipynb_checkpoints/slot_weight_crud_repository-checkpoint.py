from typing import List, Optional
from server2.schemas.models import SlotWeight
from server2.infrastructure.db import get_connection

class SlotWeightCrudRepository:
    def create_weight(self, weight: SlotWeight) -> SlotWeight:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO slot_weights (weight_id, slot_id, agent_id, weight, timestamp)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            str(weight.weight_id), weight.slot_id, weight.agent_id, weight.weight, weight.timestamp
        ))
        conn.commit()
        conn.close()
        return weight

    def get_weight(self, weight_id: str) -> Optional[SlotWeight]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM slot_weights WHERE weight_id = ?', (weight_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return SlotWeight(
                weight_id=row[0], slot_id=row[1], agent_id=row[2], weight=row[3], timestamp=row[4]
            )
        return None

    def list_weights(self, slot_id: str) -> List[SlotWeight]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM slot_weights WHERE slot_id = ?', (slot_id,))
        rows = cur.fetchall()
        conn.close()
        return [SlotWeight(
            weight_id=row[0], slot_id=row[1], agent_id=row[2], weight=row[3], timestamp=row[4]
        ) for row in rows]

    def update_weight(self, weight_id: str, weight: SlotWeight) -> Optional[SlotWeight]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            UPDATE slot_weights SET slot_id=?, agent_id=?, weight=?, timestamp=? WHERE weight_id=?
        ''', (weight.slot_id, weight.agent_id, weight.weight, weight.timestamp, weight_id))
        conn.commit()
        conn.close()
        return self.get_weight(weight_id)

    def delete_weight(self, weight_id: str) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('DELETE FROM slot_weights WHERE weight_id=?', (weight_id,))
        affected = cur.rowcount
        conn.commit()
        conn.close()
        return affected > 0

    def create_weights_batch(self, weights: List[SlotWeight]) -> List[SlotWeight]:
        """Create multiple weights in a single database transaction"""
        if not weights:
            return []
        
        conn = get_connection()
        cur = conn.cursor()
        
        # Prepare batch insert
        weight_data = [
            (str(weight.weight_id), weight.slot_id, weight.agent_id, weight.weight, weight.timestamp)
            for weight in weights
        ]
        
        # Execute batch insert
        cur.executemany('''
            INSERT INTO slot_weights (weight_id, slot_id, agent_id, weight, timestamp)
            VALUES (?, ?, ?, ?, ?)
        ''', weight_data)
        
        conn.commit()
        conn.close()
        
        return weights

 