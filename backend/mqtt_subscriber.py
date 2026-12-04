"""paho-mqtt v2 subscriber bridging Mosquitto telemetry into FastAPI's asyncio loop.

Interview note:
- paho-mqtt runs its socket loop on a background OS thread, whereas FastAPI
  and WebSocket broadcasts run on the asyncio event loop. We bridge across
  the thread boundary with `asyncio.run_coroutine_threadsafe` so ingestion
  stays non-blocking and thread-safe.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Awaitable, Callable

import paho.mqtt.client as mqtt
from pydantic import ValidationError

from backend.models import TelemetryIn

logger = logging.getLogger(__name__)


class MqttTelemetrySubscriber:
    """Subscribes to `factory/+/+/telemetry` and forwards validated frames."""

    def __init__(
        self,
        host: str,
        port: int,
        topic: str,
        qos: int,
        loop: asyncio.AbstractEventLoop,
        on_telemetry: Callable[[TelemetryIn], Awaitable[object]],
        client_id: str = "iiot-backend-ingestor",
    ) -> None:
        self._host = host
        self._port = port
        self._topic = topic
        self._qos = qos
        self._loop = loop
        self._on_telemetry = on_telemetry
        self._connected = threading.Event()

        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            protocol=mqtt.MQTTv311,
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=15)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: object,
        flags: mqtt.ConnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        if reason_code == 0:
            self._connected.set()
            client.subscribe(self._topic, qos=self._qos)
            logger.info("Backend subscribed to MQTT %s at %s:%s", self._topic, self._host, self._port)
        else:
            logger.warning("Backend MQTT connect failed: reason=%s", reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: object,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        self._connected.clear()
        logger.warning("Backend MQTT disconnected (reason=%s); reconnecting", reason_code)

    def _on_message(
        self,
        client: mqtt.Client,
        userdata: object,
        msg: mqtt.MQTTMessage,
    ) -> None:
        try:
            raw = json.loads(msg.payload.decode("utf-8"))
            telemetry = TelemetryIn.model_validate(raw)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning("Discarded invalid MQTT payload on %s: %s", msg.topic, exc)
            return

        if not self._loop.is_closed():
            future = asyncio.run_coroutine_threadsafe(self._on_telemetry(telemetry), self._loop)
            future.add_done_callback(self._log_ingest_failure)

    @staticmethod
    def _log_ingest_failure(future: "asyncio.Future[object]") -> None:
        # Without this, exceptions raised inside ingestion vanish silently.
        if future.cancelled():
            return
        exc = future.exception()
        if exc is not None:
            logger.error("MQTT telemetry ingestion failed: %r", exc)

    def start(self) -> None:
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        # Send DISCONNECT *before* stopping the network thread, otherwise the
        # packet is never flushed and the broker logs an ungraceful disconnect.
        try:
            self._client.disconnect()
        except Exception:
            pass
        self._client.loop_stop()
        self._connected.clear()
