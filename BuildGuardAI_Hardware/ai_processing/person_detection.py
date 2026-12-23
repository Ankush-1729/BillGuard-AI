from dataclasses import dataclass


@dataclass
class DetectionBox:
    confidence: float
    bbox: tuple[int, int, int, int]
    label: str = "person"


class EdgePersonDetector:
    """
    Wrapper around YOLO / Hailo AI person detection.
    On Raspberry Pi 5 + Hailo-8L this invokes the HEF/YOLO pipeline;
    in simulated/headless mode it provides deterministic test detections.
    """

    def __init__(self, confidence_threshold: float = 0.6) -> None:
        self.confidence_threshold = confidence_threshold

    def detect_simulated(self, count: int = 1) -> list[DetectionBox]:
        return [
            DetectionBox(confidence=0.92, bbox=(120 + i * 40, 80, 220 + i * 40, 360))
            for i in range(count)
        ]
