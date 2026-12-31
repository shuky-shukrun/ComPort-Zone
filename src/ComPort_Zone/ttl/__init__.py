"""Run TTL files and editor drafts on the selected CPZ adapter."""

from __future__ import annotations

import hashlib
import os
import sys
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event, Thread

from ..batch import BatchRunSnapshot
from ..command_file_service import TtlDraft, default_ttl_draft_dir, is_ttl
from ..models import UsbTmcProfile
from ..port_channel import SerialEvent
from ..transports import TransportAdapter
from .host import MacroError, MacroHost, Profile

RUNTIME_VERSION = "5.7.2"
RUNTIME_FOLDER = f"teraterm-{RUNTIME_VERSION}-x64"
RUNTIME_HASHES = {
    "ttpmacro.exe": "359049d5589d6f4a9e79c08c5c350c43a970c157bfff9e92658da345e38a248e",
    "ttpcmn.dll": "3a5b5cb3560cd3d28b4e0fa64db4fe900e36fbfa54b98cfdcb21f7f8658fbf75",
}


def runtime_directory() -> Path:
    if configured := os.getenv("CPZ_TTL_RUNTIME"):
        return Path(configured).resolve()
    relative = Path("runtimes") / RUNTIME_FOLDER
    local = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ComPortZone" / relative
    if getattr(sys, "frozen", False):
        # In both Windows packages the runtime is beside the executable,
        # outside PyInstaller's _internal directory. Never probe the CWD.
        bundled = Path(sys.executable).resolve().parent / relative
        if bundled.exists() or not local.is_dir():
            return bundled
    return local


def runtime_executable() -> Path:
    if sys.platform != "win32":
        raise MacroError("Tera Term macros require Windows and the x64 macro runtime.")
    directory = runtime_directory()
    if (directory / "ttermpro.exe").exists():
        raise MacroError(f"Use an isolated macro runtime. Found a full Tera Term installation in {directory}.")
    for name, expected in RUNTIME_HASHES.items():
        path = directory / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            if os.getenv("CPZ_TTL_RUNTIME"):
                hint = "Correct or unset CPZ_TTL_RUNTIME."
            elif getattr(sys, "frozen", False):
                hint = "Reinstall ComPort Zone or extract the complete portable ZIP."
            else:
                hint = "Run scripts\\install_ttl_runtime.ps1."
            raise MacroError(f"Missing or incorrect Tera Term {RUNTIME_VERSION} x64 runtime ({path}). {hint}")
    return directory / "ttpmacro.exe"


def check_macro(path: Path, profile: Profile) -> None:
    if not path.is_file() or not is_ttl(path):
        raise MacroError(f"Save the Tera Term macro as a .ttl file before running: {path}")
    # The pinned client's command-line parser truncates at MAX_PATH.
    if len(str(path.absolute()).encode("utf-16-le")) >= 260 * 2:
        raise MacroError("The Tera Term macro path must be shorter than 260 UTF-16 code units.")
    if isinstance(profile, UsbTmcProfile):
        raise MacroError("TTL requires a streaming RX transport. USBTMC is not supported.")


def run_macro(
    path: Path, transport: TransportAdapter, profile: Profile, *,
    stop: Event | None = None, pause: Event | None = None,
    on_event: Callable[[SerialEvent], None] | None = None,
    non_interactive: bool = False, raw_eol: bool = False,
) -> int:
    """Run synchronously on a dedicated GUI worker or the CLI thread."""
    path = path.absolute()
    check_macro(path, profile)
    exe = runtime_executable()
    from ._dde import DdeServer

    stop = stop or Event()
    lock = getattr(transport, "poll_lock", None)
    if lock is not None:
        while not lock.acquire(timeout=0.05):
            if stop.is_set():
                return 0
    try:
        host = MacroHost(transport, profile, path.parent, on_event, raw_eol=raw_eol)
        try:
            host.announce_line_ending()
            return DdeServer(host, stop, pause or Event(), non_interactive).run(exe, path)
        finally:
            host.close()
    finally:
        if lock is not None:
            lock.release()


def _write_snapshot(draft: TtlDraft, resources: ExitStack) -> Path:
    # TTPMACRO needs a closed file that stays in the macro directory until
    # the child exits. Only create CPZ's own default folder automatically.
    try:
        if draft.directory == default_ttl_draft_dir():
            draft.directory.mkdir(parents=True, exist_ok=True)
        snapshot = resources.enter_context(NamedTemporaryFile(
            mode="w", encoding="utf-8-sig", dir=draft.directory,
            prefix="cpz-", suffix=".ttl", delete_on_close=False,
        ))
        snapshot.write(draft.text)
        snapshot.close()
        return Path(snapshot.name)
    except OSError as exc:
        raise MacroError(
            f"Cannot create a temporary macro in {draft.directory}. "
            f"Choose a writable working folder or use Save As.\n{exc}"
        ) from exc


class MacroRunner:
    """Desktop run lifecycle. Each run owns its own stop/pause events."""

    def __init__(self, transport: TransportAdapter):
        self.transport = transport
        self._thread: Thread | None = None
        self._stop = Event()
        self._pause = Event()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> BatchRunSnapshot:
        running = self.is_running
        paused = running and self._pause.is_set()
        return BatchRunSnapshot(
            is_running=running, is_paused=paused, is_stopping=running and self._stop.is_set(),
            pause_reason="user" if paused else "", can_resume=paused and not self._stop.is_set(),
        )

    def start(self, path: Path | TtlDraft, profile: Profile, *, raw_eol: bool = False) -> None:
        if self.is_running:
            raise MacroError("A Tera Term macro is already running.")
        resources = ExitStack()
        try:
            if isinstance(path, TtlDraft):
                label = f"draft in {path.directory}"
                path = _write_snapshot(path, resources)
            else:
                label = str(path)
            check_macro(path, profile)
            self._stop.clear()
            self._pause.clear()
            self._thread = Thread(
                target=self._run, args=(path, profile, label, resources, raw_eol), name="ttl-macro", daemon=True,
            )
            self._thread.start()
        except BaseException:
            self._thread = None
            resources.close()
            raise

    def _run(self, path: Path, profile: Profile, label: str, resources: ExitStack, raw_eol: bool) -> None:
        try:
            with resources:
                self.transport.emit_event(SerialEvent("status", f"Running Tera Term macro: {label}"))
                code = run_macro(path, self.transport, profile, stop=self._stop, pause=self._pause, raw_eol=raw_eol)
            if self._stop.is_set():
                message = "Tera Term macro stopped."
            elif code:
                raise MacroError(f"Tera Term macro exited with code {code}.")
            else:
                message = "Tera Term macro finished."
            self.transport.emit_event(SerialEvent("status", message))
        except Exception as exc:
            self.transport.emit_event(SerialEvent("error", f"Tera Term macro failed: {exc}"))

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.5)

    def pause(self) -> bool:
        self._pause.set()
        return True

    def resume(self) -> bool:
        self._pause.clear()
        return True
