#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> Starting FAISS service (Docker)..."
docker compose up -d faiss

echo "==> Waiting for FAISS to be healthy..."
until docker compose exec faiss python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health')" 2>/dev/null; do
    sleep 2
done
echo "    FAISS is ready."

echo ""
echo "==> Now run these commands in separate terminals:"
echo ""
echo "  # Terminal 1 — Backend"
echo "  cd $SCRIPT_DIR"
echo "  conda activate adaface"
echo "  python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"
echo ""
echo "  # Terminal 2 — Frontend"
echo "  cd $SCRIPT_DIR/frontend"
echo "  npm run dev"
echo ""
