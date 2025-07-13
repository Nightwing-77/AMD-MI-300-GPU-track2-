from fastapi import APIRouter, Path
from pydantic import BaseModel
from server2.core.recommendation import RecommendationEngine
from server2.schemas.models import Slot
from typing import Optional, Dict, Any

router = APIRouter()
engine = RecommendationEngine()

class RecommendRequest(BaseModel):
    strategy: str = "greedy"
    agent_ids: list[str] = []
    meeting_mode: str = "normal"  # urgent, very_urgent, normal, best_availability

class RecommendationResponse(BaseModel):
    slot: Optional[Slot] = None
    algorithm: str = ""
    total_weight: float = 0.0
    all_slots_analyzed: int = 0
    meeting_mode: str = ""
    success: bool = False
    message: str = ""

@router.post("/events/{event_id}/recommend", response_model=RecommendationResponse)
def recommend_slot(event_id: str = Path(...), req: RecommendRequest = None):
    try:
        if not req:
            req = RecommendRequest()
        
        # Use the new mode-based recommendation
        result = engine.recommend_slot_by_mode(event_id, req.meeting_mode)
        
        if result:
            return RecommendationResponse(
                slot=result["slot"],
                algorithm=result["algorithm"],
                total_weight=result["total_weight"],
                all_slots_analyzed=result["all_slots_analyzed"],
                meeting_mode=req.meeting_mode,
                success=True,
                message=f"Found best slot using {result['algorithm']}"
            )
        else:
            return RecommendationResponse(
                success=False,
                message="No suitable slots found",
                meeting_mode=req.meeting_mode
            )
            
    except Exception as e:
        return RecommendationResponse(
            success=False,
            message=f"Error during recommendation: {str(e)}",
            meeting_mode=req.meeting_mode if req else "unknown"
        )

@router.post("/events/{event_id}/recommend_by_mode/{meeting_mode}")
def recommend_by_mode(event_id: str, meeting_mode: str):
    """Direct endpoint to recommend by meeting mode"""
    try:
        result = engine.recommend_slot_by_mode(event_id, meeting_mode)
        
        if result:
            return {
                "success": True,
                "slot": result["slot"].dict() if result["slot"] else None,
                "algorithm": result["algorithm"],
                "total_weight": result["total_weight"],
                "all_slots_analyzed": result["all_slots_analyzed"],
                "meeting_mode": meeting_mode
            }
        else:
            return {
                "success": False,
                "message": "No suitable slots found",
                "meeting_mode": meeting_mode
            }
            
    except Exception as e:
        return {
            "success": False,
            "message": f"Error during recommendation: {str(e)}",
            "meeting_mode": meeting_mode
        } 