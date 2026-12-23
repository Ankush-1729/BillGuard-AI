"""Component 1: Person Detection (separated from face detection and tracking)."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class PersonBoundingBox:
    x1: int
    y1: int
    x2: int
    y2: int
    confidence: float


class PersonDetector:
    """
    Detects people in a camera frame using YOLO (ultralytics), with honest fallback to
    OpenCV C++ HOG people detection when PyTorch DLLs are blocked by Windows App Control.
    Never returns simulated/fake detections.
    """

    def __init__(
        self,
        model_path: str = "yolov8n.pt",
        min_confidence: float = 0.45,
        prefer_backend: str = "auto",  # auto | yolo | hog
    ) -> None:
        self.model_path = model_path
        self.min_confidence = min_confidence
        self.prefer_backend = prefer_backend
        self._model = None
        self._hog = None
        self.active_backend: str = "uninitialized"
        self.last_load_error: str | None = None

    def _init_backend(self) -> None:
        if self.prefer_backend == "hog":
            self._init_hog()
            return

        try:
            from ultralytics import YOLO  # type: ignore

            self._model = YOLO(self.model_path)
            self.active_backend = "yolo"
            return
        except (ImportError, OSError) as exc:
            self.last_load_error = str(exc)
            if self.prefer_backend == "yolo":
                self.active_backend = "unavailable"
                return
            self._init_hog()

    def _init_hog(self) -> None:
        try:
            import cv2  # type: ignore

            hog = cv2.HOGDescriptor()
            hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
            self._hog = hog
            self.active_backend = "opencv_hog"
        except (ImportError, OSError) as exc:
            self.last_load_error = str(exc)
            self.active_backend = "unavailable"

    def detect(self, frame) -> list[PersonBoundingBox]:
        if frame is None:
            return []
        if self.active_backend == "uninitialized":
            self._init_backend()

        if self.active_backend == "yolo" and self._model is not None:
            results = self._model(frame, classes=[0], conf=self.min_confidence, verbose=False)
            boxes: list[PersonBoundingBox] = []
            for r in results:
                for box in r.boxes:
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    conf = float(box.conf[0])
                    boxes.append(PersonBoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, confidence=conf))
            return boxes

        if self.active_backend == "opencv_hog" and self._hog is not None:
            rects, weights = self._hog.detectMultiScale(
                frame,
                winStride=(8, 8),
                padding=(8, 8),
                scale=1.05,
            )
            boxes = []
            for (x, y, w, h), weight in zip(rects, weights):
                conf = min(0.99, round(float(weight), 2))
                if conf >= min(0.3, self.min_confidence):
                    boxes.append(
                        PersonBoundingBox(
                            x1=int(x),
                            y1=int(y),
                            x2=int(x + w),
                            y2=int(y + h),
                            confidence=conf,
                        )
                    )
            return boxes

        return []
