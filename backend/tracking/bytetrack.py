"""Step 12 — ByteTrack.

Assigns and maintains stable tracking IDs (P-001, P-002, ... / V-001, V-002,
...) across frames from raw per-frame YOLO detections (Step 11), using the
ByteTrack two-stage association: match high-confidence detections first,
then recover otherwise-unmatched tracks using low-confidence detections
(instead of discarding them, as most trackers do) so brief occlusion or a
dip in detector confidence doesn't fragment a track's identity.
"""
import time
from typing import List, Optional

import numpy as np
from scipy.optimize import linear_sum_assignment

from backend.tracking.kalman_filter import KalmanFilter

NEW, TRACKED, LOST, REMOVED = "new", "tracked", "lost", "removed"


def tlwh_to_xyah(tlwh: np.ndarray) -> np.ndarray:
    """[x1, y1, w, h] -> [cx, cy, aspect_ratio, h]"""
    ret = tlwh.copy().astype(float)
    ret[:2] += ret[2:] / 2
    ret[2] /= ret[3]
    return ret


def xyah_to_tlwh(xyah: np.ndarray) -> np.ndarray:
    ret = xyah.copy().astype(float)
    ret[2] *= ret[3]
    ret[:2] -= ret[2:] / 2
    return ret


def iou_batch(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """boxes are [x1, y1, x2, y2]. Returns an (len(a), len(b)) IoU matrix."""
    if len(boxes_a) == 0 or len(boxes_b) == 0:
        return np.zeros((len(boxes_a), len(boxes_b)))

    a = boxes_a[:, None, :]
    b = boxes_b[None, :, :]

    inter_x1 = np.maximum(a[..., 0], b[..., 0])
    inter_y1 = np.maximum(a[..., 1], b[..., 1])
    inter_x2 = np.minimum(a[..., 2], b[..., 2])
    inter_y2 = np.minimum(a[..., 3], b[..., 3])

    inter_w = np.clip(inter_x2 - inter_x1, 0, None)
    inter_h = np.clip(inter_y2 - inter_y1, 0, None)
    inter_area = inter_w * inter_h

    area_a = (a[..., 2] - a[..., 0]) * (a[..., 3] - a[..., 1])
    area_b = (b[..., 2] - b[..., 0]) * (b[..., 3] - b[..., 1])
    union = area_a + area_b - inter_area

    return np.where(union > 0, inter_area / union, 0.0)


class _IdCounter:
    """Separate incrementing counters per category, formatted P-001 / V-001."""

    def __init__(self):
        self._counts = {"person": 0, "vehicle": 0}

    def next_id(self, category: str) -> str:
        self._counts[category] = self._counts.get(category, 0) + 1
        prefix = "P" if category == "person" else "V"
        return f"{prefix}-{self._counts[category]:03d}"


class STrack:
    kf = KalmanFilter()

    def __init__(self, bbox_xyxy, score, category, camera_id, id_counter: _IdCounter):
        tlwh = np.array([bbox_xyxy[0], bbox_xyxy[1], bbox_xyxy[2] - bbox_xyxy[0], bbox_xyxy[3] - bbox_xyxy[1]])
        self.mean, self.covariance = self.kf.initiate(tlwh_to_xyah(tlwh))
        self.score = score
        self.category = category
        self.camera_id = camera_id
        self.track_id = id_counter.next_id(category)

        self.state = NEW
        self.frames_tracked = 1
        self.time_since_update = 0
        now = time.time()
        self.entry_time = now  # Step 13: when this person/vehicle first appeared
        self.exit_time = None  # Step 13: set once the track is finally removed
        self.start_time = now
        self.direction = None  # filled in by Step 17 direction analysis
        self.direction_violation = False
        self.identity = None  # filled in by Step 22 live face recognition: person_id or "unknown"
        self.identity_score = 0.0
        self.plate_number = None  # filled in by Step 23 ANPR (vehicle tracks only)
        self.plate_confidence = 0.0
        self.trajectory = [self._point(now)]  # [(timestamp, cx, cy), ...]

    def _point(self, ts):
        tlwh = self.tlwh
        return (ts, tlwh[0] + tlwh[2] / 2, tlwh[1] + tlwh[3] / 2)

    @property
    def tlwh(self) -> np.ndarray:
        return xyah_to_tlwh(self.mean[:4])

    @property
    def xyxy(self) -> np.ndarray:
        t = self.tlwh
        return np.array([t[0], t[1], t[0] + t[2], t[1] + t[3]])

    def predict(self):
        self.mean, self.covariance = self.kf.predict(self.mean, self.covariance)
        self.time_since_update += 1

    def update(self, bbox_xyxy, score):
        tlwh = np.array([bbox_xyxy[0], bbox_xyxy[1], bbox_xyxy[2] - bbox_xyxy[0], bbox_xyxy[3] - bbox_xyxy[1]])
        self.mean, self.covariance = self.kf.update(self.mean, self.covariance, tlwh_to_xyah(tlwh))
        self.score = score
        self.state = TRACKED
        self.frames_tracked += 1
        self.time_since_update = 0

        now = time.time()
        self.trajectory.append(self._point(now))
        if len(self.trajectory) > 600:  # ~cap history so long-lived tracks don't grow unbounded
            self.trajectory = self.trajectory[-600:]

    def mark_lost(self):
        self.state = LOST

    def mark_removed(self):
        self.state = REMOVED
        if self.exit_time is None:
            self.exit_time = time.time()

    @property
    def duration_sec(self) -> float:
        return (self.exit_time or time.time()) - self.entry_time

    @property
    def position(self):
        t = self.tlwh
        return (t[0] + t[2] / 2, t[1] + t[3] / 2)

    def to_dict(self) -> dict:
        return {
            "tracking_id": self.track_id,
            "camera_id": self.camera_id,
            "category": self.category,
            "score": round(float(self.score), 3),
            "position": tuple(round(v, 1) for v in self.position),
            "bounding_box": tuple(round(v, 1) for v in self.xyxy),
            "trajectory": [(round(ts, 3), round(x, 1), round(y, 1)) for ts, x, y in self.trajectory],
            "direction": self.direction,
            "direction_violation": self.direction_violation,
            "identity": self.identity,
            "identity_score": round(float(self.identity_score), 3),
            "plate_number": self.plate_number,
            "plate_confidence": round(float(self.plate_confidence), 3),
            "duration_sec": round(self.duration_sec, 2),
            "entry_time": self.entry_time,
            "exit_time": self.exit_time,
            "state": self.state,
        }


class BYTETracker:
    """One instance per camera."""

    def __init__(self, track_thresh=0.5, low_thresh=0.1, match_thresh=0.8, low_match_thresh=0.5, max_time_lost=30):
        self.track_thresh = track_thresh
        self.low_thresh = low_thresh
        self.match_thresh = match_thresh
        self.low_match_thresh = low_match_thresh
        self.max_time_lost = max_time_lost  # frames a track may stay Lost before removal

        self.tracked: List[STrack] = []
        self.lost: List[STrack] = []
        self.removed: List[STrack] = []
        self._id_counter = _IdCounter()

    def update(self, detections: list, camera_id: str) -> List[STrack]:
        """detections: list of backend.detection.yolo.Detection for one frame
        of one camera. Returns the currently-tracked (visible this frame)
        STracks."""
        active_pool = self.tracked + self.lost
        for t in active_pool:
            t.predict()

        high = [d for d in detections if d.confidence >= self.track_thresh]
        low = [d for d in detections if self.low_thresh <= d.confidence < self.track_thresh]

        # --- Stage 1: match active tracks against high-confidence detections ---
        matched_a, unmatched_tracks_a, unmatched_high = self._associate(active_pool, high, self.match_thresh)
        for t_idx, d_idx in matched_a:
            active_pool[t_idx].update(high[d_idx].bbox, high[d_idx].confidence)

        # --- Stage 2: recover still-unmatched tracks using low-confidence detections ---
        remaining_tracks = [active_pool[i] for i in unmatched_tracks_a]
        matched_b, unmatched_tracks_b, _unmatched_low = self._associate(remaining_tracks, low, self.low_match_thresh)
        for t_idx, d_idx in matched_b:
            remaining_tracks[t_idx].update(low[d_idx].bbox, low[d_idx].confidence)

        # Anything still unmatched after both stages goes (or stays) Lost.
        for i in unmatched_tracks_b:
            remaining_tracks[i].mark_lost()

        # --- New tracks from unmatched high-confidence detections ---
        new_tracks = []
        for d_idx in unmatched_high:
            d = high[d_idx]
            new_track = STrack(d.bbox, d.confidence, d.category, camera_id, self._id_counter)
            new_track.state = TRACKED
            new_tracks.append(new_track)

        # --- Finalize: partition the pool by post-update state exactly once ---
        lost_now = [t for t in active_pool if t.state == LOST]
        for t in lost_now:
            if t.time_since_update > self.max_time_lost:
                t.mark_removed()

        self.tracked = [t for t in active_pool if t.state == TRACKED] + new_tracks
        self.lost = [t for t in lost_now if t.state == LOST]
        self.removed = [t for t in lost_now if t.state == REMOVED]

        return list(self.tracked)

    def _associate(self, tracks: List[STrack], dets: list, thresh: float):
        """Hungarian-match tracks against detections by IoU. Returns
        (matches[(track_idx, det_idx)], unmatched_track_idxs, unmatched_det_idxs)."""
        if not tracks or not dets:
            return [], list(range(len(tracks))), list(range(len(dets)))

        track_boxes = np.array([t.xyxy for t in tracks])
        det_boxes = np.array([d.bbox for d in dets])
        iou_matrix = iou_batch(track_boxes, det_boxes)
        cost_matrix = 1 - iou_matrix

        row_idx, col_idx = linear_sum_assignment(cost_matrix)

        matches, unmatched_tracks, unmatched_dets = [], set(range(len(tracks))), set(range(len(dets)))
        for r, c in zip(row_idx, col_idx):
            if cost_matrix[r, c] <= thresh:  # cost = 1 - IoU, so this means IoU >= 1 - thresh
                matches.append((r, c))
                unmatched_tracks.discard(r)
                unmatched_dets.discard(c)

        return matches, sorted(unmatched_tracks), sorted(unmatched_dets)


_trackers_by_camera = {}


def get_tracker(camera_id: str) -> BYTETracker:
    if camera_id not in _trackers_by_camera:
        _trackers_by_camera[camera_id] = BYTETracker()
    return _trackers_by_camera[camera_id]
