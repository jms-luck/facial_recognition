"""Test SCRFD face detection pipeline.

Usage:
    conda activate adaface
    cd c:\\Users\\meena\\Desktop\\makethon\\IBVAP
    python -m test.test_scrfd <image_path>
    python -m test.test_scrfd webcam
"""
import sys
import os
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.face.scrfd import get_detector, crop_person, is_person_crop_worth_checking


def test_single_image(image_path: str):
    """Detect faces in a single image."""
    print(f"\n{'='*60}")
    print(f"SCRFD Face Detection Test — Single Image")
    print(f"{'='*60}")

    img = cv2.imread(image_path)
    if img is None:
        print(f"ERROR: Could not load image: {image_path}")
        return
    print(f"Image: {image_path}")
    print(f"Size: {img.shape[1]}x{img.shape[0]}")

    # Load SCRFD
    print("\nLoading SCRFD...")
    detector = get_detector()
    print("SCRFD loaded.")

    # Detect faces
    print("\nDetecting faces...")
    t0 = time.time()
    face = detector.best_face(img)
    elapsed = (time.time() - t0) * 1000
    print(f"Detection time: {elapsed:.1f}ms")

    if face is None:
        print("No face detected!")
        return

    print(f"\nBest face:")
    print(f"  Score: {face.score:.4f}")
    print(f"  Bbox: {face.bbox}")
    if face.landmarks is not None:
        print(f"  Landmarks shape: {face.landmarks.shape}")
        print(f"  Landmarks (5 points):")
        landmark_names = ["Left Eye", "Right Eye", "Nose", "Left Mouth", "Right Mouth"]
        for i, (name, pt) in enumerate(zip(landmark_names, face.landmarks)):
            print(f"    {name}: ({pt[0]:.1f}, {pt[1]:.1f})")

    # Draw on image
    output = img.copy()
    x1, y1, x2, y2 = [int(v) for v in face.bbox]
    cv2.rectangle(output, (x1, y1), (x2, y2), (0, 255, 0), 2)
    cv2.putText(output, f"score={face.score:.3f}", (x1, y1 - 10),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

    if face.landmarks is not None:
        for pt in face.landmarks:
            cv2.circle(output, (int(pt[0]), int(pt[1])), 3, (0, 0, 255), -1)

    out_path = os.path.join(os.path.dirname(image_path), "scrfd_output.jpg")
    cv2.imwrite(out_path, output)
    print(f"\nOutput saved: {out_path}")


def test_all_faces(image_path: str):
    """Detect ALL faces in an image (not just the best one)."""
    print(f"\n{'='*60}")
    print(f"SCRFD — All Faces Detection")
    print(f"{'='*60}")

    img = cv2.imread(image_path)
    if img is None:
        print(f"ERROR: Could not load image: {image_path}")
        return

    detector = get_detector()

    t0 = time.time()
    faces = detector.detect(img)
    elapsed = (time.time() - t0) * 1000

    print(f"Detection time: {elapsed:.1f}ms")
    print(f"Faces found: {len(faces)}")

    output = img.copy()
    for i, face in enumerate(faces):
        x1, y1, x2, y2 = [int(v) for v in face.bbox]
        cv2.rectangle(output, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(output, f"#{i+1} {face.score:.2f}", (x1, y1 - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1)
        print(f"  Face {i+1}: score={face.score:.4f} bbox=({x1},{y1},{x2},{y2})")

    out_path = os.path.join(os.path.dirname(image_path), "scrfd_all_faces.jpg")
    cv2.imwrite(out_path, output)
    print(f"\nOutput saved: {out_path}")


def test_webcam():
    """Real-time face detection from webcam."""
    print(f"\n{'='*60}")
    print(f"SCRFD — Webcam (press 'q' to quit)")
    print(f"{'='*60}")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: Could not open webcam")
        return

    detector = get_detector()
    print("SCRFD loaded. Starting webcam...")

    frame_count = 0
    total_time = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            t0 = time.time()
            face = detector.best_face(frame)
            elapsed = (time.time() - t0) * 1000

            frame_count += 1
            total_time += elapsed

            if face is not None:
                x1, y1, x2, y2 = [int(v) for v in face.bbox]
                cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(frame, f"{face.score:.2f}", (x1, y1 - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                if face.landmarks is not None:
                    for pt in face.landmarks:
                        cv2.circle(frame, (int(pt[0]), int(pt[1])), 2, (0, 0, 255), -1)

            fps = 1000 / elapsed if elapsed > 0 else 0
            cv2.putText(frame, f"SCRFD: {elapsed:.0f}ms | FPS: {fps:.0f}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)

            cv2.imshow("SCRFD Face Detection", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    except KeyboardInterrupt:
        pass

    cap.release()
    cv2.destroyAllWindows()
    print(f"\nFrames: {frame_count} | Avg: {total_time/max(frame_count,1):.1f}ms")


def test_benchmark():
    """Benchmark SCRFD on synthetic frames."""
    print(f"\n{'='*60}")
    print(f"SCRFD Benchmark — 30 frames")
    print(f"{'='*60}")

    detector = get_detector()

    # Warmup
    dummy = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    detector.best_face(dummy)
    print("Warmup done.\n")

    times = []
    for i in range(30):
        frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
        t0 = time.time()
        detector.best_face(frame)
        times.append((time.time() - t0) * 1000)

    times = np.array(times)
    print(f"  Min:    {times.min():.1f}ms")
    print(f"  Max:    {times.max():.1f}ms")
    print(f"  Mean:   {times.mean():.1f}ms")
    print(f"  Median: {np.median(times):.1f}ms")
    print(f"  FPS:    {1000/times.mean():.1f}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "webcam":
            test_webcam()
        elif arg == "bench":
            test_benchmark()
        elif arg == "all" and len(sys.argv) > 2:
            test_all_faces(sys.argv[2])
        else:
            test_single_image(arg)
    else:
        print("SCRFD Face Detection Test")
        print("=" * 60)
        print("\nUsage:")
        print("  python -m test.test_scrfd <image.jpg>       # Detect best face")
        print("  python -m test.test_scrfd all <image.jpg>   # Detect all faces")
        print("  python -m test.test_scrfd webcam            # Live webcam")
        print("  python -m test.test_scrfd bench             # Benchmark")
        print("\nRunning benchmark...")
        test_benchmark()
