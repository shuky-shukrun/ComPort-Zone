"""Opt-in by installation: run real TTPMACRO, never a physical device."""

import _thread
import json
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from click.testing import CliRunner
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu

from ComPort_Zone import app
from ComPort_Zone.cli.main import cli
from ComPort_Zone.control_panel_engine import POLL_CANCELLED, POLL_OK, SessionPollDispatcher
from ComPort_Zone.models import LanProfile, QuickFile, SerialProfile
from ComPort_Zone.ttl import MacroError, MacroRunner, run_macro, runtime_directory
from ComPort_Zone.transports import LanTransportAdapter
from tests.fakes.fake_serial_transport import FakeSerialTransport
from tests.test_control_panel_engine import make_entry, make_request
from tests.test_repl_dispatcher import _Harness

NATIVE = sys.platform == "win32" and (runtime_directory() / "ttpmacro.exe").is_file()


def wait_for(predicate, *, timeout=6, qt=None):
    # After other widget tests the main thread can own Windows message
    # windows. Keep dispatching while TTPMACRO establishes its DDE link.
    qt = qt or QApplication.instance()
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise AssertionError("Timed out waiting for macro activity")
        if qt:
            qt.processEvents()
        time.sleep(0.01)


def wait_for_readable(sock):
    wait_for(lambda: select.select([sock], [], [], 0)[0], timeout=sock.gettimeout())


@unittest.skipUnless(NATIVE, "Install the pinned Tera Term macro runtime to run Windows DDE tests")
class NativeMacroTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "original macro.TTL"
        self.profile = SerialProfile(port="FAKE")
        self.fake = self.new_device()

    def new_device(self):
        fake = FakeSerialTransport()
        self.addCleanup(fake.channel.stop)
        fake.connect(self.profile)
        return fake

    def script(self, text):
        self.path.write_text(text, encoding="utf-8-sig")
        return self.path

    def execute(self, text, *, raw_eol=False):
        stop = threading.Event()
        watchdog = threading.Timer(8, stop.set)
        watchdog.start()
        try:
            result = run_macro(
                self.script(text), self.fake, self.profile, stop=stop, non_interactive=True, raw_eol=raw_eol,
            )
            self.assertFalse(stop.is_set(), "macro hung")
            return result
        finally:
            watchdog.cancel()

    def test_real_macro_line_endings_and_crlf_only_device(self):
        query = b"SYST:ERR?\r\n"
        self.fake._raw.set_responder(lambda data: b'0,"No error"\r\n' if data == query else None)
        self.assertEqual(self.execute("""
timeout = 2
sendln 'SYST:ERR?'
waitln '0,"No error"'
if result <> 1 setexitcode 11
sendln
send 'Q' #13
sendtext 'T' #13
send 'Q' #10
send 'Q' #13#10
sendbinary 'Q' 13
end
"""), 0)
        self.assertEqual(self.fake._raw.writes, [query, b"\r\n", b"Q\r\n", b"T\r\n", b"Q\n", b"Q\r\n", b"Q\r"])
        self.assertEqual(self.execute("sendln 'Q'\nsend 'T' #13\nend", raw_eol=True), 0)
        self.assertEqual(self.fake._raw.writes[-2:], [b"Q\r", b"T\r"])

    def test_sync_regex_lines_timeout_flush_include_and_binary_log(self):
        (self.root / "nested.ttl").write_text("send 'INCLUDED'\n", encoding="ascii")
        self.fake.queue_response(b"\0\1\xffPONG\r\nvalue=42\r\nline two\r\nstale")
        self.fake.queue_response(b"match-98\r\n")
        result = self.execute("""
testlink
if result <> 2 setexitcode 11
connect '/C=77'
if result <> 2 setexitcode 12
timeout = 1
setsync 1
logopen 'capture.bin' 1 0
if result <> 0 setexitcode 13
loginfo currentlog
if result <> 1 setexitcode 20
sendln 'PING'
waitln 'other' 'PONG'
if result <> 2 setexitcode 14
recvln
strcompare inputstr 'value=42'
if result <> 0 setexitcode 15
recvln
strcompare inputstr 'line two'
if result <> 0 setexitcode 16
flushrecv
logpause
logwrite 'mark'
timeout = 0
mtimeout = 100
wait 'stale'
if result <> 0 setexitcode 17
timeout = 1
sendbinary 0 1 255 13 10 0
waitregex 'wrong' 'match-([0-9][0-9])'
if result <> 2 setexitcode 18
strcompare groupmatchstr1 '98'
if result <> 0 setexitcode 19
setsync 0
logstart
logclose
loginfo currentlog
if result <> -1 setexitcode 21
include 'nested.ttl'
for i 1 2
  send 'héllo'
next
end
""")
        self.assertEqual(result, 0)
        self.assertEqual(self.fake._raw.writes, [
            b"PING\r\n", b"\0\1\xff\r\n\0", b"INCLUDED", "héllo".encode(), "héllo".encode(),
        ])
        self.assertEqual(
            (self.root / "capture.bin").read_bytes(), b"\0\1\xffPONG\r\nvalue=42\r\nline two\r\nstalemark"
        )
        self.assertEqual(len(self.fake.connect_calls), 1)
        self.assertTrue(self.fake.is_connected)

    def test_status_reconnect_and_signals(self):
        self.fake.configure_serial = Mock(return_value=True)
        self.assertEqual(self.execute("""
disconnect 0
testlink
if result <> 1 setexitcode 1
connect 'some-other-host'
if result <> 2 setexitcode 2
setdtr 0
setrts 0
sendbreak
setbaud 9600
setflowctrl 2
send 'OK'
end
"""), 0)
        self.assertEqual(self.fake.disconnect_calls, 1)
        self.assertEqual(self.fake.connect_calls, [self.profile, self.profile])
        self.assertEqual(self.fake.signal_state(), (False, False))
        self.assertEqual(self.fake.break_count, 1)
        self.fake.configure_serial.assert_called_with(9600, "RTS/CTS")
        self.assertEqual(self.fake._raw.writes, [b"OK"])

    def test_sync_transfers_multiple_ring_buffers_across_a_split_match(self):
        self.fake.queue_response(b"X" * 32766 + b"FINISHED")
        self.assertEqual(self.execute("""
setsync 1
timeout = 3
send 'read'
wait 'FINISHED'
if result <> 1 setexitcode 41
end
"""), 0)

    def test_failed_connect_sets_result_without_switching_endpoint(self):
        self.fake.disconnect()
        self.fake.connect_returns = False
        self.assertEqual(self.execute("""
testlink
if result <> 1 setexitcode 31
connect '/C=77'
if result <> 1 setexitcode 32
end
"""), 0)
        self.assertEqual(self.fake.connect_calls[-1].port, "FAKE")
        self.assertFalse(self.fake.is_connected)

    def test_tcp_reconnect_stays_on_the_original_session(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(5)
            profile = LanProfile(host="127.0.0.1", port=listener.getsockname()[1])
            transport = LanTransportAdapter()
            self.addCleanup(transport.disconnect)
            self.assertTrue(transport.connect(profile))
            first, _ = listener.accept()
            with first:
                first.settimeout(5)
                runner = MacroRunner(transport)
                self.addCleanup(runner.stop)
                runner.start(self.script("""
disconnect 0
connect '127.0.0.1:1'
gethostname namevar
send namevar
end
"""), profile)
                wait_for_readable(first)
                self.assertEqual(first.recv(1), b"")
            second, _ = listener.accept()
            with second:
                second.settimeout(5)
                self.assertEqual(second.recv(64), b"127.0.0.1")
                wait_for(lambda: not runner.is_running)
                self.assertTrue(transport.is_connected)
                transport.disconnect()

    def test_cli_udp(self):
        self.script("timeout=2\nsendbinary 0 255\nwait 'OK'\nif result <> 1 setexitcode 7")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as device:
            device.bind(("127.0.0.1", 0))
            device.settimeout(5)
            args = [
                sys.executable, "-m", "ComPort_Zone", "--config", str(self.root / "settings.json"),
                "run", str(self.path), "--udp-host", "127.0.0.1", "--udp-port", str(device.getsockname()[1]),
            ]
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                try:
                    wait_for_readable(device)
                    data, remote = device.recvfrom(128)
                    self.assertEqual(data, b"\0\xff")
                    device.sendto(b"OK", remote)
                    out, err = proc.communicate(timeout=6)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn(b"OK", out)

    def test_native_errors_and_exit_code(self):
        self.assertEqual(self.execute("setexitcode 37\nend"), 37)
        with self.assertRaisesRegex(MacroError, "Unknown command"):
            self.execute("invalidxyz")
        with self.assertRaisesRegex(MacroError, "clearscreen"):
            self.execute("clearscreen 0\nsend 'must not run'")
        with self.assertRaisesRegex(MacroError, "non-interactive"):
            self.execute("messagebox 'Test' 'Test'\nsend 'must not run'")
        self.assertEqual(self.fake._raw.writes, [])

    def test_poll_in_flight_finishes_before_macro_and_polling_recovers(self):
        dispatcher = SessionPollDispatcher(transport=self.fake)
        dispatcher.start()
        self.addCleanup(dispatcher.stop)
        runner = MacroRunner(self.fake)
        self.addCleanup(runner.stop)
        first = make_request(make_entry("first", timeout_ms=2000))
        self.assertTrue(dispatcher.submit(first))
        wait_for(lambda: self.fake._raw.writes)
        runner.start(self.script("send 'ready'\nwait 'release'"), self.profile)
        time.sleep(0.1)
        self.assertEqual(len(self.fake._raw.writes), 1)
        self.fake._raw.feed_inbound(b"1\r\n")
        self.assertEqual(first.result_queue.get(timeout=2).status, POLL_OK)
        wait_for(lambda: len(self.fake._raw.writes) == 2)
        during = make_request(make_entry("during"))
        self.assertTrue(dispatcher.submit(during))
        self.assertEqual(during.result_queue.get(timeout=1).status, POLL_CANCELLED)
        self.fake._raw.feed_inbound(b"release")
        wait_for(lambda: not runner.is_running)
        after = make_request(make_entry("after"))
        self.fake.queue_response(b"2\r\n")
        self.assertTrue(dispatcher.submit(after))
        self.assertEqual(after.result_queue.get(timeout=1).status, POLL_OK)
        self.assertEqual(self.fake.sent_sources, ["control_panel", "ttl", "control_panel"])

    def test_cli_exit_and_interrupt_cleanup(self):
        runner = CliRunner()
        self.fake.set_ports([{"device": "FAKE"}])
        args = ["--config", str(self.root / "config.json"), "run", str(self.path), "--port", "FAKE"]
        with patch("ComPort_Zone.cli.commands.run.make_transport", return_value=self.fake):
            self.script("setexitcode 37\nend")
            result = runner.invoke(cli, args)
            self.assertEqual(result.exit_code, 37, result.output)
            self.assertIn("code 37", result.output)
            self.script("timeout=3\nsend 'ready'\nwait 'no answer'\nsend 'late'")
            interrupt = threading.Timer(0.1, _thread.interrupt_main)
            self.addCleanup(interrupt.cancel)
            self.fake._raw.set_responder(lambda _: interrupt.start())
            result = runner.invoke(cli, args)
            self.assertEqual(result.exit_code, 130, result.output)
            self.assertEqual(self.fake._raw.writes, [b"ready"])
            self.assertFalse(self.fake.is_connected)
            self.assertFalse(self.fake.poll_lock.locked())
            self.assertFalse(self.fake._hub._subscribers)

    def test_parallel_topics_loss_and_wait_cancellation(self):
        second = self.new_device()
        devices = [self.fake, second]
        runners = [MacroRunner(device) for device in devices]
        self.script("send 'START'\nwait 'release'\nsend 'DONE'\nwait 'forever'")
        queues = []
        for runner, device in zip(runners, devices):
            self.addCleanup(runner.stop)
            queues.append(device.subscribe_monitor())
            runner.start(self.path, self.profile)
        wait_for(lambda: all(d._raw.writes for d in devices))
        second._raw.feed_inbound(b"release")
        wait_for(lambda: len(second._raw.writes) == 2)
        self.fake._raw.drop_connection()
        wait_for(lambda: not runners[0].is_running)
        self.assertTrue(any("Connection lost" in e.message and e.kind == "error"
                            and "macro failed" in e.message for e in queues[0].queue))
        self.assertEqual(self.fake._raw.writes, [b"START"])
        self.assertTrue(runners[1].is_running)
        runners[1].stop()
        self.assertFalse(runners[1].is_running)
        self.assertTrue(second.is_connected)
        for device, queue in zip(devices, queues):
            self.assertFalse(device.poll_lock.locked())
            device.unsubscribe_monitor(queue)
            self.assertFalse(device._hub._subscribers)

    def test_repl_run(self):
        harness = _Harness()
        self.addCleanup(harness.transport.channel.stop)
        harness.run("/connect")
        self.script("sendln '{{literal}}'\nend")
        harness.run(f'/run "{self.path}"')
        harness.run(f'/run "{self.path}" --ttl-raw-eol')
        self.assertEqual(harness.transport._raw.writes, [b"{{literal}}\r\n", b"{{literal}}\r"])
        self.assertIn("finished", harness.stdout.getvalue())
        self.assertTrue(harness.transport.is_connected)

    def test_cli_loopback_and_saved_quick_file(self):
        self.script("""
timeout = 2
sendln 'PING'
wait 'no' 'PONG'
if result <> 2 setexitcode 22
sendbinary 0 1 255
end
""")
        original = self.path.read_bytes()
        log = self.root / "run.log"
        cli = [sys.executable, "-m", "ComPort_Zone", "--config", str(self.root / "settings.json"), "--json"]
        subprocess.run(cli + ["files", "add", "--label", "probe", "--path", str(self.path)],
                       capture_output=True, check=True, timeout=10)
        for command, ending in (
            (["run", str(self.path), "--line-ending", "LF"], b"\n"),
            (["files", "run", "probe", "--ttl-raw-eol"], b"\r"),
        ):
            with self.subTest(command=command), socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                listener.settimeout(6)
                args = command + [
                    "--host", "127.0.0.1", "--tcp-port", str(listener.getsockname()[1]),
                    "--non-interactive", "--log", str(log),
                ]
                with subprocess.Popen(cli + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                    try:
                        conn, _ = listener.accept()
                        with conn:
                            conn.settimeout(6)
                            wait_for_readable(conn)
                            with conn.makefile("rb") as stream:
                                self.assertEqual(stream.read(5), b"PING" + ending)
                                conn.sendall(b"PO")
                                time.sleep(0.06)
                                conn.sendall(b"NG\r\n")
                                self.assertEqual(stream.read(3), b"\0\1\xff")
                                out, err = proc.communicate(timeout=6)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
                self.assertEqual(proc.returncode, 0, err)
                events = [json.loads(line) for line in out.splitlines()]
                source = "LF (session)" if ending == b"\n" else "CR (script)"
                self.assertIn(f"TTL line ending: {source}", [e["message"] for e in events if e["type"] == "status"])
                self.assertIn(f"TTL line ending: {source}", log.read_text())
                self.assertEqual([e["display"] for e in events if e["type"] == "tx"], ["PING", "HEX 00 01 FF"])
                self.assertEqual("".join(e["data"] for e in events if e["type"] == "rx"), "PONG\r\n")
                self.assertIn("TX> PING", log.read_text())
                self.assertEqual(self.path.read_bytes(), original)

    def test_gui_ttl_draft_and_modified_macro_use_relative_files_and_clean_up(self):
        qt = QApplication.instance() or QApplication([])
        self.script("send 'ON DISK'")
        original = self.path.read_bytes()
        (self.root / "nested.ttl").write_text("sendln 'INCLUDED'", encoding="ascii")
        with patch.object(app, "default_config_path", return_value=self.root / "settings.json"), \
                patch.object(app.MainWindow, "confirm_close_command_file_tab", return_value=True), \
                patch("PySide6.QtWidgets.QMessageBox.critical", side_effect=AssertionError), \
                patch.object(app.MainWindow, "prompt_current_session_settings"), \
                patch.object(app.MainWindow, "prompt_session_settings"), \
                socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(4)
            window = app.MainWindow()
            try:
                session = window.current_session()
                session._replace_controller(LanProfile(host="127.0.0.1", port=listener.getsockname()[1]), "lan")
                session.toggle_connection()
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(4)
                    editor = window.add_command_file_tab()
                    editor.language_combo.setCurrentText("TTL")
                    with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)):
                        editor.working_folder_button.click()
                    editor.setPlainText(
                        "logopen 'draft.bin' 1 0\nlogwrite 'keep'\nlogclose\n"
                        "include 'nested.ttl'\nwait 'go'\nsend '{{literal}}'"
                    )
                    editor.run_button.click()
                    self.assertIs(window.current_session(), session)
                    wait_for_readable(conn)
                    self.assertEqual(conn.recv(64), b"INCLUDED\r\n")
                    self.assertEqual(len(list(self.root.glob("cpz-*.ttl"))), 1)
                    self.assertTrue(editor.is_dirty())
                    self.assertIsNone(editor.path)
                    editor.setPlainText("send 'NEXT RUN'")
                    conn.sendall(b"go")
                    self.assertEqual(conn.recv(64), b"{{literal}}")
                    wait_for(lambda: not session.is_script_active(), qt=qt)
                    self.assertEqual(list(self.root.glob("cpz-*.ttl")), [])
                    self.assertEqual((self.root / "draft.bin").read_bytes(), b"keep")

                    modified = window.add_command_file_tab(path=self.path)
                    modified.setPlainText("include 'nested.ttl'\nwait 'forever'")
                    modified.ttl_raw_eol.setChecked(True)
                    menu = QMenu(window)
                    window.populate_run_editor_menu(menu, modified)
                    menu.actions()[0].trigger()
                    wait_for_readable(conn)
                    self.assertEqual(conn.recv(64), b"INCLUDED\r")
                    self.assertTrue(modified.is_dirty())
                    self.assertEqual(len(list(self.root.glob("cpz-*.ttl"))), 1)
                    session.stop_script()
                    self.assertEqual(list(self.root.glob("cpz-*.ttl")), [])
                    self.assertEqual(self.path.read_bytes(), original)
            finally:
                window.close()
                window.deleteLater()

    def test_gui_saved_editor_quick_file_pause_resume_and_stop(self):
        qt = QApplication.instance() or QApplication([])
        self.script("send 'READY'\nwait 'go'\nsendln 'DONE'\nwait 'forever'")
        with patch.object(app, "default_config_path", return_value=self.root / "settings.json"), \
                patch.object(app.MainWindow, "confirm_close_command_file_tab", return_value=True), \
                patch("PySide6.QtWidgets.QMessageBox.critical", side_effect=AssertionError), \
                patch.object(app.MainWindow, "prompt_current_session_settings"), \
                patch.object(app.MainWindow, "prompt_session_settings"), \
                socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            listener.settimeout(4)
            window = app.MainWindow()
            try:
                session = window.current_session()
                profile = LanProfile(host="127.0.0.1", port=listener.getsockname()[1])
                session._replace_controller(profile, "lan")
                session.toggle_connection()
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(4)
                    editor = window.add_command_file_tab(path=self.path)
                    editor.ttl_raw_eol.setChecked(True)
                    editor.send_to_selected_target()
                    self.assertIs(window.current_session(), session)
                    wait_for_readable(conn)
                    self.assertEqual(conn.recv(64), b"READY")
                    self.assertTrue(session.is_script_active())
                    session.script_pause_button.click()
                    wait_for(lambda: "macro paused" in session.command_input.toPlainText(), qt=qt)
                    conn.sendall(b"go")
                    conn.settimeout(0.2)
                    with self.assertRaises(socket.timeout):
                        conn.recv(64)
                    session.script_resume_button.click()
                    conn.settimeout(4)
                    self.assertEqual(conn.recv(64), b"DONE\r")
                    session.script_stop_button.click()
                    self.assertFalse(session.is_script_active())
                    self.assertTrue(session.transport.is_connected)
                    wait_for(lambda: "macro stopped" in session.command_input.toPlainText(), qt=qt)
                    transcript = session.command_input.toPlainText()
                    for expected in ("READY", "go", "DONE", "macro resumed", "TTL line ending: CR (script)"):
                        self.assertIn(expected, transcript)
                    window.settings.quick_files = [QuickFile(id="test", label="Test", path=str(self.path))]
                    window.run_quick_file_id("test")
                    wait_for_readable(conn)
                    self.assertEqual(conn.recv(64), b"READY")
                    conn.sendall(b"go")
                    wait_for_readable(conn)
                    self.assertEqual(conn.recv(64), b"DONE\r\n")
                    session.stop_script()
            finally:
                window.close()
                window.deleteLater()
