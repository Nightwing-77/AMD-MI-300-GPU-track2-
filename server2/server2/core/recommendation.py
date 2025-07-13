from server2.repository.slot_repository import SlotRepository
from server2.repository.slot_weight_repository import SlotWeightRepository
from server2.repository.slot_weight_crud_repository import SlotWeightCrudRepository
from typing import List, Optional
import logging

class RecommendationEngine:
    def __init__(self):
        self.slot_repo = SlotRepository()
        self.weight_repo = SlotWeightRepository()
        self.weight_crud_repo = SlotWeightCrudRepository()

    def recommend_slot_by_mode(self, event_id: str, meeting_mode: str = "normal") -> Optional[dict]:
        """
        Recommend the best slot based on meeting mode using different algorithms
        """
        slots = self.slot_repo.list_slots(event_id)
        if not slots:
            return None
        
        if meeting_mode in ["urgent", "very_urgent"]:
            return self._greedy_algorithm(slots, "Find least penalized slot")
        else:
            return self._normal_algorithm(slots, "Find highest weighted slot")
    
    def _greedy_algorithm(self, slots: List, algorithm_name: str) -> Optional[dict]:
        """
        Greedy algorithm for urgent/very urgent meetings
        - Finds the slot with the LEAST penalties (highest weight/lowest negative score)
        - Prioritizes immediate availability over perfect optimization
        """
        slot_scores = {}
        
        for slot in slots:
            # Get all weights for this slot
            weights = self.weight_crud_repo.list_weights(slot.slot_id)
            total_weight = sum(w.weight for w in weights)
            
            # For greedy, we want the LEAST penalized slot (highest weight)
            slot_scores[slot.slot_id] = total_weight
            
            logging.info(f"Greedy: Slot {slot.slot_id} has total weight {total_weight:.3f}")
        
        if not slot_scores:
            return None
        
        # Find slot with HIGHEST weight (least penalties)
        best_slot_id = max(slot_scores, key=slot_scores.get)
        best_slot = self.slot_repo.get_slot(best_slot_id)
        
        logging.info(f"Greedy algorithm selected slot {best_slot_id} with weight {slot_scores[best_slot_id]:.3f}")
        
        return {
            "slot": best_slot,
            "algorithm": algorithm_name,
            "total_weight": slot_scores[best_slot_id],
            "all_slots_analyzed": len(slots)
        }
    
    def _normal_algorithm(self, slots: List, algorithm_name: str) -> Optional[dict]:
        """
        Normal algorithm for standard/normal meetings
        - Finds the slot with the BEST overall score (highest positive weight)
        - Considers all factors including availability, preferences, etc.
        - More comprehensive evaluation
        """
        slot_scores = {}
        
        for slot in slots:
            # Get all weights for this slot
            weights = self.weight_crud_repo.list_weights(slot.slot_id)
            total_weight = sum(w.weight for w in weights)
            
            # For normal algorithm, we also consider slot duration and time preferences
            # Add bonus for longer slots (more time for discussion)
            duration_bonus = (slot.duration / 60) * 0.1  # +0.1 per hour
            
            # Add time preference bonus (morning slots are often preferred)
            from datetime import datetime
            try:
                slot_start = datetime.fromisoformat(slot.start_time.replace("Z", "+00:00"))
                hour = slot_start.hour
                
                # Morning preference (9-11 AM UTC)
                if 9 <= hour <= 11:
                    time_bonus = 0.2
                # Afternoon preference (2-4 PM UTC)
                elif 14 <= hour <= 16:
                    time_bonus = 0.1
                else:
                    time_bonus = 0.0
                    
            except Exception:
                time_bonus = 0.0
            
            # Calculate comprehensive score
            comprehensive_score = total_weight + duration_bonus + time_bonus
            slot_scores[slot.slot_id] = comprehensive_score
            
            logging.info(f"Normal: Slot {slot.slot_id} - Base:{total_weight:.3f}, Duration:+{duration_bonus:.3f}, Time:+{time_bonus:.3f}, Total:{comprehensive_score:.3f}")
        
        if not slot_scores:
            return None
        
        # Find slot with HIGHEST comprehensive score
        best_slot_id = max(slot_scores, key=slot_scores.get)
        best_slot = self.slot_repo.get_slot(best_slot_id)
        
        logging.info(f"Normal algorithm selected slot {best_slot_id} with score {slot_scores[best_slot_id]:.3f}")
        
        return {
            "slot": best_slot,
            "algorithm": algorithm_name,
            "total_weight": slot_scores[best_slot_id],
            "all_slots_analyzed": len(slots)
        }

    def recommend_greedy(self, event_id: str, agent_ids: list[str]):
        """Legacy method for backward compatibility"""
        result = self.recommend_slot_by_mode(event_id, "urgent")
        return result["slot"] if result else None 