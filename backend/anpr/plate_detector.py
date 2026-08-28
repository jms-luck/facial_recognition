"""Step 23 — ANPR, plate detection stage.

YOLO11n (Step 11) already told us where the vehicles are; this runs a
second, lightweight single-class YOLOv11 detector (fine-tuned for license
plates: morsetechlab/yolov11-license-plate-detection, nano variant) only
inside each vehicle's crop to find the plate region.
"""
import logging
import os
from dataclasses import dataclass
from typing import List, Optional

import cv2
import numpy as np
import onnxruntime as ort

from backend.detection.preprocess import preprocess_frame, scale_boxes_to_original

logger = logging.getLogger("ibvap.anpr.plate_detector")

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODEL_PATH = os.path.join(IBVAP_ROOT, "ai", "anpr", "plate_detector.onnx")


@dataclass
class PlateDetection:
    bbox: tuple  # (x1, y1, x2, y2) in the coordinate space of the image passed in
    confidence: float


class PlateDetector:
    def __init__(self, model_path: str = DEFAULT_MODEL_PATH, providers: Optional[List[str]] = None):
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Plate detector ONNX model not found at {model_path}")
        if providers is None:
            providers = [os.environ.get("IBVAP_ORT_PROVIDER", "CPUExecutionProvider")]

        self.session = ort.InferenceSession(model_path, providers=providers)
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = (640, 640)
        logger.info("Plate detector loaded (providers=%s)", self.session.get_providers())

    def detect(self, image_bgr: np.ndarray, conf_threshold: float = 0.4, iou_threshold: float = 0.45) -> List[PlateDetection]:
        if image_bgr is None or image_bgr.size == 0:
            return []

        tensor, ratio, pad, _roi = preprocess_frame(image_bgr, roi_json=None, input_size=self.input_size)
        raw_output = self.session.run(None, {self.input_name: tensor})[0]  # (1, 5, N)
        predictions = np.squeeze(raw_output, axis=0).T  # (N, 5): [cx, cy, w, h, score]

        boxes_cxcywh = predictions[:, :4]
        scores = predictions[:, 4]

        keep = scores >= conf_threshold
        boxes_cxcywh, scores = boxes_cxcywh[keep], scores[keep]
        if len(boxes_cxcywh) == 0:
            return []

        boxes_xyxy = np.empty_like(boxes_cxcywh)
        boxes_xyxy[:, 0] = boxes_cxcywh[:, 0] - boxes_cxcywh[:, 2] / 2
        boxes_xyxy[:, 1] = boxes_cxcywh[:, 1] - boxes_cxcywh[:, 3] / 2
        boxes_xyxy[:, 2] = boxes_cxcywh[:, 0] + boxes_cxcywh[:, 2] / 2
        boxes_xyxy[:, 3] = boxes_cxcywh[:, 1] + boxes_cxcywh[:, 3] / 2

        nms_indices = cv2.dnn.NMSBoxes(boxes_xyxy.tolist(), scores.tolist(), conf_threshold, iou_threshold)
        if len(nms_indices) == 0:
            return []
        nms_indices = np.array(nms_indices).flatten()

        boxes_xyxy = scale_boxes_to_original(boxes_xyxy[nms_indices], ratio, pad)
        scores = scores[nms_indices]

        h, w = image_bgr.shape[:2]
        results = []
        for box, score in zip(boxes_xyxy, scores):
            x1, y1, x2, y2 = box
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            results.append(PlateDetection(bbox=(float(x1), float(y1), float(x2), float(y2)), confidence=float(score)))
        return results

    def best_plate(self, image_bgr: np.ndarray, conf_threshold: float = 0.4) -> Optional[PlateDetection]:
        plates = self.detect(image_bgr, conf_threshold)
        return max(plates, key=lambda p: p.confidence) if plates else None


_detector_singleton: Optional[PlateDetector] = None


def get_detector() -> PlateDetector:
    global _detector_singleton
    if _detector_singleton is None:
        _detector_singleton = PlateDetector()
    return _detector_singleton
