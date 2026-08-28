"""Step 31 — Evidence Capture.

For every verified event: Snapshot -> Short Video Clip -> Trajectory ->
Verification Report, stored under storage/evidence/{event_id}/.
"""
import dataclasses
import json
import logging
import os

import cv2

from backend.camera.manager import manager as camera_manager
from backend.tracking.bytetrack import get_tracker

logger = logging.getLogger("ibvap.events.evidence")

IBVAP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EVIDENCE_ROOT = os.path.join(IBVAP_ROOT, "storage", "evidence")


def capture(event_id: str, camera_id: str, tracking_id: str, verification_report) -> dict:
    event_dir = os.path.join(EVIDENCE_ROOT, event_id)
    os.makedirs(event_dir, exist_ok=True)

    paths = {"snapshot_path": None, "clip_path": None, "trajectory_path": None, "verification_report_path": None}

    worker = camera_manager.get_worker(camera_id)
    if worker:
        snapshot = worker.get_latest_frame()
        if snapshot is not None:
            snapshot_path = os.path.join(event_dir, "snapshot.jpg")
            cv2.imwrite(snapshot_path, snapshot)
            paths["snapshot_path"] = snapshot_path

        clip_frames = worker.get_clip_frames()
        if clip_frames:
            clip_path = os.path.join(event_dir, "event_clip.mp4")
            _write_clip(clip_path, clip_frames)
            paths["clip_path"] = clip_path

    track = _find_track(camera_id, tracking_id)
    trajectory_path = os.path.join(event_dir, "trajectory.json")
    with open(trajectory_path, "w") as f:
        json.dump(
            {
                "camera_id": camera_id,
                "tracking_id": tracking_id,
                "points": track.trajectory if track else [],
            },
            f,
            default=str,
        )
    paths["trajectory_path"] = trajectory_path

    verification_path = os.path.join(event_dir, "verification.json")
    with open(verification_path, "w") as f:
        json.dump(dataclasses.asdict(verification_report), f, default=str)
    paths["verification_report_path"] = verification_path

    # Auto-seal evidence into the blockchain
    try:
        from backend.blockchain.chain import get_blockchain
        bc = get_blockchain()
        already_sealed = any(b["event_id"] == event_id for b in bc.chain)
        if not already_sealed:
            report = dataclasses.asdict(verification_report)
            severity = report.get("severity", "LOW")
            event_type = report.get("event_type", "unknown")
            bc.add_evidence_block(
                event_id=event_id,
                camera_id=camera_id,
                event_type=event_type,
                severity=severity,
                evidence_dir=event_dir,
            )
            logger.info("Sealed evidence for %s into blockchain", event_id)
    except Exception as e:
        logger.warning("Blockchain seal failed for %s: %s", event_id, e)

    logger.info("Captured evidence for %s in %s", event_id, event_dir)
    return paths


def _find_track(camera_id: str, tracking_id: str):
    tracker = get_tracker(camera_id)
    for t in tracker.tracked + tracker.lost:
        if t.track_id == tracking_id:
            return t
    return None


def _write_clip(path: str, frames_with_ts: list):
    if not frames_with_ts:
        return
    _, first_frame = frames_with_ts[0]
    h, w = first_frame.shape[:2]

    timestamps = [ts for ts, _ in frames_with_ts]
    span = timestamps[-1] - timestamps[0]
    fps = max(1.0, len(frames_with_ts) / span) if span > 0 else 8.0

    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    try:
        for _, frame in frames_with_ts:
            if frame is not None and frame.shape[:2] == (h, w):
                writer.write(frame)
    finally:
        writer.release()
