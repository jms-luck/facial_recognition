"""Step 38/39 — System Monitoring + Adaptive Queue Monitoring."""
import psutil
from fastapi import APIRouter

from backend.camera.manager import manager as camera_manager
from backend.detection.pipeline import manager as detection_manager
from backend.queue.frame_queue import registry as queue_registry
from backend.queue.scheduler import scheduler
from backend.tracking.registry import registry as track_registry

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/status")
def system_status():
    queue_stats = queue_registry.all_stats()
    det_workers = detection_manager.all_workers()
    cam_workers = camera_manager.all_workers()

    ai_fps_values = [w.frames_processed for w in det_workers]  # cumulative, used only as an "active" signal
    latencies = [w.last_infer_ms for w in det_workers if w.last_infer_ms > 0]
    total_dropped = sum(q["dropped"] for q in queue_stats)
    total_depth = sum(q["depth"] for q in queue_stats)

    return {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "ram_percent": psutil.virtual_memory().percent,
        "active_cameras": sum(1 for w in cam_workers if w.connected),
        "total_cameras": len(cam_workers),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0,
        "queue_total_depth": total_depth,
        "queue_total_dropped": total_dropped,
    }


@router.get("/queue-status")
def queue_status():
    rows = []
    for q in queue_registry.all_stats():
        camera_id = q["camera_id"]
        snap = scheduler.snapshot(camera_id) or {}
        rows.append(
            {
                "camera_id": camera_id,
                "queue_depth": q["depth"],
                "queue_max": q["max_size"],
                "dropped": q["dropped"],
                "target_fps": snap.get("target_fps"),
                "priority": snap.get("priority"),
            }
        )
    return rows


@router.get("/aira")
def aira_status():
    """AIRA priority allocation — current FPS and analytics level per camera."""
    snapshots = scheduler.all_snapshots()
    summary = {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0}
    for s in snapshots:
        if s:
            summary[s["priority"]] = summary.get(s["priority"], 0) + 1

    return {
        "cameras": snapshots,
        "summary": summary,
        "total_cameras": len(snapshots),
        "levels": [
            {"priority": "LOW", "fps_range": "2-3", "analytics": "Lightweight detection", "count": summary["LOW"]},
            {"priority": "MEDIUM", "fps_range": "5-8", "analytics": "Detection + tracking", "count": summary["MEDIUM"]},
            {"priority": "HIGH", "fps_range": "10-15", "analytics": "Tracking + behavior analysis", "count": summary["HIGH"]},
            {"priority": "CRITICAL", "fps_range": "15-20", "analytics": "Full analytics + evidence + alert", "count": summary["CRITICAL"]},
        ],
    }


@router.get("/cameras")
def camera_live_status():
    """Per-camera live snapshot for Step 36's All Cameras grid: status,
    people/vehicle counts, FPS, CPU-scheduler priority."""
    rows = []
    for cam_worker in camera_manager.all_workers():
        camera_id = cam_worker.camera_id
        det_worker = detection_manager.get_worker(camera_id)
        counts = track_registry.counts(camera_id)
        snap = scheduler.snapshot(camera_id) or {}
        rows.append(
            {
                "camera_id": camera_id,
                "connected": cam_worker.connected,
                "achieved_fps": cam_worker.health()["achieved_fps"],
                "frames_processed": det_worker.frames_processed if det_worker else 0,
                "last_infer_ms": det_worker.last_infer_ms if det_worker else 0,
                "people_count": counts["person"],
                "vehicle_count": counts["vehicle"],
                "animal_count": counts["animal"],
                "priority": snap.get("priority"),
                "target_fps": snap.get("target_fps"),
            }
        )
    return rows
