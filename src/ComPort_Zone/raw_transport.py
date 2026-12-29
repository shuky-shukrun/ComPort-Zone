"""Byte-only transport layer underneath :mod:`ComPort_Zone.port_channel`.

A :class:`RawTransport` knows how to open/close a link and move raw bytes
in both directions — nothing else. It has **no** reader thread, no event
queue, no request/response notion. The single owner of a raw transport is
the :class:`~ComPort_Zone.port_channel.PortChannel`. Its worker writes all
payloads and reads solicited VISA replies. For streaming transports a separate
reader thread handles inbound traffic. That single-owner rule is what
makes serial and LAN behave identically and is the foundation of the
structural request/response correlation in the channel above.

Qt-free by design (re-exported through ``core/raw_transport.py``).
"""

from __future__ import annotations

import re
import socket
import sys
import time
from threading import Event, Lock
from typing import Any, Callable, NamedTuple, Protocol

import serial
from serial import SerialException

from .models import LanProfile, SerialProfile, UdpProfile, UsbTmcProfile

# Reader-thread block granularity. ``read()`` blocks at most this long when
# the wire is idle, so the channel's reader stays responsive to shutdown.
# The per-request response timeout lives in the channel, not here.
DEFAULT_READ_TIMEOUT_S = 0.05

FLOW_CONTROL_FLAGS = {
    "None": {"rtscts": False, "xonxoff": False, "dsrdtr": False},
    "RTS/CTS": {"rtscts": True, "xonxoff": False, "dsrdtr": False},
    "XON/XOFF": {"rtscts": False, "xonxoff": True, "dsrdtr": False},
    "DSR/DTR": {"rtscts": False, "xonxoff": False, "dsrdtr": True},
}


class TransportError(Exception):
    """Opening the link failed (bad port, refused connection, …)."""


class ConnectionLost(Exception):
    """The link dropped mid-stream (cable pulled, remote closed, write/read
    error). Raised from :meth:`RawTransport.read`/:meth:`write`; the channel
    turns it into ``closed`` results and notifies its owner."""


class RawTransport(Protocol):
    @property
    def is_open(self) -> bool: ...

    def open(self) -> None:
        """Open the link. Raises :class:`TransportError` on failure."""

    def close(self) -> None:
        """Close the link. Idempotent; never raises."""

    def write(self, data: bytes) -> None:
        """Write all of ``data``. Raises :class:`ConnectionLost` on failure."""

    def read(self) -> bytes:
        """Return bytes received within the internal read timeout (``b""`` on
        a quiet tick). Raises :class:`ConnectionLost` when the link drops."""

    def cancel_read(self) -> None:
        """Unblock a reader currently parked in :meth:`read` so :meth:`close`
        can complete promptly (the Windows COM-close hang guard)."""


class SerialRawTransport:
    """pyserial-backed :class:`RawTransport`."""

    def __init__(
        self, profile: SerialProfile, *, read_timeout: float = DEFAULT_READ_TIMEOUT_S
    ) -> None:
        self._profile = profile
        self._read_timeout = read_timeout
        self._lock = Lock()
        self._port: serial.Serial | None = None

    @property
    def is_open(self) -> bool:
        port = self._port
        return port is not None and port.is_open

    def open(self) -> None:
        profile = self._profile
        flags = FLOW_CONTROL_FLAGS.get(profile.flow_control, FLOW_CONTROL_FLAGS["None"])
        try:
            port = serial.Serial(
                port=profile.port,
                baudrate=profile.baudrate,
                bytesize=profile.bytesize,
                parity=profile.parity,
                stopbits=profile.stopbits,
                timeout=self._read_timeout,
                write_timeout=1,
                **flags,
            )
            port.dtr = profile.dtr
            port.rts = profile.rts
        except (SerialException, ValueError, OSError) as exc:
            raise TransportError(str(exc)) from exc
        with self._lock:
            self._port = port

    def close(self) -> None:
        with self._lock:
            port = self._port
            self._port = None
        if port is None:
            return
        # Unblock a reader parked in read() BEFORE close(). On Windows,
        # closing while a blocking/overlapped read is in flight can hang the
        # calling thread and leave the COM handle held.
        cancel_read = getattr(port, "cancel_read", None)
        if cancel_read is not None:
            try:
                cancel_read()
            except Exception:
                pass
        try:
            port.close()
        except Exception:
            pass

    def write(self, data: bytes) -> None:
        port = self._port
        if port is None or not port.is_open:
            raise ConnectionLost("Serial port is not connected.")
        try:
            port.write(data)
            port.flush()
        except SerialException as exc:
            raise ConnectionLost(str(exc)) from exc

    def read(self) -> bytes:
        port = self._port
        if port is None or not port.is_open:
            raise ConnectionLost("Serial port is not connected.")
        try:
            waiting = port.in_waiting
            return port.read(waiting or 1)
        except SerialException as exc:
            raise ConnectionLost(str(exc)) from exc

    def cancel_read(self) -> None:
        port = self._port
        cancel_read = getattr(port, "cancel_read", None)
        if cancel_read is not None:
            try:
                cancel_read()
            except Exception:
                pass

    # -- serial-only control lines (the channel/client expose these) --------

    def configure_serial(self, baudrate: int, flow_control: str) -> bool:
        """Reconfigure the live handle without dropping the reader or reopening."""
        with self._lock:
            port = self._port
            if port is None or not port.is_open:
                return False
            settings = port.get_settings()
            try:
                port.apply_settings({"baudrate": baudrate, **FLOW_CONTROL_FLAGS[flow_control]})
            except (SerialException, ValueError, OSError):
                port.apply_settings(settings)
                return False
            self._profile.baudrate = baudrate
            self._profile.flow_control = flow_control
            return True

    def set_signal(self, name: str, value: bool) -> bool:
        """Drive DTR/RTS on the live port. Returns True when applied."""
        with self._lock:
            port = self._port
            if port is None or not port.is_open:
                return False
            try:
                setattr(port, name, value)
            except SerialException:
                return False
            setattr(self._profile, name, value)
            return True

    def send_break(self, duration: float) -> bool:
        port = self._port
        if port is None or not port.is_open:
            return False
        try:
            port.send_break(duration)
        except SerialException:
            return False
        return True

    def signal_state(self) -> tuple[bool, bool] | None:
        port = self._port
        if port is None or not port.is_open:
            return None
        try:
            return (bool(port.dtr), bool(port.rts))
        except SerialException:
            return None


class _SocketLike(Protocol):
    def recv(self, size: int) -> bytes: ...
    def sendall(self, data: bytes) -> None: ...
    def close(self) -> None: ...
    def settimeout(self, value: float | None) -> None: ...


SocketFactory = Callable[[tuple[str, int], float], _SocketLike]


def _default_socket_factory(address: tuple[str, int], timeout: float) -> _SocketLike:
    return socket.create_connection(address, timeout=timeout)


class LanRawTransport:
    """TCP-socket-backed :class:`RawTransport`."""

    def __init__(
        self,
        profile: LanProfile,
        *,
        socket_factory: SocketFactory | None = None,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
    ) -> None:
        self._profile = profile
        self._socket_factory = socket_factory or _default_socket_factory
        self._read_timeout = read_timeout
        self._lock = Lock()
        self._socket: _SocketLike | None = None

    @property
    def is_open(self) -> bool:
        return self._socket is not None

    def open(self) -> None:
        profile = self._profile
        if not profile.host.strip() or not 1 <= int(profile.port) <= 65535:
            raise TransportError("TCP host and port are required.")
        connect_timeout = max(profile.timeout_ms, 10) / 1000
        try:
            connection = self._socket_factory(
                (profile.host, int(profile.port)), connect_timeout
            )
            # Decouple the reader tick from the (often larger) connect
            # timeout so shutdown stays responsive.
            connection.settimeout(self._read_timeout)
        except OSError as exc:
            raise TransportError(str(exc)) from exc
        with self._lock:
            self._socket = connection

    def close(self) -> None:
        with self._lock:
            connection = self._socket
            self._socket = None
        if connection is None:
            return
        try:
            connection.close()
        except OSError:
            pass

    def write(self, data: bytes) -> None:
        connection = self._socket
        if connection is None:
            raise ConnectionLost("TCP endpoint is not connected.")
        try:
            connection.sendall(data)
        except OSError as exc:
            raise ConnectionLost(str(exc)) from exc

    def read(self) -> bytes:
        connection = self._socket
        if connection is None:
            raise ConnectionLost("TCP endpoint is not connected.")
        try:
            payload = connection.recv(4096)
        except socket.timeout:
            return b""
        except OSError as exc:
            raise ConnectionLost(str(exc)) from exc
        if not payload:
            raise ConnectionLost("Remote host closed the connection.")
        return payload

    def cancel_read(self) -> None:
        connection = self._socket
        if connection is None:
            return
        # Shut the read half so a parked recv() returns at once.
        shutdown = getattr(connection, "shutdown", None)
        if shutdown is not None:
            try:
                shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


# ----- UDP ------------------------------------------------------------------

# Largest legal IPv4 datagram. Sized so an oversized-datagram error is
# unreachable: on Windows a datagram longer than the recv buffer raises
# WSAEMSGSIZE *and discards the remainder*, where Linux truncates silently.
UDP_MAX_DATAGRAM = 65535


class _DatagramSocketLike(Protocol):
    def recv(self, size: int) -> bytes: ...
    def send(self, data: bytes) -> int: ...
    def close(self) -> None: ...
    def settimeout(self, value: float | None) -> None: ...


UdpSocketFactory = Callable[[tuple[str, int], float], _DatagramSocketLike]


def _disable_udp_conn_reset(sock) -> None:
    """Windows: stop an ICMP port-unreachable from poisoning the socket.

    Without this, a datagram sent to a port nobody is listening on makes the
    *next* recv raise WSAECONNRESET. UDP has no connection, so that is noise.
    ``getattr`` guards both lookups: ``SIO_UDP_CONNRESET`` does not exist off
    Windows, and test doubles have no ``ioctl``.
    """
    ioctl = getattr(sock, "ioctl", None)
    control = getattr(socket, "SIO_UDP_CONNRESET", None)
    if ioctl is None or control is None:
        return
    try:
        ioctl(control, False)
    except OSError:
        pass


def _default_udp_socket_factory(
    address: tuple[str, int], timeout: float
) -> _DatagramSocketLike:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        _disable_udp_conn_reset(sock)
        sock.settimeout(timeout)
        # connect() on a datagram socket performs no network I/O: it just binds
        # an ephemeral local port and installs a peer filter so send/recv work
        # and replies from other hosts are dropped.
        sock.connect(address)
    except OSError:
        sock.close()
        raise
    return sock


class UdpRawTransport:
    """UDP-socket-backed :class:`RawTransport` (client side).

    Mirrors :class:`LanRawTransport`, but datagram semantics change three
    things and each one is a correctness trap if copied across:

    * A zero-length datagram is legal and is **not** end-of-stream.
    * ``ConnectionResetError`` means "an earlier datagram bounced", not
      "the link died" — the peer may simply not be listening yet.
    * ``shutdown()`` does not reliably unblock a parked ``recv`` on a UDP
      socket, so :meth:`cancel_read` uses a flag plus the read tick instead.
    """

    def __init__(
        self,
        profile: UdpProfile,
        *,
        socket_factory: UdpSocketFactory | None = None,
        read_timeout: float = DEFAULT_READ_TIMEOUT_S,
    ) -> None:
        self._profile = profile
        self._socket_factory = socket_factory or _default_udp_socket_factory
        self._read_timeout = read_timeout
        self._lock = Lock()
        self._socket: _DatagramSocketLike | None = None
        self._cancelled = Event()

    @property
    def is_open(self) -> bool:
        return self._socket is not None

    def open(self) -> None:
        profile = self._profile
        if not profile.host.strip() or not 1 <= int(profile.port) <= 65535:
            raise TransportError("UDP host and port are required.")
        try:
            connection = self._socket_factory(
                (profile.host, int(profile.port)), self._read_timeout
            )
            connection.settimeout(self._read_timeout)
        except OSError as exc:
            # Includes socket.gaierror for an unresolvable host.
            raise TransportError(str(exc)) from exc
        self._cancelled.clear()
        with self._lock:
            self._socket = connection

    def close(self) -> None:
        with self._lock:
            connection = self._socket
            self._socket = None
        if connection is None:
            return
        try:
            connection.close()
        except OSError:
            pass

    def write(self, data: bytes) -> None:
        connection = self._socket
        if connection is None:
            raise ConnectionLost("UDP endpoint is not open.")
        try:
            sent = connection.send(data)
        except ConnectionResetError:
            # WSAECONNRESET surfacing on the send side after a prior ICMP
            # port-unreachable. Dropping datagrams is UDP's contract, so this
            # is not a link failure.
            return
        except OSError as exc:
            raise ConnectionLost(str(exc)) from exc
        if sent is not None and sent != len(data):
            # Cannot happen for datagrams; asserted so a stubbed socket that
            # short-writes fails loudly rather than silently truncating.
            raise ConnectionLost(
                f"Short UDP write: sent {sent} of {len(data)} bytes."
            )

    def read(self) -> bytes:
        if self._cancelled.is_set():
            return b""
        connection = self._socket
        if connection is None:
            raise ConnectionLost("UDP endpoint is not open.")
        try:
            payload = connection.recv(UDP_MAX_DATAGRAM)
        except socket.timeout:
            return b""
        except ConnectionResetError:
            # See _disable_udp_conn_reset. Belt and braces: the ioctl is not
            # available on every Windows socket wrapper.
            return b""
        except OSError as exc:
            raise ConnectionLost(str(exc)) from exc
        # NOTE: unlike TCP, an empty payload is a legal zero-length datagram,
        # not a closed peer. Never raise ConnectionLost here.
        return payload

    def cancel_read(self) -> None:
        # No shutdown(): on a UDP socket it typically returns WSAENOTCONN and
        # leaves a parked recv() sitting. A self-pipe wake-up is impossible
        # too, because connect() makes the socket ignore non-peer datagrams.
        # Instead short-circuit the next read and let the in-flight one expire
        # on the read tick (50 ms) — well inside PortChannel.stop()'s 1.5 s join.
        self._cancelled.set()


# PyVISA shares the resource manager across sessions. Close each instrument
# individually. Closing the manager would invalidate other open tabs.
VisaManagerFactory = Callable[[], Any]
_USB_INSTR = re.compile(r"USB\d*::[^:\s]+::[^:\s]+::[^:]+(?:::\d+)?::INSTR", re.I)


def visa_manager():
    try:
        import pyvisa
    except ImportError as exc:
        raise TransportError("Install PyVISA to use USBTMC.") from exc
    try:
        return pyvisa.ResourceManager("@ivi")
    except Exception as exc:
        raise TransportError(f"Cannot load VISA. Install NI-VISA for this system. {exc}") from exc


def list_usbtmc_resources(manager_factory: VisaManagerFactory = visa_manager) -> list[str]:
    try:
        resources = manager_factory().list_resources("USB?*::INSTR")
    except TransportError:
        raise
    except Exception as exc:
        raise TransportError(f"USBTMC discovery failed: {exc}") from exc
    return sorted(name for name in resources if _USB_INSTR.fullmatch(name))


class _UsbIdentity(NamedTuple):
    board: str
    instance: str
    interface: str


def _usb_identity(name: str) -> _UsbIdentity:
    """Match decimal/hex IDs and optional board/interface zero consistently."""
    from pyvisa.rname import ResourceName

    def number(value: str) -> int:
        return int(value, 16 if value.lower().startswith("0x") else 10)

    try:
        usb = ResourceName.from_string(name)
        vendor = number(usb.manufacturer_id)
        product = number(usb.model_code)
        instance = rf"USB\VID_{vendor:04X}&PID_{product:04X}\{usb.serial_number.upper()}"
        return _UsbIdentity(usb.board, instance, usb.usb_interface_number)
    except (ValueError, AttributeError):
        # A driver may accept a spelling that PyVISA cannot parse.
        return _UsbIdentity(name.upper(), "", "")


def _windows_usb_present(instance: str) -> bool | None:
    """Check a precise USB instance even if VISA caches an open resource."""
    if sys.platform != "win32" or not instance:
        return None
    import ctypes

    try:
        node = ctypes.c_ulong()
        # CM_LOCATE_DEVNODE_NORMAL excludes unplugged (phantom) devices.
        status = ctypes.windll.cfgmgr32.CM_Locate_DevNodeW(ctypes.byref(node), instance, 0)
    except (AttributeError, OSError):
        return None
    if status == 0:  # CR_SUCCESS
        return True
    if status == 0x0D:  # CR_NO_SUCH_DEVNODE
        return False
    return None


class UsbTmcRawTransport:
    """One VISA session. Only the channel worker may request a USB IN transfer."""

    PRESENCE_INTERVAL_S = 0.5

    def __init__(self, profile: UsbTmcProfile, manager_factory: VisaManagerFactory = visa_manager):
        self._profile = profile
        self._manager_factory = manager_factory
        self._instrument = None
        self._manager = None

    @property
    def is_open(self) -> bool:
        return self._instrument is not None

    def open(self) -> None:
        name = self._profile.endpoint()
        if not _USB_INSTR.fullmatch(name):
            raise TransportError("Expected a USBTMC VISA resource (USB0::vendor::product::serial::INSTR).")
        if not 1 <= self._profile.timeout_ms <= 60000:
            raise TransportError("USBTMC timeout must be between 1 and 60000 ms.")
        try:
            self._manager = self._manager_factory()
            self._instrument = self._manager.open_resource(name)
            self._instrument.timeout = self._profile.timeout_ms
            self._instrument.read_termination = None  # use USBTMC end-of-message
        except Exception as exc:
            self.close()
            raise TransportError(f"Cannot open {name}: {exc}") from exc

        self._identity = _usb_identity(name)
        self._windows_misses = self._visa_misses = None
        self._next_check = 0.0
        self.check_presence()  # establish which sources can see this instrument

    def _visa_present(self) -> bool | None:
        try:
            resources = self._manager.list_resources("USB?*::INSTR")
            return any(_usb_identity(name) == self._identity for name in resources)
        except Exception:
            # A failed enumeration is inconclusive, including a busy manager.
            return None

    @staticmethod
    def _count_misses(previous: int | None, present: bool | None) -> int | None:
        # Never infer removal from a source that couldn't see this instrument.
        if present is True:
            return 0
        if previous is None:
            return None
        return previous + 1 if present is False else 0

    def check_presence(self) -> None:
        """Confirm removal with two consecutive misses from the same source."""
        if time.monotonic() < self._next_check:
            return
        windows = _windows_usb_present(self._identity.instance)
        self._windows_misses = self._count_misses(self._windows_misses, windows)
        self._visa_misses = self._count_misses(self._visa_misses, self._visa_present())
        self._next_check = time.monotonic() + self.PRESENCE_INTERVAL_S
        if self._windows_misses == 2 or self._visa_misses == 2:
            raise ConnectionLost(f"USBTMC instrument removed: {self._profile.endpoint()}")

    def close(self) -> None:
        instrument, self._instrument = self._instrument, None
        if instrument is not None:
            try:
                instrument.close()
            except Exception:
                pass

    def write(self, data: bytes) -> None:
        try:
            self._instrument.timeout = self._profile.timeout_ms
            if self._instrument.write_raw(data) != len(data):
                raise OSError("Incomplete write")
        except Exception as exc:
            raise ConnectionLost(f"USBTMC write failed: {exc}") from exc

    def read(self, timeout: float | None = None) -> bytes:
        from pyvisa import VisaIOError, constants

        try:
            if timeout is not None:
                self._instrument.timeout = max(1, round(timeout * 1000))
            return self._instrument.read_raw()
        except Exception as exc:
            if isinstance(exc, VisaIOError) and exc.error_code == constants.StatusCode.error_timeout:
                return b""
            raise ConnectionLost(f"USBTMC read failed: {exc}") from exc

    def cancel_read(self) -> None:
        # VISA reads have a finite timeout. The worker closes the session
        # after an in-flight call returns, avoiding a concurrent viClose.
        pass
