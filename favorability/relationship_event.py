from __future__ import annotations


class RelationshipEventDetector:
    def detect(self, old_state: dict, new_state: dict, context: dict) -> list[dict]:
        events: list[dict] = []
        old_stage = old_state.get("intimacy_stage")
        new_stage = new_state.get("intimacy_stage")
        if old_stage and new_stage and old_stage != new_stage:
            events.append(
                {
                    "type": "intimacy_stage_changed",
                    "old_stage": old_stage,
                    "new_stage": new_stage,
                    "trace_id": context.get("trace_id"),
                    "user_id": context.get("user_id"),
                }
            )
        return events
