"""Step 11 — YOLO11n object detection.

Runs YOLO11n (exported to ONNX by ai/yolo/export_model.py) through ONNX
Runtime on scheduled frames (Steps 8-9 decide *when*; this decides *what's in
the frame*). Detects person, vehicle, animal, and weapon classes — returns
raw detections with class, confidence, bounding box, timestamp, camera ID.
No alerting here.
"""
import logging
import os
import time
from dataclasses import dataclass
from typing import List, Optional

import cv2
import numpy as np
import onnxruntime as ort

from backend.detection.preprocess import preprocess_frame, scale_boxes_to_original

logger = logging.getLogger("ibvap.detection.yolo")

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_MODEL_PATH = os.path.join(IBVAP_ROOT, "ai", "yolo", "yolo11n.onnx")

PERSON_CLASS_IDS = {0}
VEHICLE_CLASS_IDS = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
ANIMAL_CLASS_IDS = {
    14: "bird", 15: "cat", 16: "dog", 17: "horse", 18: "sheep",
    19: "cow", 20: "elephant", 21: "bear", 22: "zebra", 23: "giraffe",
}
WEAPON_CLASS_IDS = {43: "knife", 76: "scissors"}
RELEVANT_CLASS_IDS = (
    PERSON_CLASS_IDS
    | set(VEHICLE_CLASS_IDS.keys())
    | set(ANIMAL_CLASS_IDS.keys())
    | set(WEAPON_CLASS_IDS.keys())
)

COCO_NAMES = {
    0: "person", 1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck",
    14: "bird", 15: "cat", 16: "dog", 17: "horse", 18: "sheep",
    19: "cow", 20: "elephant", 21: "bear", 22: "zebra", 23: "giraffe",
    43: "knife", 76: "scissors",
}


@dataclass
class Detection:
    camera_id: str
    class_id: int
    class_name: str
    category: str  # "person" | "vehicle" | "animal" | "weapon"
    confidence: float
    bbox: tuple  # (x1, y1, x2, y2) in original frame pixel coords
    timestamp: float


class YoloDetector:
    def __init__(self, model_path: str = DEFAULT_MODEL_PATH, providers: Optional[List[str]] = None):
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"YOLO11n ONNX model not found at {model_path}. Run ai/yolo/export_model.py first."
            )

        if providers is None:
            providers = [os.environ.get("IBVAP_ORT_PROVIDER", "CPUExecutionProvider")]

        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess_options.intra_op_num_threads = int(os.environ.get("IBVAP_ORT_THREADS", "4"))
        sess_options.inter_op_num_threads = 2
        sess_options.enable_mem_pattern = True
        sess_options.enable_cpu_mem_arena = True

        self.session = ort.InferenceSession(model_path, sess_options=sess_options, providers=providers)
        self.input_name = self.session.get_inputs()[0].name
        self.input_size = tuple(self.session.get_inputs()[0].shape[2:4])
        logger.info("YOLO11n loaded (providers=%s, input_size=%s, threads=%d)",
                    self.session.get_providers(), self.input_size, sess_options.intra_op_num_threads)

    def infer(
        self,
        frame: np.ndarray,
        camera_id: str,
        roi_json: Optional[str] = None,
        conf_threshold: float = 0.4,
        iou_threshold: float = 0.45,
    ) -> List[Detection]:
        tensor, ratio, pad, _roi_frame = preprocess_frame(frame, roi_json, self.input_size)

        raw_output = self.session.run(None, {self.input_name: tensor})[0]  # (1, 84, N)
        predictions = np.squeeze(raw_output, axis=0).T  # (N, 84): [cx, cy, w, h, cls0..cls79]

        boxes_cxcywh = predictions[:, :4]
        class_scores = predictions[:, 4:]
        class_ids = np.argmax(class_scores, axis=1)
        confidences = class_scores[np.arange(len(class_scores)), class_ids]

        keep = confidences >= conf_threshold
        boxes_cxcywh, class_ids, confidences = boxes_cxcywh[keep], class_ids[keep], confidences[keep]

        relevant = np.array([cid in RELEVANT_CLASS_IDS for cid in class_ids], dtype=bool)
        boxes_cxcywh, class_ids, confidences = boxes_cxcywh[relevant], class_ids[relevant], confidences[relevant]

        if len(boxes_cxcywh) == 0:
            return []

        boxes_xyxy = self._cxcywh_to_xyxy(boxes_cxcywh)

        nms_indices = cv2.dnn.NMSBoxes(
            bboxes=boxes_xyxy.tolist(),
            scores=confidences.tolist(),
            score_threshold=conf_threshold,
            nms_threshold=iou_threshold,
        )
        if len(nms_indices) == 0:
            return []
        nms_indices = np.array(nms_indices).flatten()

        boxes_xyxy = scale_boxes_to_original(boxes_xyxy[nms_indices], ratio, pad)
        class_ids = class_ids[nms_indices]
        confidences = confidences[nms_indices]

        h, w = frame.shape[:2]
        now = time.time()
        detections = []
        for box, cls_id, conf in zip(boxes_xyxy, class_ids, confidences):
            x1, y1, x2, y2 = box
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            cls_id = int(cls_id)
            if cls_id in PERSON_CLASS_IDS:
                category = "person"
            elif cls_id in ANIMAL_CLASS_IDS:
                category = "animal"
            elif cls_id in WEAPON_CLASS_IDS:
                category = "weapon"
            else:
                category = "vehicle"
            detections.append(
                Detection(
                    camera_id=camera_id,
                    class_id=cls_id,
                    class_name=COCO_NAMES.get(cls_id, str(cls_id)),
                    category=category,
                    confidence=float(conf),
                    bbox=(float(x1), float(y1), float(x2), float(y2)),
                    timestamp=now,
                )
            )
        return detections

    @staticmethod
    def _cxcywh_to_xyxy(boxes: np.ndarray) -> np.ndarray:
        xyxy = np.empty_like(boxes)
        xyxy[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xyxy[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xyxy[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
        xyxy[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
        return xyxy


_detector_singleton: Optional[YoloDetector] = None


def get_detector() -> YoloDetector:
    global _detector_singleton
    if _detector_singleton is None:
        _detector_singleton = YoloDetector()
    return _detector_singleton
