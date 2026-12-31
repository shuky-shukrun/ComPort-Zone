"""Terminal half of Tera Term 5.7.2's protocol. No TTL parsing or Win32 code."""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from queue import Empty
from typing import BinaryIO

from ..models import LanProfile, SerialProfile, UdpProfile, UsbTmcProfile
from ..port_channel import SerialEvent
from ..transports import TransportAdapter

Profile = LanProfile | SerialProfile | UdpProfile | UsbTmcProfile


class MacroError(RuntimeError):
    """The bridge cannot continue the macro safely."""


def decode_send(frame: bytes) -> bytes:
    """ddelib.cpp escaping, big-endian byte count and one protocol terminator."""
    data = bytearray()
    source = iter(frame)
    for byte in source:
        if byte == 1:
            escaped = next(source, None)
            if escaped not in (1, 2):
                raise MacroError("Invalid DDE byte escape.")
            byte = escaped - 1
        data.append(byte)
    if len(data) < 5 or data[-1] or int.from_bytes(data[:4], "big") != len(data) - 4:
        raise MacroError("Invalid DDE send length or terminator.")
    return bytes(data[4:-1])


class ReceiveBuffer:
    """One DATA advise per advertised sync window. Count *encoded* bytes."""

    def __init__(self) -> None:
        self.pending = bytearray()
        self.credit: int | None = None  # None = async, zero = awaiting next CmdSetSync

    def feed(self, data: bytes) -> None:
        self.pending.extend(data)
        if len(self.pending) > 4 * 1024 * 1024:
            raise MacroError("Tera Term RX backlog exceeded 4 MiB.")

    def ready(self) -> bool:
        # The client can advertise one byte for a full ring on setsync.
        # Even an empty advise releases its SyncSent latch for another grant.
        return bool(self.pending) and self.credit != 0

    def take(self) -> bytes:
        # The macro decodes 01 01 and 01 02 as NUL and SOH. Never split a pair.
        count = 1024 if self.credit is None else min(1024, self.credit // 2)
        raw = self.pending[:count]
        del self.pending[:count]
        if self.credit is not None:
            self.credit = 0
        return bytes(raw).replace(b"\x01", b"\x01\x02").replace(b"\0", b"\x01\x01") + b"\0"


_UNSUPPORTED = {
    b")": "clearscreen", b"*": "closett", b"-": "enablekeyb", b".": "gettitle",
    b">": "sendfile", b"@": "setecho", b"A": "settitle", b"B": "showtt",
    b"G": "callmenu", b"R": "setdebug", b"U": "dispstr", b"W": "logrotate",
    b"X": "logautoclosemode", b"Y": "getmodemstatus", b"d": "getttpos",
    b"e": "setserialdelaychar", b"f": "setserialdelayline",
}


class MacroHost:
    def __init__(
        self, transport: TransportAdapter, profile: Profile, directory: Path,
        on_event: Callable[[SerialEvent], None] | None = None,
        *, raw_eol: bool = False,
    ) -> None:
        self.transport = transport
        # The live profile may contain speed or signal changes made since
        # the session was opened, including changes by an earlier macro.
        active = getattr(transport, "active_profile", None) if transport.is_connected else None
        self.profile = deepcopy(active or profile)
        if raw_eol:
            self.line_ending, self.ending_source = "CR", "script"
        elif self.profile.line_ending in ("CR", "LF", "CRLF"):
            self.line_ending, self.ending_source = self.profile.line_ending, "session"
        else:
            # A session with no terminator must not turn sendln into send.
            self.line_ending, self.ending_source = "CR", "script, session set to None"
        self.directory = directory
        self.on_event = on_event
        self.rx = ReceiveBuffer()
        self.param = b""
        self.log: BinaryIO | None = None
        self.log_flags = b""
        self.log_paused = False
        self.connected = transport.is_connected
        self.events = transport.subscribe_monitor()

    def announce_line_ending(self) -> None:
        message = f"TTL line ending: {self.line_ending} ({self.ending_source})"
        self.transport.emit_event(SerialEvent("status", message))

    def notify_pause(self, paused: bool) -> None:
        state = "paused" if paused else "resumed"
        self.transport.emit_event(SerialEvent("status", f"Tera Term macro {state}."))

    def close(self) -> None:
        try:
            self._close_log()
        finally:
            self.transport.unsubscribe_monitor(self.events)

    def collect(self) -> None:
        # Bounded per pump iteration so a chatty device can't starve DDE or Stop.
        for _ in range(512):
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            if event.source == "control_panel":
                continue
            if self.on_event:
                self.on_event(event)
            if event.kind == "rx":
                self.rx.feed(event.raw)
                if self.log and not self.log_paused:
                    self.log.write(event.raw)
            if event.kind == "connection" and event.message == "disconnected" and self.connected:
                raise MacroError("Connection lost during Tera Term macro.")
        if self.connected and not self.transport.is_connected:
            raise MacroError("Connection lost during Tera Term macro.")

    def reconnect(self) -> None:
        # The target is always the selected CPZ session. Never parse a TTL
        # connection string into a second endpoint or invoke a terminal.
        self.collect()
        self.connected = self.transport.is_connected or self.transport.connect(deepcopy(self.profile))
        if not self.connected:
            # DDECOMREADY(0) releases TTLConnect with result=1, so the
            # original script can handle a failed connection or retry it.
            self.transport.emit_event(SerialEvent("error", "Cannot connect the selected session."))

    def execute(self, command: bytes) -> None:
        op, arg = command[:1], command[1:]
        if op in (b"a", b"b", b"c"):
            self._send(decode_send(arg), binary=op == b"b")
        elif op == b"!":
            self.param = arg
        elif op == b"%":
            credit = int(arg)
            if not 0 <= credit <= 16384:
                raise MacroError("Invalid Tera Term receive window.")
            self.rx.credit = credit or None
        elif op == b",":
            self.connected = False
            self.transport.disconnect()
        elif op == b"N":
            if not self.connected:
                raise MacroError("gethostname requires a connected session.")
            name = getattr(self.profile, "host", None) or getattr(self.profile, "port", "")
            if not name:
                raise MacroError("gethostname is unavailable for this session.")
            self.param = str(name).encode()
        elif op in (b"K", b"L", b"M", b"Z", b"="):
            self._serial(op)
        elif op == b"(":
            directory = (self.directory / self.param.decode()).resolve()
            if not directory.is_dir():
                raise MacroError(f"Directory not found: {directory}")
            self.directory = directory
        elif op in (b"#", b"5", b"6", b"7", b"8", b"9", b"V"):
            self._logging(op, arg)
        else:
            name = _UNSUPPORTED.get(op, f"DDE opcode {op!r}")
            raise MacroError(f"Unsupported Tera Term operation: {name}.")

    def _send(self, data: bytes, *, binary: bool) -> None:
        if not self.connected:
            raise MacroError("Cannot send while the selected session is disconnected.")
        if not data:
            return
        # Only rewrite a trailing CR on lossless text. DDE sends identical
        # frames for sendln and send ending in #13. LF and CRLF pass through.
        text = None
        if not binary and not any(b < 32 and b not in (9, 10, 13) for b in data):
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                pass
        if text is None:
            future = self.transport.send_bytes(data, source="ttl")
        else:
            ending = self.line_ending if text.endswith("\r") else "None"
            future = self.transport.send_text(text.removesuffix("\r"), ending, source="ttl")
        try:
            result = future.result(timeout=0.85)  # native XTYP_EXECUTE times out at 1s
        except TimeoutError as exc:
            raise MacroError("Timed out waiting for Tera Term TX confirmation.") from exc
        if not result.ok:
            raise MacroError(f"Tera Term TX failed: {result.error or result.status}")

    def _serial(self, op: bytes) -> None:
        if not isinstance(self.profile, SerialProfile) or not self.connected:
            raise MacroError("This operation requires a connected serial session.")
        if op == b"=":
            if not self.transport.send_break():
                raise MacroError("sendbreak failed.")
            return
        value = int(self.param)
        if op in (b"L", b"M"):
            name = "rts" if op == b"L" else "dtr"
            apply = self.transport.set_rts if name == "rts" else self.transport.set_dtr
            if self.profile.flow_control != "None" or not apply(bool(value)):
                raise MacroError(f"Cannot set {name.upper()} on this session.")
            setattr(self.profile, name, bool(value))
            return
        configure = getattr(self.transport, "configure_serial", None)
        flow = {1: "XON/XOFF", 2: "RTS/CTS", 3: "None", 4: "DSR/DTR"}
        if op == b"K" and value > 0:
            self.profile.baudrate = value
        elif op == b"Z" and value in flow:
            self.profile.flow_control = flow[value]
        else:
            raise MacroError("Invalid serial speed or flow control.")
        if not configure or not configure(self.profile.baudrate, self.profile.flow_control):
            raise MacroError("Could not apply serial settings to the live port.")

    def _close_log(self) -> None:
        if self.log:
            self.log.close()
            self.log = None

    def _logging(self, op: bytes, arg: bytes) -> None:
        if op == b"#":
            self.log_flags = arg
        elif op == b"6":
            flags = self.log_flags
            if len(flags) != 7 or flags[0:1] != b"1" or flags[5:6] != b"0":
                raise MacroError("logopen supports binary RX logs without screen capture only.")
            if self.log:
                raise MacroError("A macro log is already open.")
            path = self.directory / self.param.decode()
            try:
                self.log = path.open("ab" if flags[1:2] == b"1" else "wb")
            except OSError as exc:
                self.param = b"0"
                self.transport.emit_event(SerialEvent("error", f"logopen failed: {exc}"))
                return
            self.log_paused = False
            self.param = b"1"
        elif op == b"V":
            mask = sum(1 << i for i, flag in enumerate(self.log_flags[:5]) if flag == ord("1"))
            self.param = bytes([48 + mask]) + str(self.log.name).encode() if self.log else b"/"
        elif op == b"5":
            self._close_log()
        elif not self.log:
            raise MacroError("No macro log is open.")
        elif op == b"9":
            self.log.write(self.param)
        else:
            self.log_paused = op == b"7"
