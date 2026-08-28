"""Step 20 — FAISS vector search service (runs standalone, in its own
Docker container per the architecture: AI Service -> AdaFace Embedding ->
FAISS Service -> Similarity Search).
"""
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from store import get_store, EMBED_DIM

app = FastAPI(title="IBVAP FAISS Service")


class AddRequest(BaseModel):
    vector_id: str
    embedding: List[float]


class SearchRequest(BaseModel):
    embedding: List[float]
    top_k: int = 1


class SearchResult(BaseModel):
    vector_id: str
    score: float


@app.get("/health")
def health():
    store = get_store()
    return {"status": "ok", "dim": EMBED_DIM, "count": store.count()}


@app.post("/vectors", status_code=201)
def add_vector(payload: AddRequest):
    store = get_store()
    try:
        store.add(payload.vector_id, payload.embedding)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"vector_id": payload.vector_id, "count": store.count()}


@app.delete("/vectors/{vector_id}")
def remove_vector(vector_id: str):
    store = get_store()
    removed = store.remove(vector_id)
    if not removed:
        raise HTTPException(status_code=404, detail="vector_id not found")
    return {"vector_id": vector_id, "removed": True, "count": store.count()}


@app.post("/search", response_model=List[SearchResult])
def search(payload: SearchRequest):
    store = get_store()
    try:
        results = store.search(payload.embedding, payload.top_k)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return results
