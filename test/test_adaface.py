"""Test AdaFace face recognition: detection + alignment + encoding + vector search.

Usage:
    conda activate adaface
    cd c:\\Users\\meena\\Desktop\\makethon\\IBVAP
    python -m test.test_adaface <image_path>
    python -m test.test_adaface compare <img1.jpg> <img2.jpg>
    python -m test.test_adaface register <image.jpg> <person_name>
"""
import sys
import os
import time
import uuid

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from backend.face.scrfd import get_detector as get_scrfd
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client


def extract_embedding(image_path: str):
    """Full pipeline: load image -> detect face -> align -> encode -> return embedding."""
    img = cv2.imread(image_path)
    if img is None:
        print(f"  ERROR: Could not load: {image_path}")
        return None, None

    scrfd = get_scrfd()
    face = scrfd.best_face(img)
    if face is None:
        print(f"  ERROR: No face detected in: {image_path}")
        return None, None

    if face.landmarks is None:
        print(f"  ERROR: No landmarks found")
        return None, None

    aligned = align_face(img, face.landmarks)
    encoder = get_encoder()
    embedding = encoder.embed(aligned)
    return embedding, face


def test_single_image(image_path: str):
    """Run full AdaFace pipeline on one image."""
    print(f"\n{'='*60}")
    print(f"AdaFace Test — Full Pipeline")
    print(f"{'='*60}")
    print(f"Image: {image_path}")

    img = cv2.imread(image_path)
    if img is None:
        print(f"ERROR: Could not load image")
        return
    print(f"Size: {img.shape[1]}x{img.shape[0]}")

    # Step 1: SCRFD
    print("\n[1] SCRFD Face Detection...")
    scrfd = get_scrfd()
    t0 = time.time()
    face = scrfd.best_face(img)
    t1 = time.time()
    print(f"    Time: {(t1-t0)*1000:.1f}ms")

    if face is None:
        print("    No face detected!")
        return
    print(f"    Score: {face.score:.4f}")
    print(f"    Bbox: ({face.bbox[0]:.0f}, {face.bbox[1]:.0f}, {face.bbox[2]:.0f}, {face.bbox[3]:.0f})")

    # Step 2: Alignment
    print("\n[2] Face Alignment...")
    if face.landmarks is None:
        print("    ERROR: No landmarks")
        return
    aligned = align_face(img, face.landmarks)
    print(f"    Aligned shape: {aligned.shape}")

    # Step 3: AdaFace encoding
    print("\n[3] AdaFace Encoding...")
    encoder = get_encoder()
    t0 = time.time()
    embedding = encoder.embed(aligned)
    t1 = time.time()
    print(f"    Time: {(t1-t0)*1000:.1f}ms")
    print(f"    Embedding: {embedding.shape} (dim={embedding.shape[0]})")
    print(f"    L2 norm: {np.linalg.norm(embedding):.4f}")
    print(f"    Values[0:5]: [{', '.join(f'{v:.4f}' for v in embedding[:5])}]")

    # Step 4: Search
    print("\n[4] Qdrant Search (top 3)...")
    t0 = time.time()
    matches = faiss_client.search(embedding, top_k=3)
    t1 = time.time()
    print(f"    Time: {(t1-t0)*1000:.1f}ms")

    if matches is None:
        print("    ERROR: Search failed (check Qdrant connection)")
    elif len(matches) == 0:
        print("    No matches found (empty database)")
    else:
        for i, m in enumerate(matches):
            status = "MATCH" if m['score'] >= 0.35 else "below threshold"
            print(f"    [{i+1}] id={m['vector_id'][:20]}... score={m['score']:.4f} ({status})")

    print(f"\n{'='*60}")


def test_compare(img1_path: str, img2_path: str):
    """Compare two face images and show cosine similarity."""
    print(f"\n{'='*60}")
    print(f"AdaFace — Face Comparison")
    print(f"{'='*60}")
    print(f"Image 1: {img1_path}")
    print(f"Image 2: {img2_path}")

    print("\nExtracting embedding 1...")
    emb1, face1 = extract_embedding(img1_path)
    if emb1 is None:
        return

    print("Extracting embedding 2...")
    emb2, face2 = extract_embedding(img2_path)
    if emb2 is None:
        return

    # Cosine similarity
    cos_sim = float(np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2)))

    print(f"\n{'─'*40}")
    print(f"  Face 1 score: {face1.score:.4f}")
    print(f"  Face 2 score: {face2.score:.4f}")
    print(f"  Cosine similarity: {cos_sim:.4f}")
    print(f"  Match threshold: 0.35")
    print(f"  Verdict: {'SAME PERSON' if cos_sim >= 0.35 else 'DIFFERENT PERSONS'}")
    print(f"{'─'*40}")

    if cos_sim >= 0.35:
        print(f"  Confidence: {'HIGH' if cos_sim >= 0.5 else 'MEDIUM' if cos_sim >= 0.4 else 'LOW'}")


def test_register(image_path: str, person_name: str):
    """Register a face into Qdrant (test vector store)."""
    print(f"\n{'='*60}")
    print(f"AdaFace — Register Face")
    print(f"{'='*60}")
    print(f"Image: {image_path}")
    print(f"Name: {person_name}")

    emb, face = extract_embedding(image_path)
    if emb is None:
        return

    vector_id = f"test-{person_name}-{uuid.uuid4().hex[:8]}"
    print(f"\nFace detected (score={face.score:.4f})")
    print(f"Vector ID: {vector_id}")
    print(f"Embedding dim: {emb.shape[0]}")

    print("\nStoring in Qdrant...")
    success = faiss_client.add_vector(vector_id, emb)
    if success:
        print(f"  SUCCESS: Vector stored as '{vector_id}'")
        print(f"\n  Now run: python -m test.test_adaface <another_photo.jpg>")
        print(f"  to see if it matches this registered face.")
    else:
        print("  FAILED: Could not store vector (check Qdrant connection)")


def test_benchmark():
    """Benchmark the full pipeline."""
    print(f"\n{'='*60}")
    print(f"AdaFace Benchmark — Encoding Speed")
    print(f"{'='*60}")

    encoder = get_encoder()

    # Warmup
    dummy = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    encoder.embed(dummy)
    print("Warmup done.\n")

    times = []
    for i in range(30):
        face = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
        t0 = time.time()
        encoder.embed(face)
        times.append((time.time() - t0) * 1000)

    times = np.array(times)
    print(f"  AdaFace encoding (30 runs):")
    print(f"    Min:    {times.min():.1f}ms")
    print(f"    Max:    {times.max():.1f}ms")
    print(f"    Mean:   {times.mean():.1f}ms")
    print(f"    Median: {np.median(times):.1f}ms")
    print(f"    FPS:    {1000/times.mean():.1f}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("AdaFace Face Recognition Test")
        print("=" * 60)
        print("\nUsage:")
        print("  python -m test.test_adaface <image.jpg>                     # Full pipeline")
        print("  python -m test.test_adaface compare <img1.jpg> <img2.jpg>   # Compare two faces")
        print("  python -m test.test_adaface register <img.jpg> <name>       # Register face")
        print("  python -m test.test_adaface bench                           # Benchmark")
        print("\nRunning benchmark...")
        test_benchmark()
    elif sys.argv[1] == "compare" and len(sys.argv) >= 4:
        test_compare(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "register" and len(sys.argv) >= 4:
        test_register(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "bench":
        test_benchmark()
    else:
        test_single_image(sys.argv[1])
