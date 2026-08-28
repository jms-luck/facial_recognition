# IBVAP — Intelligent Border Video Analytics Platform

CPU-efficient, event-driven AI surveillance system with real-time object detection, face recognition, license plate reading, and multi-object tracking.

## Architecture

```
RTSP Camera --> Frame Queue --> YOLO11n Detection --> ByteTrack Tracking
                                      |
                    +-----------------+-----------------+
                    |                 |                 |
              SCRFD + AdaFace    Plate Detector    Analytics
              (Face Recognition)  + PaddleOCR     (Fence/Loiter/Direction)
                    |                 |                 |
                    +-----------------+-----------------+
                                      |
                              Event Engine --> Verification --> Risk Scoring
                                      |
                              PostgreSQL + Qdrant Cloud
                                      |
                         REST API + WebSocket --> React Dashboard
```

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Detection | YOLO11n (ONNX Runtime, CPU) |
| Tracking | ByteTrack (Kalman + Hungarian) |
| Face Recognition | SCRFD + AdaFace IR18 |
| Vector Search | Qdrant Cloud |
| License Plate (ANPR) | YOLOv11 plate detector + PaddleOCR |
| Database | PostgreSQL (Neon Cloud) |
| Backend | FastAPI + SQLAlchemy |
| Frontend | React (Vite) + Streamlit test UI |
| Real-time | WebSocket broadcasts |

## Prerequisites

- **Python 3.9+** with conda (environment name: `adaface`)
- **Node.js 18+** (for React frontend)
- **RTSP camera** or local video file for testing

## Setup

### 1. Clone and enter the project

```bash
cd c:\Users\meena\Desktop\makethon\IBVAP
```

### 2. Create conda environment (first time only)

```bash
conda create -n adaface python=3.9 -y
conda activate adaface
pip install -r backend/requirements.txt
```

### 3. Configure environment variables

Create a `.env` file in the `IBVAP/` root:

```env
# PostgreSQL (Neon Cloud)
IBVAP_DATABASE_URL=postgresql://user:pass@host/dbname?sslmode=require

# Qdrant Cloud vector database
IBVAP_QDRANT_URL=https://your-cluster.cloud.qdrant.io
IBVAP_QDRANT_API_KEY=your-api-key
IBVAP_QDRANT_COLLECTION=face_embeddings
```

### 4. Install frontend dependencies (first time only)

```bash
cd frontend
npm install
cd ..
```

## Running the Project

### Terminal 1 — Backend API

```bash
cd c:\Users\meena\Desktop\makethon\IBVAP
conda activate adaface
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### Terminal 2 — Streamlit Test UI

```bash
cd c:\Users\meena\Desktop\makethon\IBVAP
conda activate adaface
streamlit run test_ui.py
```

### Terminal 3 — React Frontend

```bash
cd c:\Users\meena\Desktop\makethon\IBVAP\frontend
npm run dev
```

### Access URLs

| Service | URL |
|---------|-----|
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | http://localhost:8000/docs |
| Streamlit Test UI | http://localhost:8501 |
| React Frontend | http://localhost:5173 |

## API Endpoints

### Cameras
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/cameras` | List all cameras with live status |
| POST | `/api/cameras` | Add a new camera |
| GET | `/api/cameras/{id}` | Get camera details |
| PUT | `/api/cameras/{id}` | Update camera settings |
| DELETE | `/api/cameras/{id}` | Remove a camera |
| POST | `/api/cameras/test-connection` | Test RTSP connection |
| GET | `/api/cameras/{id}/snapshot` | Get live JPEG frame |
| GET | `/api/cameras/{id}/annotated` | Get frame with bounding boxes + HUD |
| GET | `/api/cameras/{id}/tracks` | Get active tracking data |
| PUT | `/api/cameras/{id}/fence` | Set virtual fence polygon |

### Personnel
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/personnel` | List registered personnel |
| POST | `/api/personnel/register` | Register person (multi-view photos) |
| POST | `/api/personnel/{id}/faces` | Add face views to existing person |
| DELETE | `/api/personnel/{id}` | Remove person |

### Events & Alerts
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/events` | List security events |
| GET | `/api/events/{id}` | Event details + evidence |
| POST | `/api/events/{id}/action` | Acknowledge/resolve event |
| GET | `/api/alerts` | Active alerts (HIGH/CRITICAL) |

### System
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/system/status` | CPU, RAM, latency, queue stats |
| GET | `/api/system/cameras` | Live camera metrics (FPS, inference) |
| GET | `/api/system/queue-status` | Frame queue depths per camera |
| WS | `/ws` | Real-time event/status broadcasts |

## Adding a Camera

1. Open the Streamlit UI or React frontend
2. Go to the Cameras tab
3. Enter:
   - **Camera ID**: unique identifier (e.g., `gate-01`)
   - **RTSP URL**: `rtsp://ip:port/stream` or a local video file path or `0` for webcam
   - **Username/Password**: if RTSP requires auth
4. The system starts detection immediately after adding

## Person Registration (3-View)

For best recognition accuracy, register each person with 3 photos:
- **Front face** — looking directly at camera
- **Left profile** — 45-degree left turn
- **Right profile** — 45-degree right turn

Each photo is encoded independently via AdaFace and stored in Qdrant. Live recognition matches against the best-scoring view.

## Event Pipeline

```
Detection --> Analytics (Fence/Loiter/Direction/Night) --> Event Candidates
    --> Event Engine (classification) --> Verification Agent
    --> Risk Scoring --> Debouncing --> Event (DB) --> Alert (if HIGH/CRITICAL)
```

**Risk scoring weights:**
- Unknown person: +30
- Restricted zone: +30
- Night movement: +20
- Loitering: +10
- Repeated entry: +10
- Watchlist vehicle: +70

**Severity bands:** LOW (0-30), MEDIUM (31-60), HIGH (61-80), CRITICAL (81-100)

## Performance

| Metric | Value |
|--------|-------|
| YOLO inference | ~42ms (CPU, 4 threads) |
| Full pipeline (YOLO + face + ANPR) | ~65-100ms |
| Camera FPS (idle) | 1 FPS |
| Camera FPS (person detected) | 3 FPS |
| Camera FPS (restricted zone) | 5 FPS |
| Camera FPS (critical event) | 8 FPS |

## Project Structure

```
IBVAP/
├── backend/
│   ├── main.py              # FastAPI app + lifespan
│   ├── api/                 # REST endpoints (cameras, personnel, events, alerts, system)
│   ├── camera/              # RTSP workers, stream connection, manager
│   ├── detection/           # YOLO11n inference + preprocessing
│   ├── tracking/            # ByteTrack + Kalman filter + registry
│   ├── face/                # SCRFD + AdaFace + Qdrant vector search
│   ├── anpr/                # Plate detector + PaddleOCR + watchlist
│   ├── analytics/           # Virtual fence, loitering, direction, night motion
│   ├── events/              # Event engine, candidate bus, evidence capture
│   ├── verification/        # Verification agent, risk scoring, debouncer
│   ├── queue/               # Frame queue + CPU scheduler
│   └── database/            # SQLAlchemy models + DB init
├── frontend/                # React (Vite) dashboard
├── ai/                      # ONNX models (yolo, scrfd, anpr)
├── test_ui.py              # Streamlit test dashboard
├── .env                    # Environment variables
└── docker-compose.yml      # Containerized deployment
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Backend won't start | Check `.env` file exists and DB is reachable |
| Camera shows "connecting" | RTSP URL unreachable — check network/IP |
| Camera shows "offline" | Worker not started — restart backend |
| High inference time (>200ms) | Face recheck running — set `IBVAP_FACE_RECHECK_SEC=10` |
| Qdrant connection failed | Check `IBVAP_QDRANT_URL` and API key in `.env` |
| PaddleOCR crash | Ensure `enable_mkldnn=False` (already set in code) |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `IBVAP_DATABASE_URL` | sqlite (local) | PostgreSQL connection string |
| `IBVAP_QDRANT_URL` | http://localhost:6333 | Qdrant vector DB URL |
| `IBVAP_QDRANT_API_KEY` | (empty) | Qdrant API key |
| `IBVAP_QDRANT_COLLECTION` | face_embeddings | Collection name |
| `IBVAP_ORT_THREADS` | 4 | ONNX Runtime intra-op threads |
| `IBVAP_ORT_PROVIDER` | CPUExecutionProvider | ORT execution provider |
| `IBVAP_FACE_RECHECK_SEC` | 5.0 | Face recognition recheck interval |
| `IBVAP_ANPR_RECHECK_SEC` | 5.0 | ANPR recheck interval |
| `IBVAP_FACE_MATCH_THRESHOLD` | 0.35 | Cosine similarity threshold |
| `IBVAP_LOG_LEVEL` | INFO | Logging level |
| `IBVAP_CORS_ORIGINS` | * | Allowed CORS origins |
