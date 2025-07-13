from typing import List, Optional
from server2.schemas.models import Agent
from server2.infrastructure.db import get_connection

class AgentRepository:
    def create_agent(self, agent: Agent) -> Agent:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            INSERT INTO agents (agent_id, name, timezone, personality, last_active)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            str(agent.agent_id), agent.name, agent.timezone, agent.personality, agent.last_active
        ))
        conn.commit()
        conn.close()
        return agent

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM agents WHERE agent_id = ?', (agent_id,))
        row = cur.fetchone()
        conn.close()
        if row:
            return Agent(
                agent_id=row[0], name=row[1], timezone=row[2], personality=row[3], last_active=row[4]
            )
        return None

    def list_agents(self) -> List[Agent]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('SELECT * FROM agents')
        rows = cur.fetchall()
        conn.close()
        return [Agent(
            agent_id=row[0], name=row[1], timezone=row[2], personality=row[3], last_active=row[4]
        ) for row in rows]

    def update_agent(self, agent_id: str, agent: Agent) -> Optional[Agent]:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('''
            UPDATE agents SET name=?, timezone=?, personality=?, last_active=? WHERE agent_id=?
        ''', (agent.name, agent.timezone, agent.personality, agent.last_active, agent_id))
        conn.commit()
        conn.close()
        return self.get_agent(agent_id)

    def delete_agent(self, agent_id: str) -> bool:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute('DELETE FROM agents WHERE agent_id=?', (agent_id,))
        affected = cur.rowcount
        conn.commit()
        conn.close()
        return affected > 0 