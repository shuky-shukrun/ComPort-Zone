from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .batch import (
    BatchRunSnapshot,
    BatchRunner,
    find_batch_parameters,
    parse_batch_script,
    parse_batch_template,
    parse_hex_payload,
    substitute_batch_parameters,
)
from .command_file_service import CommandFileService, TtlDraft, is_ttl
from .history import HistoryStore
from .models import LanProfile, QuickCommand, SerialProfile, UdpProfile, UsbTmcProfile
from .port_channel import INTERACTIVE, SerialEvent, decode_serial_bytes, format_hex_bytes
from .session_log import SessionLogger
from .transports import TransportAdapter, create_transport_adapter
from .ttl import MacroError, MacroRunner

# Quiet read window held after a manual send so an immediate device reply is
# captured in-order on the terminal's own (source="") transaction and can't be
# swallowed by the next background poll. ~150 ms is snappy yet covers a slow
# LAN/serial round-trip.
TERMINAL_QUIET_READ_S = 0.15


ParameterSheet = tuple[dict[str, str], set[str]]
ParameterCollector = Callable[[Iterable[Any]], ParameterSheet | None]
ParameterPrompt = Callable[[str, int, str], str | None]
PauseNotifier = Callable[[str, int], None]
ConnectionProfile = SerialProfile | LanProfile | UdpProfile | UsbTmcProfile


@dataclass(frozen=True, slots=True)
class ScriptRunResult:
    started: bool
    status_text: str = ""
    empty: bool = False
    busy: bool = False


@dataclass(frozen=True, slots=True)
class TerminalEventDecision:
    event_to_render: SerialEvent | None = None
    connection_state: bool | None = None
    connection_update_footer: bool = True
    status_message: str = ""
    paused_count: int | None = None


@dataclass(frozen=True, slots=True)
class TerminalRenderPlan:
    event: SerialEvent
    message: str
    prefix: str = ""
    color_role: str = "default"
    stream_text: bool = False
    ensure_line_break: bool = False
    stream_separator: str = ""
    direction: str = ""  # transcript column label: TX / RX / SYS / MSG / ERR


class TerminalSessionController:
    def __init__(
        self,
        profile: ConnectionProfile,
        *,
        history_commands: Iterable[str],
        parameter_prompt: ParameterPrompt,
        pause_notifier: PauseNotifier | None = None,
        transport_kind: str = "serial",
        transport: TransportAdapter | None = None,
    ) -> None:
        self.profile = profile
        self.transport_kind = transport_kind
        self.transport = transport or create_transport_adapter(transport_kind)
        self.serial_client = getattr(self.transport, "client", self.transport)
        self.history_store = HistoryStore(history_commands)
        self.logger = SessionLogger()
        self.paused = False
        self.pending_events: list[SerialEvent] = []
        # The terminal drains this monitor subscription for display; the batch
        # runner gets its own private subscription via the factory below.
        self.monitor_queue = self.transport.subscribe_monitor()
        self.macro_runner = MacroRunner(self.transport)
        self.batch_runner = BatchRunner(
            emit_event=self.transport.emit_event,
            send_text=self.transport.send_text,
            send_bytes=self.transport.send_bytes,
            connected_supplier=lambda: self.transport.is_connected,
            event_queue_factory=self.transport.subscribe_monitor,
            event_queue_disposer=self.transport.unsubscribe_monitor,
            pause_notifier=pause_notifier,
        )

    def close(self) -> None:
        """Release the terminal's monitor subscription (call on tab close)."""
        self.macro_runner.stop()
        try:
            self.transport.unsubscribe_monitor(self.monitor_queue)
        except Exception:
            pass

    def replace_history(self, commands: Iterable[str]) -> None:
        self.history_store = HistoryStore(commands)

    def handle_event(self, event: SerialEvent) -> TerminalEventDecision:
        if event.kind == "connection":
            if self.logger.enabled:
                self.logger.log_event(event)
            connected = event.message == "connected"
            self.batch_runner.notify_connection_state(connected)
            return TerminalEventDecision(connection_state=connected)

        if self.paused and event.kind == "rx":
            self.pending_events.append(event)
            return TerminalEventDecision(paused_count=len(self.pending_events))

        if self.logger.enabled:
            self.logger.log_event(event)

        if event.kind in {"status", "error"}:
            return TerminalEventDecision(
                event_to_render=event,
                connection_state=self.transport.is_connected,
                connection_update_footer=False,
                status_message=event.message,
            )

        return TerminalEventDecision(event_to_render=event)

    def toggle_pause(self) -> tuple[bool, list[SerialEvent]]:
        self.paused = not self.paused
        if self.paused:
            return True, []
        pending = list(self.pending_events)
        self.pending_events.clear()
        return False, pending

    def render_plan(self, event: SerialEvent, receive_display_mode: str) -> TerminalRenderPlan:
        message = self.display_message_for_event(event, receive_display_mode)
        color_role = (
            "status"
            if event.kind == "progress"
            else event.kind
            if event.kind in {"rx", "tx", "status", "script", "error"}
            else "default"
        )
        hex_rx_stream = event.kind == "rx" and receive_display_mode == "Hex"
        stream_text = (
            event.kind == "rx" and receive_display_mode in {"Text", "Hex"}
        ) or event.kind == "progress"
        return TerminalRenderPlan(
            event=event,
            message=message,
            prefix={
                "rx": "",
                "tx": "TX> ",
                "status": "SYS ",
                "script": "MSG ",
                "error": "ERR ",
                "progress": "SYS ",
            }.get(event.kind, ""),
            direction={
                "rx": "RX",
                "tx": "TX",
                "status": "SYS",
                "script": "MSG",
                "error": "ERR",
                "progress": "SYS",
            }.get(event.kind, ""),
            color_role=color_role,
            stream_text=stream_text,
            ensure_line_break=event.kind not in {"rx", "progress"},
            stream_separator=" " if hex_rx_stream else "",
        )

    def display_message_for_event(self, event: SerialEvent, receive_display_mode: str) -> str:
        if event.kind != "rx" or not event.raw:
            return event.message
        if receive_display_mode == "Hex":
            return format_hex_bytes(event.raw)
        if receive_display_mode == "Text + Hex":
            return f"{decode_serial_bytes(event.raw)}\nHEX {format_hex_bytes(event.raw)}"
        return decode_serial_bytes(event.raw)

    def toggle_connection(
        self,
        *,
        open_connection_settings: Callable[..., Any],
        set_status: Callable[[str], None],
        update_connection_ui: Callable[[bool], None],
        append_status: Callable[[str], None],
        save_settings: Callable[[], None],
    ) -> bool:
        retrying = self.transport.is_reconnecting
        if self.transport.is_connected or retrying:
            self.transport.disconnect()
            if retrying:
                append_status("Auto-reconnect stopped.")
            update_connection_ui(False)
            save_settings()
            return True
        endpoint = self.profile_endpoint()
        if not endpoint:
            open_connection_settings(connect_after_accept=True)
            return False
        set_status(f"Connecting to {endpoint}...")
        self.transport.connect(self.profile)
        update_connection_ui(self.transport.is_connected)
        save_settings()
        return True

    def profile_endpoint(self) -> str:
        return endpoint_for_profile(self.profile)

    def send_payload(self, raw: str, mode: str) -> None:
        if mode == "Hex Bytes":
            self.transport.send_bytes(
                parse_hex_payload(raw),
                priority=INTERACTIVE,
                quiet_read=TERMINAL_QUIET_READ_S,
            )
            return
        lines = raw.splitlines() if "\n" in raw or "\r" in raw else [raw]
        for line in lines:
            if line.strip():
                self.transport.send_text(
                    line.strip(),
                    priority=INTERACTIVE,
                    quiet_read=TERMINAL_QUIET_READ_S,
                )

    def send_input(
        self,
        raw: str,
        mode: str,
        *,
        record_command: Callable[[str], None],
    ) -> bool:
        cleaned = raw.strip()
        if not cleaned:
            return False
        self.send_payload(raw, mode)
        record_command(cleaned)
        return True

    def send_quick_command(
        self,
        command: QuickCommand,
        *,
        record_command: Callable[[str], None],
    ) -> None:
        if command.send_mode == "Hex Bytes":
            self.transport.send_bytes(
                parse_hex_payload(command.command),
                priority=INTERACTIVE,
                quiet_read=TERMINAL_QUIET_READ_S,
            )
        else:
            self.transport.send_text(
                command.command,
                command.line_ending_override or None,
                priority=INTERACTIVE,
                quiet_read=TERMINAL_QUIET_READ_S,
            )
        record_command(command.command)

    def run_script_text(
        self,
        script_text: str | TtlDraft | None,
        *,
        source_label: str = "Editor buffer",
        source_path: Path | None = None,
        ttl_raw_eol: bool = False,
        collect_parameter_values: ParameterCollector,
        parameter_prompt: ParameterPrompt,
        set_last_script_path: Callable[[Path], None],
    ) -> ScriptRunResult:
        snapshot = self.script_snapshot()
        if snapshot.is_running or snapshot.is_stopping:
            return ScriptRunResult(
                started=False,
                status_text="A command file is already running. Stop it before starting another.",
                busy=True,
            )
        if isinstance(script_text, TtlDraft):
            if not script_text.text.strip():
                return ScriptRunResult(started=False, empty=True)
            self.macro_runner.start(script_text, self.profile, raw_eol=ttl_raw_eol)
            return ScriptRunResult(True, f"Running Tera Term draft: {source_label}")
        if source_path is not None and is_ttl(source_path):
            if not source_path.is_file():
                raise MacroError(f"Saved Tera Term macro not found: {source_path}")
            if script_text is not None and script_text != CommandFileService().load_text(source_path):
                raise MacroError("Save or reload the Tera Term macro before running it.")
            set_last_script_path(source_path.parent)
            self.macro_runner.start(source_path, self.profile, raw_eol=ttl_raw_eol)
            return ScriptRunResult(True, f"Running Tera Term macro: {source_label}")
        if not script_text or not script_text.strip():
            return ScriptRunResult(started=False, empty=True)

        parameter_occurrences = find_batch_parameters(script_text)
        if parameter_occurrences:
            parameter_sheet = collect_parameter_values(parameter_occurrences)
            if parameter_sheet is None:
                return ScriptRunResult(started=False)
            parameter_values, ignored_defaults = parameter_sheet
            template_steps = parse_batch_template(script_text)

            def resolve_line(line: str, line_number: int) -> str | None:
                return substitute_batch_parameters(
                    line,
                    parameter_values,
                    parameter_prompt,
                    line_number,
                    ignored_defaults,
                )

            if source_path is not None:
                set_last_script_path(source_path.parent)
            self.batch_runner.start_template(template_steps, resolve_line)
            return ScriptRunResult(
                started=True,
                status_text=f"Running command file: {source_label}",
            )

        steps = parse_batch_script(script_text)
        if source_path is not None:
            set_last_script_path(source_path.parent)
        self.batch_runner.start(steps)
        return ScriptRunResult(
            started=True,
            status_text=f"Running command file: {source_label}",
        )

    def stop_script(self) -> None:
        self._active_runner().stop()

    def _active_runner(self) -> BatchRunner | MacroRunner:
        return self.macro_runner if self.macro_runner.is_running else self.batch_runner

    def pause_script(self) -> bool:
        return self._active_runner().pause()

    def resume_script(self) -> bool:
        return self._active_runner().resume()

    def script_snapshot(self) -> BatchRunSnapshot:
        return self._active_runner().snapshot()

    def start_logging(self, path: str | Path) -> None:
        self.logger.open(path)

    def stop_logging(self) -> Path | None:
        path = self.logger.path
        self.logger.close()
        return path


def endpoint_for_profile(profile: ConnectionProfile) -> str:
    if isinstance(profile, (LanProfile, UdpProfile, UsbTmcProfile)):
        return profile.endpoint()
    return profile.port
