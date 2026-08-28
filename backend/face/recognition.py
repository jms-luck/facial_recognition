"""Step 22 — Live Face Recognition.

Person -> SCRFD -> AdaFace -> Live Embedding -> FAISS Similarity Search ->
Best Match -> Authorized Person / Unknown Person.

Multi-view registration means a person can own several FAISS vectors (one
per registered photo — see backend/api/personnel.py), so a raw FAISS hit's
vector_id no longer *is* the person_id; it has to be resolved via the
PersonFace table, and since several of a person's own views can legitimately
appear among the top matches, the best score *per person* is what actually
decides the match — not just the single best raw hit.

Recognition results are cached against the tracking ID (Step 19) so a track
is only run through the expensive SCRFD+AdaFace path a bounded number of
times, not every frame.

MATCH_THRESHOLD is a starting point based on typical cosine-similarity
operating points for ArcFace/AdaFace-style embeddings, not a value measured
against this deployment's own enrolled population + camera conditions. The
README explicitly calls for "a threshold validated for your selected
AdaFace model/data" — treat this constant as a placeholder to replace after
running a real ROC sweep (should-match vs should-not-match pairs from your
actual cameras) once enrolled personnel exist to test against.
"""
import logging
import os
import threading
import time
from typing import Optional

from backend.face.scrfd import get_detector as get_scrfd, crop_person, is_person_crop_worth_checking
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client

logger = logging.getLogger("ibvap.face.recognition")

MATCH_THRESHOLD = float(os.environ.get("IBVAP_FACE_MATCH_THRESHOLD", "0.35"))
RECHECK_INTERVAL_SEC = float(os.environ.get("IBVAP_FACE_RECHECK_SEC", "5.0"))
SEARCH_TOP_K = 5


_vector_owner_cache: dict = {}
_vector_owner_lock = threading.Lock()


def invalidate_vector_owner_cache():
    """Call whenever PersonFace rows change (register/add/delete a view) so
    stale vector_id -> person_id mappings don't linger."""
    with _vector_owner_lock:
        _vector_owner_cache.clear()


def _resolve_person_id(vector_id: str) -> Optional[str]:
    with _vector_owner_lock:
        if vector_id in _vector_owner_cache:
            return _vector_owner_cache[vector_id]

    from backend.database.database import SessionLocal
    from backend.database.models import PersonFace

    db = SessionLocal()
    try:
        face = db.query(PersonFace).filter(PersonFace.faiss_vector_id == vector_id).first()
        person_id = face.person_id if face else None
    finally:
        db.close()

    with _vector_owner_lock:
        _vector_owner_cache[vector_id] = person_id
    return person_id


def _best_match_per_person(matches: list) -> Optional[dict]:
    """matches: FAISS results (possibly spanning several of one person's own
    views, or several different people). Returns {person_id, score} for the
    highest-scoring person, or None if no match resolved to a known person."""
    best_by_person: dict = {}
    for m in matches:
        person_id = _resolve_person_id(m["vector_id"])
        if person_id is None:
            continue
        if person_id not in best_by_person or m["score"] > best_by_person[person_id]:
            best_by_person[person_id] = m["score"]

    if not best_by_person:
        return None
    person_id, score = max(best_by_person.items(), key=lambda kv: kv[1])
    return {"person_id": person_id, "score": score}


MAX_CONCURRENT_RECOGNITIONS = int(os.environ.get("IBVAP_FACE_MAX_CONCURRENT", "2"))


class FaceRecognitionMonitor:
    """One instance per camera. Runs recognition in background threads
    so the detection pipeline is never blocked by SCRFD/AdaFace/Qdrant latency."""

    def __init__(self, camera_id: str):
        self.camera_id = camera_id
        self._cache = {}  # track_id -> {identity, name, score, resolved, checked_at}
        self._lock = threading.Lock()
        self._pending = set()  # track_ids currently being recognized
        self._semaphore = threading.Semaphore(MAX_CONCURRENT_RECOGNITIONS)

    def check(self, frame, tracks: list):
        for track in tracks:
            if track.category != "person":
                continue
            self._maybe_recognize(frame, track)

    def _maybe_recognize(self, frame, track):
        with self._lock:
            entry = self._cache.get(track.track_id)
            if entry and (entry["resolved"] or time.time() - entry["checked_at"] < RECHECK_INTERVAL_SEC):
                return
            if track.track_id in self._pending:
                return

        if not is_person_crop_worth_checking(track.xyxy):
            return
        crop = crop_person(frame, track.xyxy)
        if crop is None:
            return

        # Mark as pending and offload to background thread
        with self._lock:
            self._pending.add(track.track_id)

        threading.Thread(
            target=self._recognize_async,
            args=(crop, track.track_id),
            daemon=True,
        ).start()

    def _recognize_async(self, crop, track_id):
        """Runs in background thread: SCRFD -> align -> AdaFace -> Qdrant."""
        self._semaphore.acquire()
        try:
            face = get_scrfd().best_face(crop)
            result = {"identity": None, "name": None, "score": 0.0, "resolved": False, "checked_at": time.time()}

            if face is not None and face.landmarks is not None:
                aligned = align_face(crop, face.landmarks)
                embedding = get_encoder().embed(aligned)
                matches = faiss_client.search(embedding, top_k=SEARCH_TOP_K)

                best = _best_match_per_person(matches) if matches else None
                if best and best["score"] >= MATCH_THRESHOLD:
                    result["identity"] = best["person_id"]
                    result["score"] = best["score"]
                    result["resolved"] = True
                else:
                    result["identity"] = "unknown"
                    result["score"] = best["score"] if best else 0.0

            with self._lock:
                self._cache[track_id] = result
                self._pending.discard(track_id)
        except Exception as e:
            logger.error("Recognition failed for track %s: %s", track_id, e)
            with self._lock:
                self._pending.discard(track_id)
        finally:
            self._semaphore.release()

    def identity_for(self, track_id: str) -> Optional[dict]:
        with self._lock:
            return dict(self._cache[track_id]) if track_id in self._cache else None

    def forget(self, track_id: str):
        with self._lock:
            self._cache.pop(track_id, None)


_monitors = {}
_monitors_lock = threading.Lock()


def get_monitor(camera_id: str) -> FaceRecognitionMonitor:
    with _monitors_lock:
        if camera_id not in _monitors:
            _monitors[camera_id] = FaceRecognitionMonitor(camera_id)
        return _monitors[camera_id]
