"""Step 19 — AdaFace face recognition.

Loads the official AdaFace (IR18, WebFace4M) checkpoint published by the
paper's authors (arXiv 2204.00964) on Hugging Face Hub, and turns an aligned
face crop into a 512-dim embedding for similarity search (Step 20-22).

The HF repo ships a custom PyTorch model (`trust_remote_code`) whose loader
script relies on relative paths for its weight/config files, so it must be
imported with the process's cwd temporarily pointed at the downloaded
snapshot directory — see `_load_model()`.
"""
import importlib.util
import logging
import os
import sys
import threading
from typing import Optional

import numpy as np
import torch
from insightface.utils import face_align
from torchvision.transforms import Compose, Normalize, ToTensor

logger = logging.getLogger("ibvap.face.adaface")

HF_REPO_ID = os.environ.get("IBVAP_ADAFACE_REPO", "minchul/cvlface_adaface_ir18_webface4m")
EMBED_DIM = 512

_preprocess = Compose([ToTensor(), Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])])


def _load_model():
    from huggingface_hub import snapshot_download

    snapshot_dir = snapshot_download(HF_REPO_ID)

    sys.path.insert(0, snapshot_dir)
    old_cwd = os.getcwd()
    os.chdir(snapshot_dir)
    try:
        spec = importlib.util.spec_from_file_location("ibvap_adaface_wrapper", os.path.join(snapshot_dir, "wrapper.py"))
        wrapper_mod = importlib.util.module_from_spec(spec)
        sys.modules["ibvap_adaface_wrapper"] = wrapper_mod  # required before exec: transformers inspects this at class-definition time
        spec.loader.exec_module(wrapper_mod)
        config = wrapper_mod.ModelConfig()
        model = wrapper_mod.CVLFaceRecognitionModel(config)
    finally:
        os.chdir(old_cwd)
        sys.path.remove(snapshot_dir)

    model.eval()
    logger.info("AdaFace loaded from %s (%s)", HF_REPO_ID, snapshot_dir)
    return model


class AdaFaceEncoder:
    def __init__(self):
        self.model = _load_model()
        self._lock = threading.Lock()  # torch modules aren't guaranteed thread-safe for concurrent forward calls

    def embed(self, aligned_face_rgb_112: np.ndarray) -> np.ndarray:
        """aligned_face_rgb_112: a 112x112 RGB uint8 face crop, already
        aligned (see align_face). Returns an L2-normalized 512-dim vector."""
        tensor = _preprocess(aligned_face_rgb_112).unsqueeze(0)
        with self._lock, torch.no_grad():
            out = self.model(tensor)
        vec = out.squeeze(0).cpu().numpy().astype(np.float32)
        norm = np.linalg.norm(vec)
        return vec / norm if norm > 0 else vec

    def embed_batch(self, aligned_faces_rgb_112: list) -> np.ndarray:
        if not aligned_faces_rgb_112:
            return np.zeros((0, EMBED_DIM), dtype=np.float32)
        tensors = torch.stack([_preprocess(f) for f in aligned_faces_rgb_112])
        with self._lock, torch.no_grad():
            out = self.model(tensors)
        vecs = out.cpu().numpy().astype(np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return vecs / norms


def align_face(frame_bgr: np.ndarray, landmarks_5pt: np.ndarray) -> np.ndarray:
    """Warps the face to a canonical 112x112 RGB crop using the 5-point
    landmarks SCRFD (Step 18) already produced — required for AdaFace/ArcFace-
    style embeddings to be meaningful (a plain resize is not enough)."""
    aligned_bgr = face_align.norm_crop(frame_bgr, landmarks_5pt, image_size=112, mode="arcface")
    return np.ascontiguousarray(aligned_bgr[:, :, ::-1])  # BGR -> RGB


_encoder_singleton: Optional[AdaFaceEncoder] = None


def get_encoder() -> AdaFaceEncoder:
    global _encoder_singleton
    if _encoder_singleton is None:
        _encoder_singleton = AdaFaceEncoder()
    return _encoder_singleton
