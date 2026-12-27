"""Exercise the real channel and VISA adapter without a driver or instrument."""

import unittest
from threading import Event
from unittest.mock import Mock, patch

from pyvisa import VisaIOError, constants

from ComPort_Zone.models import UsbTmcProfile
from ComPort_Zone.port_channel import CANCELLED, CLOSED, TIMEOUT, DatagramMatcher
from ComPort_Zone.raw_transport import (
    ConnectionLost, TransportError, UsbTmcRawTransport, list_usbtmc_resources,
)
from ComPort_Zone.usbtmc_core import UsbTmcClient

RESOURCE = "USB0::0x1234::0x5678::SN123::INSTR"


class UsbTmcTests(unittest.TestCase):
    def setUp(self):
        self.windows_present = self.enterContext(
            patch("ComPort_Zone.raw_transport._windows_usb_present", return_value=None)
        )
        self.manager = Mock()
        self.manager.list_resources.return_value = [RESOURCE]
        self.instrument = self.manager.open_resource.return_value
        self.instrument.write_raw.side_effect = len
        self.client = UsbTmcClient(lambda: self.manager)
        self.monitor = self.client.subscribe_monitor()
        self.addCleanup(self.client.disconnect)

    def connect(self, **kwargs):
        self.assertTrue(self.client.connect(UsbTmcProfile(resource=RESOURCE, **kwargs)))
        self.manager.open_resource.assert_called_once_with(RESOURCE)

    def test_ivi_discovery_filters_other_kinds_and_does_not_close_shared_manager(self):
        self.manager.list_resources.return_value = [
            "ASRL1::INSTR", "USB0::1::2::X::RAW", RESOURCE, "USB0::1::2::SN::0::INSTR",
        ]
        with patch("pyvisa.ResourceManager", return_value=self.manager) as factory:
            self.assertEqual(list_usbtmc_resources(), [RESOURCE, "USB0::1::2::SN::0::INSTR"])
        factory.assert_called_once_with("@ivi")
        self.manager.list_resources.assert_called_once_with("USB?*::INSTR")
        self.manager.close.assert_not_called()

    def test_missing_driver_is_actionable(self):
        with patch("pyvisa.ResourceManager", side_effect=OSError("missing")):
            with self.assertRaisesRegex(TransportError, "NI-VISA"):
                list_usbtmc_resources()
            self.assertFalse(UsbTmcClient().connect(UsbTmcProfile(resource=RESOURCE)))

    def test_reject_other_resources_and_cleanup_failed_open(self):
        for name in ("", "ASRL1::INSTR", "USB0::1::2::X::RAW"):
            self.assertFalse(self.client.connect(UsbTmcProfile(resource=name)))
        self.manager.open_resource.assert_not_called()
        self.manager.open_resource.side_effect = OSError("busy")
        self.assertFalse(self.client.connect(UsbTmcProfile(resource=RESOURCE)))
        self.assertIn("busy", self.client.last_error)
        self.assertFalse(self.client.is_connected)

    def test_write_only_and_hex_preserve_bytes_without_idle_reads(self):
        self.connect()
        self.assertTrue(self.client.send_text('DISP:TEXT "?"', "CRLF").result(1).ok)
        self.assertTrue(self.client.send_bytes(b"\xff\x00?").result(1).ok)
        self.assertEqual([c.args[0] for c in self.instrument.write_raw.call_args_list],
                         [b'DISP:TEXT "?"\r\n', b"\xff\x00?"])
        self.instrument.read_raw.assert_not_called()
        self.client.disconnect()
        self.instrument.close.assert_called_once()
        self.manager.close.assert_not_called()

    def test_scpi_and_explicit_queries_serialize_complete_messages(self):
        self.connect(timeout_ms=800)
        order = []
        self.instrument.write_raw.side_effect = lambda data: order.append(data) or len(data)
        self.instrument.read_raw.side_effect = lambda: order.append(self.instrument.timeout) or b"X\nY\xff"
        first = self.client.send_text("*IDN?")
        second = self.client.send_text("CONF;:MEAS? 1", source="batch")
        third = self.client.query_bytes(b"\x00", matcher=DatagramMatcher(), timeout=0.25, source="control_panel")
        for sent in (first, second, third):
            self.assertEqual(sent.result(1).response, b"X\nY\xff")
        self.assertEqual(order, [b"*IDN?\n", 800, b"CONF;:MEAS? 1\n", 800, b"\x00", 250])
        events = []
        while not self.monitor.empty():
            events.append(self.monitor.get_nowait())
        self.assertEqual([event.source for event in events if event.kind == "rx"],
                         ["", "batch", "control_panel"])

    def test_timeout_does_not_disconnect_or_steal_next_response(self):
        self.connect(read_after_write=True)
        self.instrument.read_raw.side_effect = [
            VisaIOError(constants.StatusCode.error_timeout), b"ok",
        ]
        self.assertEqual(self.client.send_text("STATUS").result(1).status, TIMEOUT)
        self.assertTrue(self.client.is_connected)
        self.assertEqual(self.client.send_text("STATUS").result(1).response, b"ok")

    def test_short_write_fails_without_reading(self):
        self.connect()
        self.instrument.write_raw.side_effect = lambda data: len(data) - 1
        result = self.client.send_text("*IDN?").result(1)
        self.assertEqual(result.status, CLOSED)
        self.assertIn("Incomplete write", result.error)
        self.instrument.read_raw.assert_not_called()

    def test_disconnect_during_write_does_not_start_read(self):
        entered, release, closed = Event(), Event(), Event()
        self.connect()

        def write(data):
            entered.set()
            release.wait(2)
            return len(data)

        self.instrument.write_raw.side_effect = write
        self.instrument.close.side_effect = closed.set
        sent = self.client.send_text("*IDN?")
        try:
            self.assertTrue(entered.wait(1))
            self.client.disconnect()
            self.assertEqual(sent.result(1).status, CANCELLED)
        finally:
            release.set()
        self.assertTrue(closed.wait(1))
        self.instrument.read_raw.assert_not_called()

    def test_idle_removal_closes_session_without_instrument_io(self):
        self.enterContext(patch.object(UsbTmcRawTransport, "PRESENCE_INTERVAL_S", 0.01))
        closed = Event()
        self.instrument.close.side_effect = closed.set
        self.connect()
        self.manager.list_resources.return_value = [RESOURCE.replace("SN123", "SN456")]
        self.assertTrue(closed.wait(2))
        self.assertFalse(self.client.is_connected)
        self.instrument.write_raw.assert_not_called()
        self.instrument.read_raw.assert_not_called()
        self.client.disconnect()
        self.instrument.close.assert_called_once()
        self.manager.close.assert_not_called()
        events = []
        while not self.monitor.empty():
            events.append(self.monitor.get_nowait())
        self.assertEqual([e.message for e in events if e.kind == "connection"],
                         ["connected", "disconnected"])
        self.assertTrue(any(e.kind == "error" and "removed" in e.message for e in events))

    def open_raw(self):
        raw = UsbTmcRawTransport(UsbTmcProfile(resource=RESOURCE), lambda: self.manager)
        raw.PRESENCE_INTERVAL_S = 0
        raw.open()
        self.addCleanup(raw.close)
        return raw

    def test_windows_removal_detected_while_visa_still_lists_session(self):
        self.windows_present.return_value = True
        raw = self.open_raw()
        self.windows_present.assert_called_with(r"USB\VID_1234&PID_5678\SN123")
        self.windows_present.return_value = False
        raw.check_presence()
        with self.assertRaisesRegex(ConnectionLost, "removed"):
            raw.check_presence()

    def test_failed_scans_transient_misses_and_equivalent_names_keep_session(self):
        raw = self.open_raw()
        alias = "USB::4660::22136::sn123::0::INSTR"
        self.manager.list_resources.side_effect = [
            [], OSError("busy"), [], [alias], [], [RESOURCE], [],
        ]
        for _ in range(7):
            raw.check_presence()
        self.assertTrue(raw.is_open)

    def test_manually_opened_resource_never_seen_in_discovery_stays_open(self):
        self.manager.list_resources.return_value = []
        self.windows_present.return_value = False
        raw = self.open_raw()
        for _ in range(3):
            raw.check_presence()
        self.assertTrue(raw.is_open)

    def test_unplug_fails_query_and_closes_session(self):
        self.connect()
        self.instrument.read_raw.side_effect = OSError("unplugged")
        result = self.client.send_text("*IDN?").result(1)
        self.assertEqual(result.status, CLOSED)
        self.assertFalse(self.client.is_connected)
        self.client.disconnect()
        self.instrument.close.assert_called_once()

    def test_disconnect_during_read_cancels_queue_and_defers_close(self):
        entered, release, closed = Event(), Event(), Event()
        self.connect()

        def read():
            entered.set()
            release.wait(2)
            return b"late"

        self.instrument.read_raw.side_effect = read
        self.instrument.close.side_effect = closed.set
        first = self.client.send_text("*IDN?")
        self.assertTrue(entered.wait(1))
        second = self.client.send_text("NEXT?")
        try:
            self.client.disconnect()
            self.assertEqual(first.result(1).status, CANCELLED)
            self.assertEqual(second.result(1).status, CANCELLED)
            self.assertFalse(closed.is_set())
        finally:
            release.set()
        self.assertTrue(closed.wait(1))
        self.instrument.write_raw.assert_called_once()
