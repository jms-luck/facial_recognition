"""Step 10 — Frame Preprocessing.

Frame -> Resize -> ROI filtering -> Normalization -> AI

This runs before every YOLO11n inference call (Step 11). Kept as an explicit,
hand-rolled pipeline (rather than relying on a high-level wrapper) because
the inference engine is ONNX Runtime / OpenVINO (Step 11), which expects a
ready-made NCHW float32 tensor.
"""
import json
from typing import Optional

import cv2
import numpy as np

DEFAULT_INPUT_SIZE = (640, 640)


def apply_roi(frame: np.ndarray, roi_json: Optional[str]) -> np.ndarray:
    """Blacks out everything outside the operator-configured ROI polygon so
    the model only "sees" the relevant part of the scene. `roi_json` is a
    JSON array of [x, y] points normalized to 0..1 of the frame size, or
    None/empty to process the full frame."""
    if not roi_json:
        return frame

    try:
        points = json.loads(roi_json)
    except (json.JSONDecodeError, TypeError):
        return frame
    if not points or len(points) < 3:
        return frame

    h, w = frame.shape[:2]
    poly = np.array([[int(x * w), int(y * h)] for x, y in points], dtype=np.int32)

    mask = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(mask, [poly], 255)
    return cv2.bitwise_and(frame, frame, mask=mask)


def letterbox_resize(frame: np.ndarray, new_shape=DEFAULT_INPUT_SIZE, color=(114, 114, 114)):
    """Resize with unchanged aspect ratio using padding (standard YOLO
    letterbox). Returns (resized_image, scale_ratio, (pad_w, pad_h))."""
    h, w = frame.shape[:2]
    new_h, new_w = new_shape

    ratio = min(new_w / w, new_h / h)
    resized_w, resized_h = int(round(w * ratio)), int(round(h * ratio))

    pad_w, pad_h = new_w - resized_w, new_h - resized_h
    pad_w /= 2
    pad_h /= 2

    resized = cv2.resize(frame, (resized_w, resized_h), interpolation=cv2.INTER_LINEAR)

    top, bottom = int(round(pad_h - 0.1)), int(round(pad_h + 0.1))
    left, right = int(round(pad_w - 0.1)), int(round(pad_w + 0.1))
    padded = cv2.copyMakeBorder(resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)

    return padded, ratio, (pad_w, pad_h)


def to_input_tensor(padded_bgr: np.ndarray) -> np.ndarray:
    """BGR uint8 HWC -> normalized RGB float32 NCHW, ready for ONNX Runtime."""
    rgb = cv2.cvtColor(padded_bgr, cv2.COLOR_BGR2RGB)
    normalized = rgb.astype(np.float32) / 255.0
    chw = normalized.transpose(2, 0, 1)
    return np.expand_dims(chw, axis=0)


def preprocess_frame(frame: np.ndarray, roi_json: Optional[str] = None, input_size=DEFAULT_INPUT_SIZE):
    """Full Step 10 pipeline. Returns (input_tensor, ratio, pad, roi_frame)."""
    roi_frame = apply_roi(frame, roi_json)
    padded, ratio, pad = letterbox_resize(roi_frame, input_size)
    tensor = to_input_tensor(padded)
    return tensor, ratio, pad, roi_frame


def scale_boxes_to_original(boxes_xyxy: np.ndarray, ratio: float, pad) -> np.ndarray:
    """Map boxes from the letterboxed/model input space back to the original
    (or ROI-masked, same-size-as-original) frame coordinates."""
    if boxes_xyxy.size == 0:
        return boxes_xyxy
    pad_w, pad_h = pad
    boxes = boxes_xyxy.copy()
    boxes[:, [0, 2]] -= pad_w
    boxes[:, [1, 3]] -= pad_h
    boxes[:, :4] /= ratio
    return boxes
