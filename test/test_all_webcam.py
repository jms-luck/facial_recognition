"""Test all 3 models (YOLO + SCRFD + AdaFace) on a single webcam frame.

Usage:
    conda activate adaface
    cd c:\\Users\\meena\\Desktop\\makethon\\IBVAP
    python -m test.test_all_webcam
"""
import sys
import os
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()


def capture_frame():
    """Capture a single frame from the default laptop camera."""
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: Could not open webcam (index 0)")
        return None

    # Let camera warm up
    for _ in range(5):
        cap.read()

    ret, frame = cap.read()
    cap.release()

    if not ret or frame is None:
        print("ERROR: Could not read frame")
        return None

    return frame


def test_yolo(frame):
    """Run YOLO on the frame."""
    print(f"\n{'-'*60}")
    print(f"[1/3] YOLO11n - Object Detection")
    print(f"{'-'*60}")

    from backend.detection.yolo import get_detector
    detector = get_detector()
    print(f"  Model input: {detector.input_size}")

    t0 = time.time()
    detections = detector.infer(frame, camera_id="webcam_test")
    elapsed = (time.time() - t0) * 1000

    persons = [d for d in detections if d.category == "person"]
    vehicles = [d for d in detections if d.category == "vehicle"]

    print(f"  Inference: {elapsed:.1f}ms")
    print(f"  Total detections: {len(detections)}")
    print(f"    Persons: {len(persons)}")
    print(f"    Vehicles: {len(vehicles)}")

    for i, det in enumerate(detections[:10]):
        x1, y1, x2, y2 = det.bbox
        print(f"    [{i+1}] {det.class_name} conf={det.confidence:.3f} "
              f"bbox=({x1:.0f},{y1:.0f},{x2:.0f},{y2:.0f})")

    return detections


def test_scrfd(frame):
    """Run SCRFD face detection on the frame."""
    print(f"\n{'-'*60}")
    print(f"[2/3] SCRFD - Face Detection")
    print(f"{'-'*60}")

    from backend.face.scrfd import get_detector as get_scrfd
    scrfd = get_scrfd()

    t0 = time.time()
    face = scrfd.best_face(frame)
    elapsed = (time.time() - t0) * 1000

    print(f"  Inference: {elapsed:.1f}ms")

    if face is None:
        print(f"  No face detected!")
        print(f"  (Make sure your face is visible to the camera)")
        return None

    print(f"  Face detected!")
    print(f"    Score: {face.score:.4f}")
    print(f"    Bbox: ({face.bbox[0]:.0f}, {face.bbox[1]:.0f}, {face.bbox[2]:.0f}, {face.bbox[3]:.0f})")
    if face.landmarks is not None:
        print(f"    Landmarks: {face.landmarks.shape[0]} points")

    return face


def test_adaface(frame, face):
    """Run AdaFace encoding on the detected face."""
    print(f"\n{'-'*60}")
    print(f"[3/3] AdaFace IR18 - Face Encoding + Qdrant Search")
    print(f"{'-'*60}")

    if face is None:
        print(f"  SKIPPED: No face detected in step 2")
        return None

    if face.landmarks is None:
        print(f"  SKIPPED: No landmarks for alignment")
        return None

    from backend.face.adaface import get_encoder, align_face
    from backend.face import faiss_client

    # Align
    aligned = align_face(frame, face.landmarks)
    print(f"  Aligned face: {aligned.shape}")

    # Encode
    encoder = get_encoder()
    t0 = time.time()
    embedding = encoder.embed(aligned)
    elapsed = (time.time() - t0) * 1000

    print(f"  Encoding: {elapsed:.1f}ms")
    print(f"  Embedding dim: {embedding.shape[0]}")
    print(f"  L2 norm: {np.linalg.norm(embedding):.4f}")

    # Search Qdrant
    print(f"\n  Searching Qdrant (top 3)...")
    t0 = time.time()
    matches = faiss_client.search(embedding, top_k=3)
    search_time = (time.time() - t0) * 1000
    print(f"  Search time: {search_time:.1f}ms")

    if matches is None:
        print(f"  Qdrant search failed (check connection)")
    elif len(matches) == 0:
        print(f"  No matches (empty database or no similar faces)")
    else:
        for i, m in enumerate(matches):
            status = "MATCH" if m['score'] >= 0.35 else "no match"
            print(f"    [{i+1}] id={m['vector_id'][:24]}... score={m['score']:.4f} ({status})")

    return embedding


def draw_output(frame, detections, face):
    """Draw all results on the frame and save."""
    output = frame.copy()

    # Draw YOLO detections
    if detections:
        for det in detections:
            x1, y1, x2, y2 = [int(v) for v in det.bbox]
            color = (0, 255, 0) if det.category == "person" else (255, 165, 0)
            cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
            cv2.putText(output, f"{det.class_name} {det.confidence:.2f}",
                        (x1, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

    # Draw face detection
    if face is not None:
        x1, y1, x2, y2 = [int(v) for v in face.bbox]
        cv2.rectangle(output, (x1, y1), (x2, y2), (255, 0, 255), 2)
        cv2.putText(output, f"Face {face.score:.2f}", (x1, y1 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 255), 1)
        if face.landmarks is not None:
            for pt in face.landmarks:
                cv2.circle(output, (int(pt[0]), int(pt[1])), 3, (0, 0, 255), -1)

    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "storage")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "test_webcam_all_models.jpg")
    cv2.imwrite(out_path, output)
    print(f"\n  Output image saved: {out_path}")


if __name__ == "__main__":
    print(f"\n{'='*60}")
    print(f"  IBVAP — All Models Test (Laptop Camera)")
    print(f"{'='*60}")

    # Capture
    print("\nCapturing frame from webcam...")
    frame = capture_frame()
    if frame is None:
        sys.exit(1)
    print(f"  Frame captured: {frame.shape[1]}x{frame.shape[0]}")

    # Save raw frame
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "storage")
    os.makedirs(out_dir, exist_ok=True)
    raw_path = os.path.join(out_dir, "test_webcam_raw.jpg")
    cv2.imwrite(raw_path, frame)
    print(f"  Raw frame saved: {raw_path}")

    # Test all 3 models
    detections = test_yolo(frame)
    face = test_scrfd(frame)
    embedding = test_adaface(frame, face)

    # Draw combined output
    draw_output(frame, detections, face)

    # Summary
    print(f"\n{'='*60}")
    print(f"  SUMMARY")
    print(f"{'='*60}")
    print(f"  YOLO:    {'PASS' if detections is not None else 'FAIL'} — {len(detections)} objects detected")
    print(f"  SCRFD:   {'PASS (face found)' if face else 'PASS (no face in frame)'}")
    print(f"  AdaFace: {'PASS' if embedding is not None else 'SKIPPED (no face)'}")
    print(f"{'='*60}\n")
