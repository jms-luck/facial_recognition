"""Step 20 — FAISS-backed vector store: add/search/remove over face (and
later, other) embeddings, with the id-mapping and index persisted to disk so
a container restart doesn't lose registered faces.
"""
import json
import os
import threading

import faiss
import numpy as np

EMBED_DIM = 512

INDEX_DIR = os.environ.get("IBVAP_FAISS_INDEX_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index"))
INDEX_PATH = os.path.join(INDEX_DIR, "face_index.faiss")
IDMAP_PATH = os.path.join(INDEX_DIR, "id_map.json")


class VectorStore:
    def __init__(self, dim: int = EMBED_DIM):
        self.dim = dim
        self._lock = threading.Lock()
        os.makedirs(INDEX_DIR, exist_ok=True)

        if os.path.exists(INDEX_PATH):
            self.index = faiss.read_index(INDEX_PATH)
        else:
            self.index = faiss.IndexIDMap2(faiss.IndexFlatIP(dim))

        self._next_id = 1
        self._id_to_key: dict = {}  # faiss int id (str) -> external vector_id
        self._key_to_id: dict = {}  # external vector_id -> faiss int id
        if os.path.exists(IDMAP_PATH):
            with open(IDMAP_PATH, "r") as f:
                saved = json.load(f)
            self._next_id = saved.get("next_id", 1)
            self._id_to_key = {int(k): v for k, v in saved.get("id_to_key", {}).items()}
            self._key_to_id = {v: int(k) for k, v in self._id_to_key.items()}

    def _persist(self):
        faiss.write_index(self.index, INDEX_PATH)
        with open(IDMAP_PATH, "w") as f:
            json.dump({"next_id": self._next_id, "id_to_key": self._id_to_key}, f)

    def add(self, vector_id: str, embedding: np.ndarray):
        embedding = _as_normalized_row(embedding, self.dim)
        with self._lock:
            if vector_id in self._key_to_id:
                self._remove_locked(vector_id)
            int_id = self._next_id
            self._next_id += 1
            self.index.add_with_ids(embedding, np.array([int_id], dtype=np.int64))
            self._id_to_key[int_id] = vector_id
            self._key_to_id[vector_id] = int_id
            self._persist()

    def remove(self, vector_id: str) -> bool:
        with self._lock:
            removed = self._remove_locked(vector_id)
            if removed:
                self._persist()
            return removed

    def _remove_locked(self, vector_id: str) -> bool:
        int_id = self._key_to_id.pop(vector_id, None)
        if int_id is None:
            return False
        self._id_to_key.pop(int_id, None)
        self.index.remove_ids(np.array([int_id], dtype=np.int64))
        return True

    def search(self, embedding: np.ndarray, top_k: int = 1):
        embedding = _as_normalized_row(embedding, self.dim)
        with self._lock:
            if self.index.ntotal == 0:
                return []
            scores, ids = self.index.search(embedding, min(top_k, self.index.ntotal))
            results = []
            for score, int_id in zip(scores[0], ids[0]):
                if int_id == -1:
                    continue
                key = self._id_to_key.get(int(int_id))
                if key is not None:
                    results.append({"vector_id": key, "score": float(score)})
            return results

    def count(self) -> int:
        return self.index.ntotal


def _as_normalized_row(embedding, dim: int) -> np.ndarray:
    vec = np.asarray(embedding, dtype=np.float32).reshape(1, -1)
    if vec.shape[1] != dim:
        raise ValueError(f"expected embedding of dim {dim}, got {vec.shape[1]}")
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec


_store_singleton = None


def get_store() -> VectorStore:
    global _store_singleton
    if _store_singleton is None:
        _store_singleton = VectorStore()
    return _store_singleton
