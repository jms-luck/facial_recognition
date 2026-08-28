"""One-time offline step: download YOLO11n weights and export to ONNX so the
live pipeline (Step 11) can run inference through ONNX Runtime / OpenVINO
(the CPU-first path from the tech stack) instead of the full PyTorch stack.

Run once from anywhere:
    python ai/yolo/export_model.py
"""
import os
import shutil

from ultralytics import YOLO

HERE = os.path.dirname(os.path.abspath(__file__))
ONNX_PATH = os.path.join(HERE, "yolo11n.onnx")
PT_PATH = os.path.join(HERE, "yolo11n.pt")


def main():
    model = YOLO("yolo11n.pt")  # auto-downloads to cwd on first use
    exported = model.export(format="onnx", imgsz=640, dynamic=False, simplify=True, opset=12)

    if os.path.abspath(exported) != ONNX_PATH:
        shutil.move(exported, ONNX_PATH)

    downloaded_pt = os.path.join(os.getcwd(), "yolo11n.pt")
    if os.path.exists(downloaded_pt) and os.path.abspath(downloaded_pt) != PT_PATH:
        shutil.move(downloaded_pt, PT_PATH)

    print("Exported ONNX model to", ONNX_PATH)
    print("Class names:", model.names)


if __name__ == "__main__":
    main()
