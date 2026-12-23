from dataclasses import dataclass


@dataclass
class TrackedPerson:
    track_id: str
    direction: str  # entry | exit
    person_category: str  # visitor | staff | anonymous
    pseudonymous_visitor_id: str | None = None
    staff_id: str | None = None
    confidence: float = 0.9


class EntryExitTracker:
    """Maintains line-crossing track state so stationary people are not double-counted."""

    def __init__(self) -> None:
        self._seen_direction: dict[str, str] = {}

    def classify_crossing(
        self,
        *,
        track_id: str,
        direction: str,
        person_category: str = "visitor",
        pseudonymous_visitor_id: str | None = None,
        staff_id: str | None = None,
        confidence: float = 0.9,
    ) -> TrackedPerson | None:
        if self._seen_direction.get(track_id) == direction:
            return None  # Prevent duplicate count for same track crossing
        self._seen_direction[track_id] = direction
        return TrackedPerson(
            track_id=track_id,
            direction=direction,
            person_category=person_category,
            pseudonymous_visitor_id=pseudonymous_visitor_id,
            staff_id=staff_id,
            confidence=confidence,
        )
