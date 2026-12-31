"""Portable TTL routing/host tests. Native tests live in test_ttl_windows."""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from click.testing import CliRunner
from PySide6.QtWidgets import QApplication

from ComPort_Zone.cli.main import cli
from ComPort_Zone.command_editor import CommandFileEditorDialog
from ComPort_Zone.command_editor_core import CommandEditorSources
from ComPort_Zone.command_file_service import CommandFileService, TtlDraft, looks_like_command_file
from ComPort_Zone.control_panel_engine import POLL_CANCELLED, SessionPollDispatcher
from ComPort_Zone.models import SerialProfile
from ComPort_Zone.raw_transport import SerialRawTransport
from ComPort_Zone.terminal_session_controller import TerminalSessionController
from ComPort_Zone.ttl import MacroError, MacroRunner, run_macro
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

    def test_text_cr_uses_active_session_or_script_without_changing_profile(self):
        for setting, raw, expected, source in (
            ("CRLF", False, b"\r\n", "CRLF (session)"),
            ("LF", False, b"\n", "LF (session)"),
            ("CR", False, b"\r", "CR (session)"),
            ("None", False, b"\r", "CR (script, session set to None)"),
            ("LF", True, b"\r", "CR (script)"),
            ("CRLF", True, b"\r", "CR (script)"),
        ):
            with self.subTest(setting=setting, raw=raw):
                self.transport.active_profile = SerialProfile(port="FAKE", line_ending=setting)
                events = []
                host = MacroHost(self.transport, self.profile, self.root, events.append, raw_eol=raw)
                try:
                    host.announce_line_ending()
                    host.collect()
                    self.assertEqual(events[0].message, f"TTL line ending: {source}")
                    self.transport._raw.writes.clear()
                    for payload in (b"Q\r", b"\r", b"a\rb\r", b"a\tb\r", b"Q\r\n", b"Q\n", b"Q", b"\xff\r", b"\0\r"):
                        host._send(payload, binary=False)
                    host._send(b"Q\r", binary=True)
                    self.assertEqual(self.transport._raw.writes, [
                        b"Q" + expected, expected, b"a\rb" + expected, b"a\tb" + expected,
                        b"Q\r\n", b"Q\n", b"Q", b"\xff\r", b"\0\r", b"Q\r",
                    ])
                    self.assertEqual(self.transport.active_profile.line_ending, setting)
                    self.assertEqual(self.profile.line_ending, "CRLF")
                finally:
                    host.close()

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

    def test_saved_run_rejects_missing_or_externally_changed_file(self):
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

    def test_snapshot_lives_until_stop_and_never_enters_batch_parser(self):
        controller = TerminalSessionController(
            self.profile, history_commands=[], parameter_prompt=Mock(), transport=self.transport,
        )
        self.addCleanup(controller.close)
        original = self.root / "saved.TTL"
        original.write_bytes(b"send 'original'")
        draft = TtlDraft("send 'héllo {{name}}'\n", self.root)
        active = threading.Event()
        path_changed = Mock()
        collect = Mock()

        def wait_for_stop(*args, stop, **kwargs):
            active.set()
            stop.wait(4)
            return 0

        def run(script):
            return controller.run_script_text(
                script, source_path=original, set_last_script_path=path_changed, ttl_raw_eol=True,
                collect_parameter_values=collect, parameter_prompt=Mock(),
            )

        with patch("ComPort_Zone.ttl.run_macro", side_effect=wait_for_stop) as native:
            self.assertTrue(run(TtlDraft("  ", self.root)).empty)
            self.assertTrue(run(draft).started)
            try:
                self.assertTrue(active.wait(2))
                self.assertTrue(native.call_args.kwargs["raw_eol"])
                path = native.call_args.args[0]
                self.assertEqual(path.parent, self.root)
                self.assertEqual(path.suffix, ".ttl")
                self.assertNotEqual(path, original)
                self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
                self.assertEqual(CommandFileService().load_text(path), draft.text)
                self.assertTrue(run(draft).busy)
                self.assertEqual(set(self.root.iterdir()), {path, original})
                collect.assert_not_called()
                path_changed.assert_not_called()
            finally:
                controller.stop_script()
        self.assertEqual(list(self.root.iterdir()), [original])
        self.assertEqual(original.read_bytes(), b"send 'original'")

    def test_snapshot_cleanup_on_success_failure_and_startup_error(self):
        runner = MacroRunner(self.transport)
        self.addCleanup(runner.stop)
        folder = self.root / "Drafts"
        draft = TtlDraft("send 'one'", folder)
        with self.assertRaisesRegex(MacroError, "working folder"):
            runner.start(draft, self.profile)
        self.assertFalse(folder.exists())
        with patch("ComPort_Zone.ttl.default_ttl_draft_dir", return_value=folder), \
                patch("ComPort_Zone.ttl.Thread.start", side_effect=RuntimeError("start failed")):
            with self.assertRaisesRegex(RuntimeError, "start failed"):
                runner.start(draft, self.profile)
        self.assertEqual(list(folder.iterdir()), [])
        log = folder / "capture.bin"
        log.write_bytes(b"keep")
        for outcome in (0, 7, MacroError("failed")):
            with self.subTest(outcome=outcome), patch("ComPort_Zone.ttl.run_macro", side_effect=[outcome]) as native:
                runner.start(draft, self.profile)
                runner.stop()
                native.assert_called_once()
                self.assertEqual(list(folder.iterdir()), [log])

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

    def test_ttl_raw_eol_on_cli_runs_and_quick_files(self):
        path = self.root / "probe.ttl"
        path.write_text("sendln 'Q'", encoding="ascii")
        cpz = path.with_suffix(".cpz")
        cpz.write_text("SEND Q", encoding="ascii")
        self.transport.set_ports([{"device": "FAKE"}])
        runner = CliRunner()
        base = ["--config", str(self.root / "settings.json")]
        with patch("ComPort_Zone.cli.commands.run.make_transport", return_value=self.transport) as make, \
                patch("ComPort_Zone.cli.commands.run.runtime_executable"), \
                patch("ComPort_Zone.cli.commands.run.run_macro", return_value=0) as run:
            for command in (["run"], ["files", "run"]):
                for flags in ([], ["--ttl-raw-eol"]):
                    args = base + command + [str(path), "--port", "FAKE", "--line-ending", "LF"] + flags
                    result = runner.invoke(cli, args)
                    self.assertEqual(result.exit_code, 0, result.output)
                    self.assertEqual(run.call_args.kwargs["raw_eol"], bool(flags))
                    self.assertEqual(run.call_args.args[2].line_ending, "LF")
                make.reset_mock()
                result = runner.invoke(cli, base + command + [str(cpz), "--port", "FAKE", "--ttl-raw-eol"])
                self.assertEqual(result.exit_code, 2, result.output)
                self.assertIn(".ttl macros only", result.output)
                make.assert_not_called()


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
                run.assert_called_with(TtlDraft("send 'new'", path.parent), path)
                self.assertTrue(editor.is_dirty())
                self.assertTrue(editor.save())
                validate.assert_not_called()
            editor.new_file()
            editor.setPlainText("HEX 5")
            self.assertTrue(editor.validation_errors())
            self.assertIs(editor.highlighter.document(), editor.editor.document())
