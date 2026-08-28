"""Step 40 — WebSocket: new detection, new event, new alert, camera status,
queue status, all pushed to connected dashboard clients.
"""
import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.api.system import camera_live_status, queue_status, system_status
from backend.events.event_manager import manager as event_manager

logger = logging.getLogger("ibvap.websocket")
router = APIRouter()

STATUS_BROADCAST_INTERVAL_SEC = 2.0


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []
        self._event_queue: asyncio.Queue = asyncio.Queue()
        self._loop = None

    def bind_loop(self, loop):
        self._loop = loop
        event_manager.subscribe(self._on_new_event)

    def _on_new_event(self, event_dict: dict):
        """Called from the (sync) event-manager thread — hop back onto the
        asyncio loop instead of touching asyncio state cross-thread."""
        if self._loop:
            self._loop.call_soon_threadsafe(self._event_queue.put_nowait, {"type": "event", "payload": event_dict})

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, message: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

    async def drain_event_queue(self):
        while True:
            message = await self._event_queue.get()
            await self.broadcast(message)


connections = ConnectionManager()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await connections.connect(ws)
    try:
        while True:
            await ws.receive_text()  # clients don't need to send anything; just keep the socket alive
    except WebSocketDisconnect:
        connections.disconnect(ws)


async def periodic_status_broadcaster():
    while True:
        await asyncio.sleep(STATUS_BROADCAST_INTERVAL_SEC)
        if not connections.active:
            continue
        try:
            await connections.broadcast({"type": "system_status", "payload": system_status()})
            await connections.broadcast({"type": "queue_status", "payload": queue_status()})
            await connections.broadcast({"type": "camera_status", "payload": camera_live_status()})
        except Exception:
            logger.exception("Periodic status broadcast failed")
