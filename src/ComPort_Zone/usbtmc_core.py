"""USBTMC sessions with serialized, host-initiated VISA reads."""

from __future__ import annotations

import re
from concurrent.futures import Future
from copy import deepcopy

from .models import UsbTmcProfile, apply_line_ending
from .port_channel import (
    NORMAL, TIMEOUT, DatagramMatcher, MonitorHub, PortChannel, SerialEvent,
    TxResult, format_hex_bytes,
)
from .raw_transport import (
    TransportError, UsbTmcRawTransport, VisaManagerFactory, list_usbtmc_resources,
    visa_manager,
)


def is_scpi_query(payload: bytes) -> bool:
    """Look for a query header, including a compound command or query with arguments."""
    return bool(re.search(rb"(?:^|;)\s*[:*a-zA-Z][:\w*]*\?(?=\s|;|$)", payload))


class UsbTmcClient:
    def __init__(self, manager_factory: VisaManagerFactory = visa_manager) -> None:
        self._manager_factory = manager_factory
        self._hub = MonitorHub()
        self._profile: UsbTmcProfile | None = None
        self.channel: PortChannel | None = None
        self.last_error = ""

    def list_resources(self) -> list[str]:
        return list_usbtmc_resources(self._manager_factory)

    @property
    def is_connected(self) -> bool:
        return self.channel is not None and self.channel.is_open

    @property
    def is_reconnecting(self) -> bool:
        return False

    @property
    def active_profile(self) -> UsbTmcProfile | None:
        return deepcopy(self._profile)

    def subscribe_monitor(self):
        return self._hub.subscribe()

    def unsubscribe_monitor(self, queue) -> None:
        self._hub.unsubscribe(queue)

    def emit_event(self, event: SerialEvent) -> None:
        self._hub.publish(event)

    def connect(self, profile: UsbTmcProfile) -> bool:
        self.disconnect()
        self.last_error = ""
        self._profile = deepcopy(profile)
        raw = UsbTmcRawTransport(self._profile, self._manager_factory)
        try:
            raw.open()
        except TransportError as exc:
            self.last_error = str(exc)
            self.emit_event(SerialEvent("error", f"Connect failed: {exc}"))
            return False
        self.channel = PortChannel(
            raw, hub=self._hub, default_matcher=DatagramMatcher,
            read_reply=raw.read, idle_check=raw.check_presence,
        )
        self.channel.start()
        self.emit_event(SerialEvent("connection", "connected"))
        self.emit_event(SerialEvent("status", f"Connected to {profile.endpoint()}."))
        return True

    def disconnect(self) -> None:
        connected = self.is_connected
        channel, self.channel = self.channel, None
        if channel is not None:
            channel.stop()
        if connected:
            self.emit_event(SerialEvent("connection", "disconnected"))
            self.emit_event(SerialEvent("status", "Disconnected."))

    def _encode(self, text: str, ending: str | None) -> bytes:
        if self._profile is None:
            raise RuntimeError("No USBTMC profile is active.")
        return apply_line_ending(text, ending or self._profile.line_ending)

    def _open_channel(self) -> PortChannel:
        if self.channel is None or not self.channel.is_open:
            raise RuntimeError("USBTMC instrument is not open.")
        return self.channel

    def _send(
        self, data: bytes, display: str, *, source: str = "",
        priority: int = NORMAL, quiet_read: float = 0.0,
    ) -> Future[TxResult]:
        channel = self._open_channel()
        profile = self._profile
        if profile and (profile.read_after_write or is_scpi_query(data)):
            future = channel.query(
                data, matcher=channel.default_matcher(), timeout=profile.timeout_ms / 1000,
                source=source, display=display, priority=priority,
            )

            def report_timeout(done: Future[TxResult]) -> None:
                if not done.cancelled() and done.result().status == TIMEOUT:
                    self.emit_event(SerialEvent("error", "USBTMC reply timed out.", source=source))

            future.add_done_callback(report_timeout)
            return future
        return channel.write(
            data, display=display, source=source, priority=priority, quiet_read=quiet_read,
        )

    def send_text(self, text: str, line_ending_override: str | None = None, **kwargs):
        return self._send(self._encode(text, line_ending_override), text, **kwargs)

    def send_bytes(self, data: bytes, **kwargs):
        return self._send(data, "HEX " + format_hex_bytes(data), **kwargs)

    def query_text(self, text: str, line_ending_override: str | None = None, **kwargs):
        return self._open_channel().query(
            self._encode(text, line_ending_override), display=text, **kwargs,
        )

    def query_bytes(self, data: bytes, **kwargs):
        return self._open_channel().query(data, display="HEX " + format_hex_bytes(data), **kwargs)
