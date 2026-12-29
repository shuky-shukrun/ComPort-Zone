"""Windows DDEML server for the unmodified x64 TTPMACRO 5.7.2.

All DDE handles, callbacks and the message pump live on one thread per run.
See upstream ttmdde.c, ttdde.c, ttddecmnd.h, ttmmsg.h and ttmmain.cpp.
"""

from __future__ import annotations

import ctypes as c
import secrets
import subprocess
import time
from ctypes.wintypes import MSG
from pathlib import Path
from threading import Event

from .host import MacroError, MacroHost

UINT, HANDLE, PTR = c.c_uint, c.c_void_p, c.c_size_t
_CALLBACK = c.WINFUNCTYPE(HANDLE, UINT, UINT, HANDLE, HANDLE, HANDLE, HANDLE, PTR, PTR)
_user = c.WinDLL("user32", use_last_error=True)


def _api(name, result, *args):
    fn = getattr(_user, name)
    fn.argtypes = args
    fn.restype = result
    return fn


class _ConvInfo(c.Structure):
    # CONVINFO in ddeml.h. Only hwndPartner is used, to verify the DDE peer.
    _fields_ = [
        ("cb", UINT), ("user", PTR), ("partner", HANDLE), ("strings", HANDLE * 4),
        ("state", UINT * 5), ("convList", HANDLE), ("context", UINT * 9),
        ("hwnd", HANDLE), ("hwndPartner", HANDLE),
    ]


_initialize = _api("DdeInitializeA", UINT, c.POINTER(UINT), _CALLBACK, UINT, UINT)
_string = _api("DdeCreateStringHandleA", HANDLE, UINT, c.c_char_p, c.c_int)
_register = _api("DdeNameService", HANDLE, UINT, HANDLE, HANDLE, UINT)
_query = _api("DdeQueryConvInfo", UINT, HANDLE, UINT, c.POINTER(_ConvInfo))
_get = _api("DdeGetData", UINT, HANDLE, HANDLE, UINT, UINT)
_create = _api("DdeCreateDataHandle", HANDLE, UINT, HANDLE, UINT, UINT, HANDLE, UINT, UINT)
_advise = _api("DdePostAdvise", UINT, UINT, HANDLE, HANDLE)
_uninitialize = _api("DdeUninitialize", UINT, UINT)
_peek = _api("PeekMessageW", UINT, c.POINTER(MSG), HANDLE, UINT, UINT, UINT)
_dispatch = _api("DispatchMessageW", PTR, c.POINTER(MSG))
_post = _api("PostMessageW", UINT, HANDLE, UINT, PTR, PTR)
_send = _api("SendMessageTimeoutW", PTR, HANDLE, UINT, PTR, HANDLE, UINT, UINT, c.POINTER(PTR))
_thread = _api("GetWindowThreadProcessId", UINT, HANDLE, c.POINTER(UINT))
_popup = _api("GetLastActivePopup", HANDLE, HANDLE)
_control = _api("GetDlgItem", HANDLE, HANDLE, c.c_int)
_enabled = _api("IsWindowEnabled", UINT, HANDLE)

XTYP_CONNECT, XTYP_CONFIRM, XTYP_DISCONNECT = 0x1062, 0x8072, 0x80C2
XTYP_ADVSTART, XTYP_ADVREQ, XTYP_REQUEST, XTYP_EXECUTE = 0x1030, 0x2022, 0x20B0, 0x4050
CF_OEMTEXT, DDE_FACK = 7, 0x8000
WM_DDECOMREADY, WM_COMMAND, WM_GETTEXT = 0x400 + 23, 0x111, 0xD
IDC_PAUSE, IDC_END = 101, 102


def _pid(window: int) -> int:
    pid = UINT()
    _thread(window, c.byref(pid))
    return pid.value


def _text(window: int) -> str:
    buf = c.create_unicode_buffer(512)
    _send(window, WM_GETTEXT, len(buf), buf, 2, 100, None)
    return buf.value


class DdeServer:
    def __init__(self, host: MacroHost, stop: Event, pause: Event, non_interactive: bool):
        self.host = host
        self.stop = stop
        self.pause = pause
        self.paused = False
        self.non_interactive = non_interactive
        self.instance = UINT()
        self.conv = self.hwnd = None
        self.pid = 0
        self.initialized = self.subscribed = False
        self.disconnected_at = self.connect_at = None
        self.error: BaseException | None = None

    def _callback(self, kind, fmt, conv, topic, item, data, _x, _y):
        # Exceptions must never unwind across a ctypes callback. The client
        # ignores NACK on several commands, so latch the first failure and
        # reject all further operations until the pump stops the child.
        try:
            if self.error or self.stop.is_set():
                return 0
            if kind == XTYP_CONNECT:
                return int(not self.conv and topic == self.topic and item == self.service)
            if kind == XTYP_CONFIRM:
                info = _ConvInfo(cb=c.sizeof(_ConvInfo))
                if not _query(conv, 0xFFFFFFFF, c.byref(info)) or _pid(info.hwndPartner) != self.pid:
                    raise MacroError("Unexpected DDE client for this macro.")
                self.conv = conv
                return 0
            if not self.conv or conv != self.conv:
                return 0
            if kind == XTYP_DISCONNECT:
                self.disconnected_at = time.monotonic()
                self.subscribed = False
                return 0
            if topic != self.topic:
                return 0
            if kind == XTYP_EXECUTE:
                n = _get(data, None, 0, 0)
                if not 0 < n <= 65536:
                    raise MacroError("Invalid DDE command size.")
                buf = c.create_string_buffer(n)
                if _get(data, buf, n, 0) != n:
                    raise MacroError("Incomplete DDE command.")
                self._execute(buf.raw.rstrip(b"\0"))
                return DDE_FACK
            if not self.hwnd or fmt != CF_OEMTEXT:
                return 0
            if kind == XTYP_ADVSTART and item == self.data:
                self.subscribed = True
                return 1
            if kind in (XTYP_ADVREQ, XTYP_REQUEST):
                if item == self.data:
                    payload = self.host.rx.take()
                elif item == self.param:
                    payload = self.host.param + b"\0"
                else:
                    return 0
                handle = _create(self.instance, payload, len(payload), 0, item, fmt, 0)
                if not handle:
                    raise MacroError("Could not supply DDE data.")
                return handle
        except BaseException as exc:
            self.error = exc
        return 0

    def _ready(self) -> None:
        if not _post(self.hwnd, WM_DDECOMREADY, int(self.host.connected), 0):
            raise MacroError("Cannot notify the Tera Term macro of connection state.")

    def _execute(self, command: bytes) -> None:
        op = command[:1]
        if op == b" ":
            window = int(command[1:9], 16)
            if self.hwnd or _pid(window) != self.pid:
                raise MacroError("Invalid Tera Term macro window.")
            self.hwnd = window
            self._ready()
        elif op == b"/" and self.hwnd and self.subscribed:
            self.initialized = True
        elif not self.initialized:
            raise MacroError("Incomplete Tera Term DDE handshake.")
        elif op == b"+":
            # TTLConnect enters its sleep state *after* the synchronous DDE
            # transaction returns. A notification inside that transaction is lost.
            self.connect_at = time.monotonic() + 0.025
        else:
            self.host.collect()
            self.host.execute(command)
            if op == b",":
                self._ready()

    def _check_window(self) -> None:
        if not self.hwnd or self.disconnected_at:
            return
        popup = _popup(self.hwnd)
        if popup and popup != self.hwnd and _pid(popup) == self.pid:
            # A native parser/runtime error otherwise opens a modal dialog and
            # can still exit zero. Read only the diagnostic and location.
            message = _control(popup, 201)
            if message and _control(popup, 605):
                raise MacroError(f"{_text(_control(popup, 202))} {_text(message)}")
            if self.non_interactive and not _enabled(self.hwnd):
                raise MacroError("Tera Term requested a dialog in non-interactive mode.")
        if self.initialized and self.pause.is_set() != self.paused:
            button = _control(self.hwnd, IDC_PAUSE)
            before = _text(button)
            if not before or not _send(self.hwnd, WM_COMMAND, IDC_PAUSE, None, 2, 250, None):
                raise MacroError("Tera Term did not acknowledge Pause/Resume.")
            if before == _text(button):
                raise MacroError("Tera Term did not change its pause state.")
            self.paused = not self.paused
            self.host.notify_pause(self.paused)

    def _pump(self, child: subprocess.Popen) -> int:
        msg = MSG()
        deadline = time.monotonic() + 10
        while True:
            for _ in range(64):
                if not _peek(c.byref(msg), None, 0, 0, 1):
                    break
                _dispatch(c.byref(msg))
                if self.error or self.stop.is_set():
                    break
            if self.error:
                raise self.error
            if self.stop.is_set():
                return 0
            self.host.collect()
            code = child.poll()
            if code is not None:
                if not self.initialized:
                    raise MacroError(f"Tera Term exited before initialization (exit {code}).")
                return code
            now = time.monotonic()
            if self.disconnected_at:
                if now - self.disconnected_at > 0.5:
                    raise MacroError("Tera Term DDE link closed before exit (unlink is unsupported).")
                self.stop.wait(0.004)
                continue
            if not self.initialized and now > deadline:
                raise MacroError("Timed out establishing the Tera Term DDE link.")
            self._check_window()
            if self.connect_at and now >= self.connect_at:
                self.connect_at = None
                self.host.reconnect()
                self._ready()
            if self.subscribed and self.host.rx.ready():
                if not _advise(self.instance, self.topic, self.data):
                    raise MacroError("Tera Term RX notification failed.")
            self.stop.wait(0.004)

    def run(self, exe: Path, path: Path) -> int:
        callback = _CALLBACK(self._callback)  # keep alive through DdeUninitialize
        rc = _initialize(c.byref(self.instance), callback, 0, 0)
        if rc:
            raise MacroError(f"DDE initialization failed (0x{rc:04X}).")
        try:
            topic = secrets.token_hex(4).upper()
            strings = [b"TERATERM", topic.encode(), b"DATA", b"PARAM"]
            handles = [_string(self.instance, name, 1004) for name in strings]
            self.service, self.topic, self.data, self.param = handles
            if not all(handles) or not _register(self.instance, self.service, None, 1):
                raise MacroError("Cannot register the Tera Term DDE service.")
            if self.stop.is_set():
                return 0
            child = subprocess.Popen([str(exe), f"/D={topic}", "/V", str(path)], cwd=exe.parent)
            try:
                self.pid = child.pid
                return self._pump(child)
            finally:
                if child.poll() is None:
                    if self.hwnd and _pid(self.hwnd) == child.pid:
                        _post(self.hwnd, WM_COMMAND, IDC_END, 0)
                    try:
                        child.wait(timeout=0.3)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
        finally:
            _uninitialize(self.instance)
