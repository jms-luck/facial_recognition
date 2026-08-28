"""Test AdaFace face recognition pipeline: SCRFD detection + AdaFace encoding + Qdrant search."""
import sys
import os
import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv()

from backend.face.scrfd import get_detector as get_scrfd
from backend.face.adaface import get_encoder, align_face
from backend.face import faiss_client


def test_with_image(image_path: str):
    """Run full face pipeline on an image file."""
    print(f"\n{'='*60}")
    print(f"Testing: {image_path}")
    print(f"{'='*60}")

    # Load image
    img = cv2.imread(image_path)
    if img is None:
        print(f"ERROR: Could not load image: {image_path}")
        return
    print(f"Image loaded: {img.shape[1]}x{img.shape[0]} ({img.shape[2]} channels)")

    # Step 1: SCRFD face detection
    print("\n[1] SCRFD Face Detection...")
    scrfd = get_scrfd()
    face = scrfd.best_face(img)
    if face is None:
        print("  No face detected in image!")
        return
    print(f"  Face detected: score={face.score:.4f}")
    print(f"  Bounding box: {face.bbox}")
    print(f"  Landmarks: {face.landmarks.shape if face.landmarks is not None else 'None'}")

    # Step 2: Align face using landmarks
    print("\n[2] Face Alignment...")
    if face.landmarks is None:
        print("  ERROR: No landmarks for alignment")
        return
    aligned = align_face(img, face.landmarks)
    print(f"  Aligned face shape: {aligned.shape}")

    # Step 3: AdaFace encoding
    print("\n[3] AdaFace Encoding...")
    encoder = get_encoder()
    embedding = encoder.embed(aligned)
    print(f"  Embedding shape: {embedding.shape}")
    print(f"  Embedding norm: {np.linalg.norm(embedding):.4f}")
    print(f"  First 5 values: {embedding[:5]}")

    # Step 4: Search Qdrant for matches
    print("\n[4] Qdrant Vector Search...")
    matches = faiss_client.search(embedding, top_k=3)
    if matches is None:
        print("  ERROR: Qdrant search failed (check connection)")
    elif len(matches) == 0:
        print("  No matches found (database empty or no similar faces)")
    else:
        print(f"  Found {len(matches)} match(es):")
        for i, m in enumerate(matches):
            print(f"    [{i+1}] vector_id={m['vector_id']} score={m['score']:.4f}")

    print(f"\n{'='*60}")
    print("Pipeline test complete!")
    print(f"{'='*60}\n")


def test_with_webcam():
    """Capture a single frame from webcam and run the pipeline."""
    print("\nCapturing from webcam (index 0)...")
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("ERROR: Could not open webcam")
        return

    ret, frame = cap.read()
    cap.release()

    if not ret or frame is None:
        print("ERROR: Could not read frame from webcam")
        return

    # Save temp frame
    temp_path = os.path.join(os.path.dirname(__file__), "storage", "test_webcam_frame.jpg")
    os.makedirs(os.path.dirname(temp_path), exist_ok=True)
    cv2.imwrite(temp_path, frame)
    print(f"Saved webcam frame to: {temp_path}")
    test_with_image(temp_path)


def test_embedding_similarity():
    """Show how two embeddings from the same person score high similarity."""
    print("\n[Similarity Test] Generating two embeddings from same image (crop variations)...")

    # Create a synthetic test: use a colored rectangle as a "face"
    # In real use, you'd provide two actual photos of the same person
    encoder = get_encoder()

    # Generate random aligned face tensors to demonstrate the API
    fake_aligned_1 = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    fake_aligned_2 = fake_aligned_1.copy()  # Same "face"

    emb1 = encoder.embed(fake_aligned_1)
    emb2 = encoder.embed(fake_aligned_2)

    # Cosine similarity
    cos_sim = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
    print(f"  Same input cosine similarity: {cos_sim:.6f} (should be ~1.0)")

    # Slightly different input
    fake_aligned_3 = np.random.randint(0, 255, (112, 112, 3), dtype=np.uint8)
    emb3 = encoder.embed(fake_aligned_3)
    cos_sim_diff = np.dot(emb1, emb3) / (np.linalg.norm(emb1) * np.linalg.norm(emb3))
    print(f"  Different input cosine similarity: {cos_sim_diff:.6f} (should be low)")


if __name__ == "__main__":
    print("IBVAP AdaFace Test Script")
    print("=" * 60)

    if len(sys.argv) > 1:
        # Test with provided image path
        image_path = sys.argv[1]
        test_with_image(image_path)
    else:
        # Check if any personnel photos exist to test with
        personnel_dir = os.path.join(os.path.dirname(__file__), "storage", "personnel")
        test_image = None

        if os.path.exists(personnel_dir):
            for root, dirs, files in os.walk(personnel_dir):
                for f in files:
                    if f.endswith(('.jpg', '.png')):
                        test_image = os.path.join(root, f)
                        break
                if test_image:
                    break

        if test_image:
            print(f"Found existing personnel photo: {test_image}")
            test_with_image(test_image)
        else:
            print("\nNo image provided. Usage:")
            print("  python test_adaface.py <path_to_face_image.jpg>")
            print("  python test_adaface.py webcam")
            print("\nRunning embedding similarity test instead...\n")
            test_embedding_similarity()
