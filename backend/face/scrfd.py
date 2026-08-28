"""Step 18 — Face Detection (SCRFD).

Only processes crops of already-tracked persons (Step 12/13), and only
periodically per track (Step 18's "avoid running face detection on every
frame") — never runs on a raw full frame or on vehicle tracks.
"""
import logging
import os
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
from insightface.model_zoo import model_zoo

logger = logging.getLogger("ibvap.face.scrfd")

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODEL_PATH = os.path.join(IBVAP_ROOT, "ai", "scrfd", "scrfd_10g.onnx")

MIN_PERSON_HEIGHT_PX = 80  # a person crop shorter than this is too small for a usable face crop


@dataclass
class FaceDetection:
    bbox: tuple  # (x1, y1, x2, y2), in the coordinate space of the crop passed in
    landmarks: Optional[np.ndarray]  # 5-point landmarks, or None
    score: float


class SCRFDDetector:
    def __init__(self, model_path: str = DEFAULT_MODEL_PATH, providers: Optional[List[str]] = None):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"SCRFD model not found at {model_path}")
        if providers is None:
            providers = [os.environ.get("IBVAP_ORT_PROVIDER", "CPUExecutionProvider")]

        self.model = model_zoo.get_model(model_path, providers=providers)
        self.model.prepare(ctx_id=0, input_size=(640, 640), det_thresh=0.5)
        logger.info("SCRFD loaded from %s", model_path)

    def detect(self, image_bgr: np.ndarray, det_thresh: Optional[float] = None) -> List[FaceDetection]:
        if image_bgr is None or image_bgr.size == 0:
            return []
        if det_thresh is not None:
            self.model.det_thresh = det_thresh
        bboxes, kpss = self.model.detect(image_bgr, max_num=0, metric="default")
        results = []
        for i in range(bboxes.shape[0]):
            x1, y1, x2, y2, score = bboxes[i]
            landmarks = kpss[i] if kpss is not None else None
            results.append(FaceDetection(bbox=(float(x1), float(y1), float(x2), float(y2)), landmarks=landmarks, score=float(score)))
        return results

    def best_face(self, image_bgr: np.ndarray, det_thresh: float = 0.5) -> Optional[FaceDetection]:
        faces = self.detect(image_bgr, det_thresh)
        return max(faces, key=lambda f: f.score) if faces else None


def is_person_crop_worth_checking(bbox_xyxy) -> bool:
    x1, y1, x2, y2 = bbox_xyxy
    return (y2 - y1) >= MIN_PERSON_HEIGHT_PX


def crop_person(frame: np.ndarray, bbox_xyxy):
    h, w = frame.shape[:2]
    x1, y1, x2, y2 = (int(max(0, v)) for v in bbox_xyxy)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 <= x1 or y2 <= y1:
        return None
    return frame[y1:y2, x1:x2]


_detector_singleton: Optional[SCRFDDetector] = None


def get_detector() -> SCRFDDetector:
    global _detector_singleton
    if _detector_singleton is None:
        _detector_singleton = SCRFDDetector()
    return _detector_singleton
