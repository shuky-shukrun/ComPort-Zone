"""Portable TTL routing/host tests. Native tests live in test_ttl_windows."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from click.testing import CliRunner
from PySide6.QtWidgets import QApplication

from ComPort_Zone.cli.main import cli
from ComPort_Zone.command_editor import CommandFileEditorDialog
from ComPort_Zone.command_editor_core import CommandEditorSources
from ComPort_Zone.command_file_service import CommandFileService, looks_like_command_file
from ComPort_Zone.control_panel_engine import POLL_CANCELLED, SessionPollDispatcher
from ComPort_Zone.models import SerialProfile
from ComPort_Zone.raw_transport import SerialRawTransport
from ComPort_Zone.terminal_session_controller import TerminalSessionController
from ComPort_Zone.ttl import MacroError, run_macro
from ComPort_Zone.ttl.host import MacroHost, ReceiveBuffer, decode_send
from tests.fakes.fake_serial_transport import FakeSerialTransport
from tests.test_control_panel_engine import make_entry, make_request


class MacroHostTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.transport = FakeSerialTransport()
        self.addCleanup(self.transport.channel.stop)
        self.profile = SerialProfile(port="FAKE")
        self.transport.connect(self.profile)
        self.host = MacroHost(self.transport, self.profile, self.root)
        self.addCleanup(self.host.close)

    def test_native_binary_frame_and_malformed_lengths(self):
        frame = bytes.fromhex("01 01 01 01 01 01 06 01 01 01 02 ff 0d 01 01 01 01")
        self.host.execute(b"b" + frame)
        self.assertEqual(self.transport._raw.writes, [b"\0\1\xff\r\0"])
        for bad in (frame[:-1], frame[1:], frame + b"\1", frame + b"\2", b""):
            with self.subTest(bad=bad), self.assertRaises(MacroError):
                decode_send(bad)

    def test_sync_budget_applies_to_escaped_bytes_and_resumes(self):
        rx = ReceiveBuffer()
        rx.feed(b"\0\1\xff")
        rx.credit = 1
        self.assertTrue(rx.ready())
        self.assertEqual(rx.take(), b"\0")
        self.assertFalse(rx.ready())
        rx.credit = 4
        self.assertEqual(rx.take(), b"\1\1\1\2\0")
        self.assertFalse(rx.ready())
        rx.credit = None
        self.assertEqual(rx.take(), b"\xff\0")
        self.assertFalse(rx.ready())

    def test_no_ack_for_unknown_operation_loss_or_failed_write(self):
        with self.assertRaisesRegex(MacroError, "settitle"):
            self.host.execute(b"AA")
        self.transport._raw.fail_next_write()
        with self.assertRaisesRegex(MacroError, "TX failed"):
            self.host.execute(b"c" + bytes.fromhex("01 01 01 01 01 01 02 58 01 01"))
        with self.assertRaisesRegex(MacroError, "Connection lost"):
            self.host.collect()

    def test_connection_and_serial_configuration_use_existing_adapter(self):
        self.transport.configure_serial = Mock(return_value=True)
        for cmd in (b"!0", b"LL", b"!1", b"MM", b"==", b"!9600", b"KK", b"!2", b"ZZ"):
            self.host.execute(cmd)
        self.assertFalse(self.transport.rts)
        self.assertTrue(self.transport.dtr)
        self.assertEqual(self.transport.break_count, 1)
        self.transport.configure_serial.assert_called_with(9600, "RTS/CTS")
        self.host.execute(b",,")
        self.host.execute(b"!different-host /C=9")
        self.host.reconnect()
        self.assertEqual(self.transport.connect_calls[-1].port, "FAKE")
        self.assertEqual(self.transport.connect_calls[-1].baudrate, 9600)
        self.assertEqual(self.profile.baudrate, 115200)

    def test_live_serial_settings_are_applied_without_reopening(self):
        raw = SerialRawTransport(self.profile)
        port = Mock(is_open=True)
        raw._port = port
        self.assertTrue(raw.configure_serial(9600, "XON/XOFF"))
        port.apply_settings.assert_called_once_with(
            {"baudrate": 9600, "xonxoff": True, "rtscts": False, "dsrdtr": False}
        )
        port.close.assert_not_called()

    def test_poll_worker_rejects_queued_traffic_while_macro_owns_stream(self):
        dispatcher = SessionPollDispatcher(transport=self.transport)
        dispatcher.start()
        self.addCleanup(dispatcher.stop)
        with self.transport.poll_lock:
            req = make_request(make_entry("volts"))
            self.assertTrue(dispatcher.submit(req))
            self.assertEqual(req.result_queue.get(timeout=1).status, POLL_CANCELLED)
        self.assertEqual(self.transport._raw.writes, [])

    def test_no_unsaved_or_missing_file_execution(self):
        path = self.root / "absent.ttl"
        with self.assertRaisesRegex(MacroError, "Save"):
            run_macro(path, self.transport, self.profile)
        path.write_text("send 'original'")
        controller = TerminalSessionController(
            self.profile, history_commands=[], parameter_prompt=Mock(), transport=self.transport,
        )
        self.addCleanup(controller.close)
        with self.assertRaisesRegex(MacroError, "Save or reload"):
            controller.run_script_text(
                "send 'edited'", source_path=path, set_last_script_path=Mock(),
                collect_parameter_values=Mock(), parameter_prompt=Mock(),
            )

    def test_cli_never_parses_ttl_as_batch_or_opens_port_without_runtime(self):
        path = self.root / "probe.TtL"
        path.write_bytes(b"HEX 5\n{{not_a_parameter}}\xff")
        runner = CliRunner()
        with patch("ComPort_Zone.cli.commands.run.make_transport") as make, \
                patch.dict("os.environ", {"CPZ_TTL_RUNTIME": str(self.root)}):
            result = runner.invoke(cli, ["run", str(path), "--port", "FAKE"])
            self.assertEqual(result.exit_code, 1, result.output)
            self.assertIn("runtime", result.output)
            make.assert_not_called()
        result = runner.invoke(cli, ["validate", str(path)])
        self.assertEqual(result.exit_code, 2)
        self.assertIn("unavailable for TTL", result.output)


class MacroEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def test_ttl_skips_cpz_validation_until_switching_back_to_cpz(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.TTL"
            self.assertTrue(looks_like_command_file(path))
            CommandFileService().save_text(path, "sendln 'héllo'\n; {{name}}\n")
            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            run = Mock()
            with patch.object(CommandEditorSources, "validation_issues", return_value=[]) as validate:
                editor = CommandFileEditorDialog(sources=CommandEditorSources(), path=path, run_callback=run)
                self.addCleanup(editor.deleteLater)
                self.qt.processEvents()
                self.assertIsNone(editor.highlighter.document())
                self.assertFalse(editor.validation_errors())
                self.assertIn("Tera Term", editor.status_summary())
                editor.run_buffer()
                run.assert_called_once_with(editor.text(), path)
                editor.setPlainText("send 'new'")
                editor.run_buffer()
                self.assertEqual(run.call_count, 1)
                self.assertIn("Save", editor.status_label.text())
                self.assertTrue(editor.save())
                validate.assert_not_called()
            editor.new_file()
            editor.setPlainText("HEX 5")
            self.assertTrue(editor.validation_errors())
            self.assertIs(editor.highlighter.document(), editor.editor.document())
