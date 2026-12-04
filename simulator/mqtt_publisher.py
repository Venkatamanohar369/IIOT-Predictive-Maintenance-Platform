"""Resilient MQTT publisher using paho-mqtt v2 for factory telemetry."""

from __future__ import annotations

import json
import logging
import threading
from typing import Protocol

import paho.mqtt.client as mqtt

from simulator.models import TelemetryPayload

logger = logging.getLogger(__name__)


class TelemetryPublisher(Protocol):
    """Protocol implemented by MQTT and dry-run publishers."""

    @property
    def connected(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def publish(self, topic: str, payload: TelemetryPayload) -> None: ...


class MqttTelemetryPublisher:
    """Thread-safe paho-mqtt v2 publisher with automatic reconnect backoff.

    Interview note:
    - Uses `CallbackAPIVersion.VERSION2` (paho-mqtt 2.x standard) and `loop_start()`
      so network I/O runs on a dedicated background thread without blocking the
      12-node asyncio event loop.
    - Defaults to QoS 0 (at-most-once) because 500ms telemetry is periodic and
      ephemeral; dropping an occasional packet is preferable to head-of-line
      retransmission queues during broker hiccups.
    """

    def __init__(
        self,
        host: str,
        port: int,
        qos: int = 0,
        client_id: str = "iiot-factory-simulator",
    ) -> None:
        self._host = host
        self._port = port
        self._qos = qos
        self._connected = threading.Event()

        self._client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            protocol=mqtt.MQTTv311,
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=15)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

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
            logger.info("Connected to MQTT broker at %s:%s", self._host, self._port)
        else:
            logger.warning("MQTT connection returned reason code: %s", reason_code)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: object,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: mqtt.ReasonCode,
        properties: mqtt.Properties | None,
    ) -> None:
        self._connected.clear()
        logger.warning("Disconnected from MQTT broker (reason=%s); auto-reconnecting", reason_code)

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def start(self) -> None:
        """Start background MQTT network loop and initiate non-blocking connect."""
        self._client.connect_async(self._host, self._port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        """Cleanly disconnect and stop the paho-mqtt background thread."""
        # Disconnect first so the DISCONNECT packet is flushed by the loop thread.
        try:
            self._client.disconnect()
        except Exception:
            pass
        self._client.loop_stop()
        self._connected.clear()

    def publish(self, topic: str, payload: TelemetryPayload) -> None:
        """Serialize payload to JSON and publish if broker is connected."""
        if not self._connected.is_set():
            return
        body = json.dumps(payload.to_mqtt_dict(), separators=(",", ":"))
        info = self._client.publish(topic, body, qos=self._qos, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            logger.debug("Publish to %s failed with rc=%s", topic, info.rc)


class HttpBridgePublisher:
    """Forwards 500ms telemetry directly to the FastAPI HTTP ingest endpoint.

    Used for local Windows runs when Docker/Mosquitto is not installed yet.
    Uses a background sender thread so HTTP I/O never blocks the 12-node asyncio loop.
    """

    def __init__(self, backend_url: str) -> None:
        import queue

        self._backend_url = backend_url.rstrip("/")
        self._active = False
        # Bound queue to ~1s of factory telemetry (24 frames) so transient CPU spikes
        # never accumulate multi-second stale backlogs.
        self._queue: queue.Queue[dict[str, object] | None] = queue.Queue(maxsize=24)
        self._worker: threading.Thread | None = None

    @property
    def connected(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True
        self._worker = threading.Thread(target=self._run_sender, daemon=True)
        self._worker.start()
        logger.info("Streaming telemetry via HTTP bridge to %s", self._backend_url)

    def _run_sender(self) -> None:
        import httpx

        with httpx.Client(base_url=self._backend_url, timeout=2.0) as client:
            while self._active:
                item = self._queue.get()
                if item is None:
                    break
                try:
                    resp = client.post("/api/telemetry/ingest", json=item)
                    if resp.status_code >= 400:
                        logger.warning(
                            "HTTP bridge ingest rejected (%s): %s",
                            resp.status_code,
                            resp.text[:200],
                        )
                except Exception as exc:
                    logger.debug("HTTP bridge ingest failed: %s", exc)

    def stop(self) -> None:
        self._active = False
        try:
            self._queue.put_nowait(None)
        except Exception:
            pass
        if self._worker is not None:
            self._worker.join(timeout=2.0)
            self._worker = None

    def publish(self, topic: str, payload: TelemetryPayload) -> None:
        if not self._active:
            return
        import queue

        frame = payload.to_mqtt_dict()
        try:
            self._queue.put_nowait(frame)
        except queue.Full:
            # Drop the OLDEST frame (as documented) so the dashboard always sees fresh data.
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(frame)
            except Exception:
                pass


class ConsoleDryRunPublisher:
    """No-broker publisher for offline verification and local inspection."""

    def __init__(self, print_every_n: int = 24) -> None:
        self._print_every_n = max(1, print_every_n)
        self._count = 0
        self._active = False

    @property
    def connected(self) -> bool:
        return self._active

    def start(self) -> None:
        self._active = True
        logger.info("Running in --dry-run mode (MQTT publishing disabled)")

    def stop(self) -> None:
        self._active = False

    def publish(self, topic: str, payload: TelemetryPayload) -> None:
        self._count += 1
        if self._count % self._print_every_n == 1:
            logger.info(
                "[DRY-RUN] %s | rpm=%.1f temp=%.2fC curr=%.2fA vib_rms=%.4f",
                topic,
                payload.rpm,
                payload.temperature_c,
                payload.current_a,
                payload.vibration_rms,
            )
