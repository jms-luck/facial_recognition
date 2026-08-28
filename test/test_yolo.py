"""Test YOLO11n object detection pipeline.

Usage:
    conda activate adaface
    cd c:\\Users\\meena\\Desktop\\makethon\\IBVAP
    python -m test.test_yolo <image_or_video_path>
    python -m test.test_yolo webcam
"""
import sys
import os
import time
import threading

import cv2
import numpy as np
from dotenv import load_dotenv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
from backend.detection.yolo import get_detector, Detection
from backend.face.scrfd import get_detector as get_face_detector, crop_person, is_person_crop_worth_checking
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client

MATCH_THRESHOLD = float(os.environ.get("IBVAP_FACE_MATCH_THRESHOLD", "0.35"))
SEARCH_TOP_K = 5
RECOGNITION_INTERVAL = 10  # run recognition every N frames


def test_single_image(image_path: str):
    """Run YOLO on a single image and display results."""
    print(f"\n{'='*60}")
    print(f"YOLO11n Test — Single Image")
    print(f"{'='*60}")

    img = cv2.imread(image_path)
    if img is None:
        print(f"ERROR: Could not load image: {image_path}")
        return
    print(f"Image: {image_path}")
    print(f"Size: {img.shape[1]}x{img.shape[0]}")

    # Load detector
    print("\nLoading YOLO11n...")
    detector = get_detector()
    print(f"Model input size: {detector.input_size}")
    print(f"Providers: {detector.session.get_providers()}")

    # Run inference
    print("\nRunning inference...")
    t0 = time.time()
    detections = detector.infer(img, camera_id="test")
    elapsed = (time.time() - t0) * 1000
    print(f"Inference time: {elapsed:.1f}ms")
    print(f"Detections: {len(detections)}")

    # Print results
    persons = [d for d in detections if d.category == "person"]
    vehicles = [d for d in detections if d.category == "vehicle"]
    print(f"  Persons: {len(persons)}")
    print(f"  Vehicles: {len(vehicles)}")

    for i, det in enumerate(detections):
        x1, y1, x2, y2 = det.bbox
        print(f"  [{i+1}] {det.class_name} ({det.category}) conf={det.confidence:.3f} "
              f"bbox=({x1:.0f},{y1:.0f},{x2:.0f},{y2:.0f})")

    # Draw detections on image
    output = img.copy()
    for det in detections:
        x1, y1, x2, y2 = [int(v) for v in det.bbox]
        color = (0, 255, 0) if det.category == "person" else (255, 165, 0)
        cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
        label = f"{det.class_name} {det.confidence:.2f}"
        cv2.putText(output, label, (x1, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)

    # Save output
    out_path = os.path.join(os.path.dirname(image_path), "yolo_output.jpg")
    cv2.imwrite(out_path, output)
    print(f"\nOutput saved: {out_path}")


def _recognize_worker(person_crop, face, face_detector, encoder, result_holder):
    """Background thread: SCRFD landmarks -> align -> embed -> Qdrant search."""
    try:
        if face.landmarks is None:
            return
        aligned = align_face(person_crop, face.landmarks)
        embedding = encoder.embed(aligned)
        matches = faiss_client.search(embedding, top_k=SEARCH_TOP_K)
        identity = "Unknown"
        score = 0.0
        if matches:
            best = max(matches, key=lambda m: m["score"])
            score = best["score"]
            if score >= MATCH_THRESHOLD:
                identity = best["vector_id"]
        result_holder["identity"] = identity
        result_holder["score"] = score
    except Exception:
        pass


def test_video(video_path: str):
    """Run YOLO on video frames with async face recognition."""
    print(f"\n{'='*60}")
    print(f"YOLO11n + SCRFD + AdaFace Pipeline")
    print(f"{'='*60}")

    cap = cv2.VideoCapture(0 if video_path == "webcam" else video_path)
    if not cap.isOpened():
        print(f"ERROR: Could not open: {video_path}")
        return

    detector = get_detector()
    print(f"YOLO loaded. Input size: {detector.input_size}")

    face_detector = get_face_detector()
    print("SCRFD loaded.")

    encoder = get_encoder()
    print("AdaFace loaded.")
    print(f"Recognition runs every {RECOGNITION_INTERVAL} frames (async).")
    print("Press 'q' to quit.\n")

    frame_count = 0
    total_time = 0

    # Cached recognition results: list of {bbox, identity, score, face_bbox, landmarks}
    cached_identities = []
    recognition_thread = None

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            t0 = time.time()
            detections = detector.infer(frame, camera_id="test")
            elapsed = (time.time() - t0) * 1000

            frame_count += 1
            total_time += elapsed

            persons = [d for d in detections if d.category == "person"]
            vehicles = sum(1 for d in detections if d.category == "vehicle")
            weapons = sum(1 for d in detections if d.category == "weapon")

            # Run recognition only every N frames and when no thread is busy
            run_recognition = (
                frame_count % RECOGNITION_INTERVAL == 0
                and (recognition_thread is None or not recognition_thread.is_alive())
                and len(persons) > 0
            )

            if run_recognition:
                new_identities = []
                threads = []
                for det in persons:
                    if not is_person_crop_worth_checking(det.bbox):
                        continue
                    person_crop = crop_person(frame, det.bbox)
                    if person_crop is None:
                        continue
                    face = face_detector.best_face(person_crop)
                    if face is None:
                        continue
                    x1, y1 = int(det.bbox[0]), int(det.bbox[1])
                    result = {"identity": "Unknown", "score": 0.0}
                    entry = {
                        "person_bbox": det.bbox,
                        "face_bbox": (
                            int(face.bbox[0]) + x1, int(face.bbox[1]) + y1,
                            int(face.bbox[2]) + x1, int(face.bbox[3]) + y1,
                        ),
                        "landmarks": face.landmarks,
                        "person_x1": x1, "person_y1": y1,
                        "result": result,
                    }
                    t = threading.Thread(
                        target=_recognize_worker,
                        args=(person_crop, face, face_detector, encoder, result),
                        daemon=True,
                    )
                    t.start()
                    threads.append(t)
                    new_identities.append(entry)

                # Wait for all threads (Qdrant cloud ~50-100ms)
                for t in threads:
                    t.join(timeout=2.0)
                cached_identities = new_identities

            # Draw YOLO boxes
            for det in detections:
                x1, y1, x2, y2 = [int(v) for v in det.bbox]
                if det.category == "person":
                    color = (0, 255, 0)
                elif det.category == "weapon":
                    color = (0, 0, 255)
                else:
                    color = (255, 165, 0)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                label = f"{det.class_name} {det.confidence:.2f}"
                cv2.putText(frame, label, (x1, y1 - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

            # Draw cached face recognition results
            for entry in cached_identities:
                fx1, fy1, fx2, fy2 = entry["face_bbox"]
                identity = entry["result"]["identity"]
                score = entry["result"]["score"]
                cv2.rectangle(frame, (fx1, fy1), (fx2, fy2), (255, 0, 255), 2)
                if entry["landmarks"] is not None:
                    px1, py1 = entry["person_x1"], entry["person_y1"]
                    for pt in entry["landmarks"]:
                        cv2.circle(frame, (int(pt[0]) + px1, int(pt[1]) + py1), 2, (0, 0, 255), -1)
                id_color = (0, 255, 0) if identity != "Unknown" else (0, 0, 255)
                cv2.putText(frame, f"{identity} ({score:.2f})", (fx1, fy2 + 16),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, id_color, 2)

            # FPS overlay
            fps = 1000.0 / elapsed if elapsed > 0 else 0
            cv2.putText(frame, f"FPS: {fps:.1f} | P={len(persons)} V={vehicles} W={weapons}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

            cv2.imshow("YOLO11n Detection", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

            if frame_count >= 100 and video_path != "webcam":
                break

    except KeyboardInterrupt:
        pass

    cap.release()
    cv2.destroyAllWindows()
    avg_ms = total_time / max(frame_count, 1)
    print(f"\n\nResults:")
    print(f"  Frames: {frame_count}")
    print(f"  Avg YOLO inference: {avg_ms:.1f}ms")
    print(f"  Avg FPS: {1000/max(avg_ms,1):.1f}")


def test_benchmark():
    """Benchmark YOLO on synthetic frames."""
    print(f"\n{'='*60}")
    print(f"YOLO11n Benchmark — 50 frames")
    print(f"{'='*60}")

    detector = get_detector()
    print(f"Model input: {detector.input_size}")

    # Warmup
    dummy = np.random.randint(0, 255, (720, 1280, 3), dtype=np.uint8)
    detector.infer(dummy, camera_id="bench")
    print("Warmup done.\n")

    # Benchmark
    times = []
    for i in range(50):
        frame = np.random.randint(0, 255, (720, 1280, 3), dtype=np.uint8)
        t0 = time.time()
        detector.infer(frame, camera_id="bench")
        times.append((time.time() - t0) * 1000)

    times = np.array(times)
    print(f"  Min:    {times.min():.1f}ms")
    print(f"  Max:    {times.max():.1f}ms")
    print(f"  Mean:   {times.mean():.1f}ms")
    print(f"  Median: {np.median(times):.1f}ms")
    print(f"  Std:    {times.std():.1f}ms")
    print(f"  FPS:    {1000/times.mean():.1f}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        path = sys.argv[1]
        if path == "bench":
            test_benchmark()
        elif path == "webcam":
            test_video("webcam")
        elif path.endswith(('.mp4', '.avi', '.mkv', '.mov')):
            test_video(path)
        else:
            test_single_image(path)
    else:
        print("YOLO11n Test Script")
        print("=" * 60)
        print("\nUsage:")
        print("  python -m test.test_yolo <image.jpg>      # Test single image")
        print("  python -m test.test_yolo <video.mp4>      # Test video")
        print("  python -m test.test_yolo webcam            # Test webcam")
        print("  python -m test.test_yolo bench             # Benchmark (50 frames)")
        print("\nRunning benchmark...")
        test_benchmark()
