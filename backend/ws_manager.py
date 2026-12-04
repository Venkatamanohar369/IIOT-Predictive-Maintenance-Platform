"""Async WebSocket connection manager for live telemetry streaming.

Interview note:
- Uses `asyncio.Lock` around the active client registry and drops slow or
  disconnected clients cleanly instead of letting one stalled browser tab
  backpressure the entire 12-motor MQTT ingestion pipeline.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass

from fastapi import WebSocket

from backend.models import LiveStreamEvent

logger = logging.getLogger(__name__)


@dataclass(eq=False)
class _WsClient:
    websocket: WebSocket
    node_filter: str | None = None


class WebSocketManager:
    """Manages active dashboard WebSocket subscribers."""

    def __init__(self) -> None:
        self._clients: set[_WsClient] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, node_filter: str | None = None) -> _WsClient:
        await websocket.accept()
        client = _WsClient(websocket=websocket, node_filter=node_filter)
        async with self._lock:
            self._clients.add(client)
        logger.debug("WebSocket client connected (filter=%s, total=%d)", node_filter, len(self._clients))
        return client

    async def disconnect(self, client: _WsClient) -> None:
        async with self._lock:
            self._clients.discard(client)
        logger.debug("WebSocket client disconnected (total=%d)", len(self._clients))

    @property
    def client_count(self) -> int:
        return len(self._clients)

    async def broadcast(self, event: LiveStreamEvent) -> None:
        async with self._lock:
            targets = [
                c
                for c in self._clients
                if c.node_filter is None or c.node_filter == event.telemetry.node_id
            ]
        if not targets:
            return

        payload_text = json.dumps(event.model_dump(mode="json"), separators=(",", ":"))
        async def _send(client: _WsClient) -> _WsClient | None:
            try:
                await asyncio.wait_for(client.websocket.send_text(payload_text), timeout=1.0)
                return None
            except Exception:
                return client

        results = await asyncio.gather(*(_send(c) for c in targets))
        dead = [c for c in results if c is not None]

        if dead:
            async with self._lock:
                for client in dead:
                    self._clients.discard(client)
