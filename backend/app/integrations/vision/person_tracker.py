"""Component 4: Multi-Person Tracking & Entry/Exit Zone Crossing."""

from dataclasses import dataclass


@dataclass
class TrackState:
    track_id: str
    last_center_y: float
    crossed_direction: str | None = None  # entry | exit | None
    counted: bool = False


class PersonTracker:
    """
    Tracks multiple people simultaneously across frames and evaluates entry/exit line crossings.
    Prevents repeatedly counting a person who stays stationary inside the camera view.
    """

    def __init__(
        self,
        line_y_ratio: float = 0.5,
        allow_reverse_crossing: bool = False,
        hysteresis: float = 0.04,
    ) -> None:
        self.line_y_ratio = line_y_ratio
        self.allow_reverse_crossing = allow_reverse_crossing
        self.hysteresis = hysteresis
        self._tracks: dict[str, TrackState] = {}

    def evaluate_zone_crossing(
        self,
        *,
        track_id: str,
        center_y_ratio: float,
        explicit_direction: str | None = None,
    ) -> str:
        """
        Return 'entry', 'exit', or 'in_view' (already counted / no line crossing).
        """
        existing = self._tracks.get(track_id)
        if explicit_direction in ("entry", "exit"):
            if existing and existing.counted and existing.crossed_direction == explicit_direction:
                return "in_view"
            self._tracks[track_id] = TrackState(
                track_id=track_id,
                last_center_y=center_y_ratio,
                crossed_direction=explicit_direction,
                counted=True,
            )
            return explicit_direction

        if not existing:
            self._tracks[track_id] = TrackState(track_id=track_id, last_center_y=center_y_ratio)
            return "in_view"

        prev_y = existing.last_center_y
        existing.last_center_y = center_y_ratio
        if existing.counted and not self.allow_reverse_crossing:
            return "in_view"

        entry_threshold = self.line_y_ratio + (self.hysteresis if existing.counted else 0.0)
        exit_threshold = self.line_y_ratio - (self.hysteresis if existing.counted else 0.0)

        if prev_y < self.line_y_ratio and center_y_ratio >= entry_threshold and existing.crossed_direction != "entry":
            existing.crossed_direction = "entry"
            existing.counted = True
            return "entry"
        if prev_y > self.line_y_ratio and center_y_ratio <= exit_threshold and existing.crossed_direction != "exit":
            existing.crossed_direction = "exit"
            existing.counted = True
            return "exit"
        return "in_view"
