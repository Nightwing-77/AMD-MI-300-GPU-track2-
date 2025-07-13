from pydantic import BaseModel
from typing import Optional, Dict, Any, Union

class BroadcastRequest(BaseModel):
    subject: str
    data: Union[str, dict, bytes]
    headers: Optional[Dict[str, str]] = None
    reply: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None 