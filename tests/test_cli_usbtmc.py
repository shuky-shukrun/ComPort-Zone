"""Exercise CLI routing through a fake VISA manager, without touching hardware."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner
from pyvisa import VisaIOError, constants

from ComPort_Zone.cli.main import cli
from tests.fakes.fake_serial_transport import FakeUsbTmcTransport

RESOURCE = "USB0::0x1234::0x5678::SN::INSTR"


class UsbTmcCliTests(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        factory = self.enterContext(patch("pyvisa.ResourceManager"))
        self.manager = factory.return_value
        self.instrument = self.manager.open_resource.return_value
        self.instrument.write_raw.side_effect = len
        self.instrument.read_raw.return_value = b"ACME,MODEL,1"
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.script = Path(temp) / "sample.cpz"

    def test_discover_and_send(self):
        self.manager.list_resources.return_value = [RESOURCE]
        result = self.runner.invoke(cli, ["--json", "ports", "list", "--usbtmc"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn(RESOURCE, result.output)
        result = self.runner.invoke(cli, ["send", "*IDN?", "--usbtmc", RESOURCE, "--usbtmc-timeout", "250"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("ACME,MODEL,1", result.output)
        self.instrument.write_raw.assert_called_once_with(b"*IDN?\n")
        self.assertEqual(self.instrument.timeout, 250)
        self.instrument.close.assert_called_once()

    def test_expect_requests_response_for_non_scpi_and_hex(self):
        result = self.runner.invoke(cli, ["hex", "01 FE", "--usbtmc", RESOURCE, "--expect", "MODEL"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.instrument.write_raw.assert_called_once_with(b"\x01\xfe")
        self.instrument.read_raw.assert_called_once()

    def test_command_file_waits_for_final_write(self):
        self.script.write_text("SEND *IDN?\nEXPECT ACME\nSEND CONF\n", encoding="utf-8")
        result = self.runner.invoke(cli, ["run", str(self.script), "--usbtmc", RESOURCE])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual([c.args[0] for c in self.instrument.write_raw.call_args_list], [b"*IDN?\n", b"CONF\n"])
        self.instrument.read_raw.assert_called_once()

    def test_unavailable_runtime_and_timeouts_are_errors(self):
        with patch("pyvisa.ResourceManager", side_effect=OSError("missing")):
            result = self.runner.invoke(cli, ["send", "*IDN?", "--usbtmc", RESOURCE])
            self.assertEqual(result.exit_code, 1, result.output)
            self.assertIn("NI-VISA", result.output)
        self.instrument.read_raw.side_effect = VisaIOError(constants.StatusCode.error_timeout)
        result = self.runner.invoke(cli, ["send", "*IDN?", "--usbtmc", RESOURCE])
        self.assertEqual(result.exit_code, 1, result.output)
        self.assertIn("timed out", result.output)

    def test_mixed_flags_and_passive_listen_are_usage_errors(self):
        for args in (["send", "*IDN?", "--host", "localhost"], ["listen"]):
            result = self.runner.invoke(cli, [*args, "--usbtmc", RESOURCE])
            self.assertEqual(result.exit_code, 2, result.output)
        self.manager.open_resource.assert_not_called()

    def test_profile_defaults_and_overrides(self):
        fake = FakeUsbTmcTransport()
        self.addCleanup(fake.shutdown)
        with patch("ComPort_Zone.cli.transports.make_usbtmc_transport", return_value=fake):
            result = self.runner.invoke(cli, ["send", "TEST", "--usbtmc", RESOURCE,
                                              "--line-ending", "CR", "--usbtmc-read-all"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(fake.connect_calls[0].line_ending, "CR")
        self.assertTrue(fake.connect_calls[0].read_after_write)
