from typing import List
from server2.schemas.models import SlotWeight
from server2.infrastructure.db import get_connection

class SlotWeightRepository:
    def get_weights_for_slot(self, slot_id: str, agent_ids: list[str]) -> List[SlotWeight]:
        conn = get_connection()
        cur = conn.cursor()
        q_marks = ','.join('?' for _ in agent_ids)
        cur.execute(f'SELECT * FROM slot_weights WHERE slot_id = ? AND agent_id IN ({q_marks})', (slot_id, *agent_ids))
        rows = cur.fetchall()
        conn.close()
        return [SlotWeight(
            weight_id=row[0], slot_id=row[1], agent_id=row[2], weight=row[3], timestamp=row[4]
        ) for row in rows] 