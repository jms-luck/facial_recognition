"""Step 23 — ANPR, OCR stage (PaddleOCR).

Plate Crop -> Preprocessing -> PaddleOCR -> Plate Number.

NOTE: `enable_mkldnn=False` is required in this environment — PaddlePaddle
3.3.1's oneDNN/PIR backend throws `NotImplementedError:
ConvertPirAttribute2RuntimeAttribute ...` on this Windows/CPU build during
text detection with MKLDNN enabled. Without this flag PaddleOCR cannot run
here at all; if a future paddlepaddle release fixes the regression, this
can be removed (or made env-configurable) to regain the MKLDNN speed-up.
"""
import logging
import re
import threading
from typing import Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger("ibvap.anpr.ocr")

MIN_HEIGHT_FOR_OCR = 48
_PLATE_CHARS = re.compile(r"[^A-Z0-9]")


def _preprocess_plate(crop: np.ndarray) -> np.ndarray:
    h, w = crop.shape[:2]
    if h < MIN_HEIGHT_FOR_OCR:
        scale = MIN_HEIGHT_FOR_OCR / h
        crop = cv2.resize(crop, (int(w * scale), MIN_HEIGHT_FOR_OCR), interpolation=cv2.INTER_CUBIC)
    return crop


def _clean_plate_text(text: str) -> str:
    return _PLATE_CHARS.sub("", text.upper())


class PlateOCR:
    def __init__(self):
        from paddleocr import PaddleOCR

        self._lock = threading.Lock()
        self.engine = PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            lang="en",
            enable_mkldnn=False,
        )
        logger.info("PaddleOCR loaded")

    def read_plate(self, plate_crop_bgr: np.ndarray, min_confidence: float = 0.5) -> Tuple[Optional[str], float]:
        if plate_crop_bgr is None or plate_crop_bgr.size == 0:
            return None, 0.0

        processed = _preprocess_plate(plate_crop_bgr)
        with self._lock:
            results = self.engine.predict(processed)

        best_text, best_score = None, 0.0
        for r in results:
            texts = r.get("rec_texts", [])
            scores = r.get("rec_scores", [])
            for text, score in zip(texts, scores):
                cleaned = _clean_plate_text(text)
                if cleaned and score > best_score:
                    best_text, best_score = cleaned, score

        if best_text is None or best_score < min_confidence:
            return None, best_score
        return best_text, best_score


_ocr_singleton: Optional[PlateOCR] = None


def get_ocr() -> PlateOCR:
    global _ocr_singleton
    if _ocr_singleton is None:
        _ocr_singleton = PlateOCR()
    return _ocr_singleton
