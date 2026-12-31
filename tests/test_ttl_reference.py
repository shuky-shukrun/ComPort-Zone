"""The reference is available without a macro runtime, network or connected device."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from ComPort_Zone import app
from ComPort_Zone.models import AppSettings
from ComPort_Zone.settings_service import SettingsService
from ComPort_Zone.storage import SettingsStore
from ComPort_Zone.ttl.reference import ENTRIES, Support, search_reference
from ComPort_Zone.ttl.syntax import BUILTINS, COMMUNICATION, CONTROL, SYSTEM_VARIABLES, UNSUPPORTED, WORD_OPERATORS
from ComPort_Zone.ttl.validation import validate_ttl
from ComPort_Zone.ui.dialogs.ttl_reference import TtlReferenceDialog


class TtlReferenceTests(unittest.TestCase):
    def test_catalog_coverage_uniqueness_and_compatibility(self):
        names = [entry.name for entry in ENTRIES]
        self.assertEqual(names, sorted(set(names)))
        self.assertEqual(set(names), CONTROL | COMMUNICATION | BUILTINS | SYSTEM_VARIABLES | WORD_OPERATORS)
        unavailable = search_reference(support=Support.UNSUPPORTED)
        self.assertEqual({row.name for row in unavailable}, UNSUPPORTED)
        self.assertEqual({row.support for row in ENTRIES}, set(Support))
        for row in ENTRIES:
            with self.subTest(name=row.name):
                self.assertTrue(row.description)
                self.assertTrue(row.note)
                self.assertTrue(row.manual_url.startswith("https://teratermproject.github.io/manual/5/en/macro/"))
                self.assertEqual(search_reference(row.name)[0], row)
                if row.example:
                    self.assertEqual(validate_ttl(row.example), [])

    def test_conditional_commands_explain_their_limit(self):
        for name, detail in (
            ("logopen", "binary"), ("connect", "profile"), ("setrts", "flow control"),
            ("setbaud", "serial"), ("messagebox", "interactive"), ("wait4all", "one CPZ session"),
        ):
            entry = search_reference(name)[0]
            self.assertEqual(entry.support, Support.PARTIAL)
            self.assertIn(detail, entry.note)
        for name in ("sendln", "pause", "if", "result", "strcompare", "and"):
            self.assertEqual(search_reference(name)[0].support, Support.SUPPORTED)

    def test_line_ending_notes_cover_session_default_and_script_override(self):
        for word in ("sendln", "send", "sendtext"):
            entry = search_reference(word)[0]
            self.assertIn("session line ending", entry.note)
            self.assertIn("--ttl-raw-eol", entry.note)
        self.assertIn("session line ending", search_reference("sendln")[0].description)
        self.assertIn("exactly", search_reference("sendbinary")[0].note)

    def test_case_insensitive_multi_term_search_and_filters(self):
        matches = search_reference("  SeNd  ")
        self.assertEqual(matches[0].name, "send")
        self.assertLess(matches.index(search_reference("sendln")[0]), matches.index(search_reference("scpsend")[0]))
        self.assertIn("logopen", [r.name for r in search_reference("RX binary", support=Support.PARTIAL)])
        self.assertIn("waitregex", [r.name for r in search_reference("regular expression", category="Communication")])
        self.assertTrue(all(r.name in SYSTEM_VARIABLES for r in search_reference(category="System variable")))
        self.assertEqual(search_reference(category="System variable", support=Support.UNSUPPORTED), [])

    def test_manual_links_for_grouped_commands_and_language_elements(self):
        for name, path in (
            ("endif", "command/ifthenelseif.html"), ("loop", "command/doloop.html"),
            ("crc16file", "command/crc16.html"), ("findnext", "command/findoperations.html"),
            ("groupmatchstr2", "syntax/variables.html"), ("xor", "syntax/expressions.html"),
        ):
            self.assertTrue(search_reference(name)[0].manual_url.endswith(path))


class TtlReferenceDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def open_reference(self):
        dialog = TtlReferenceDialog()
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(dialog.close)
        dialog.show()
        self.qt.processEvents()
        return dialog

    def test_search_selection_filters_empty_state_and_reset(self):
        dialog = self.open_reference()
        self.assertEqual(dialog.results.topLevelItemCount(), len(ENTRIES))
        QTest.keyClicks(dialog.search_input, "SEND")
        self.assertEqual(dialog.name_label.text(), "send")
        self.assertEqual(dialog.status_label.text(), "Supported")
        QTest.keyClick(dialog.search_input, Qt.Key.Key_Down)
        self.assertEqual(dialog.name_label.text(), dialog.results.topLevelItem(1).text(0))
        QTest.keyClick(dialog.search_input, Qt.Key.Key_Up)
        self.assertEqual(dialog.name_label.text(), "send")
        dialog.support_filter.setCurrentIndex(dialog.support_filter.findData("Unsupported"))
        self.assertGreater(dialog.results.topLevelItemCount(), 0)
        self.assertEqual(dialog.support_filter.currentText(), f"Unsupported ({dialog.results.topLevelItemCount()})")
        self.assertEqual(dialog.status_label.text(), "Unsupported")
        self.assertFalse(dialog.results.currentItem().icon(2).isNull())
        dialog.category_filter.setCurrentIndex(dialog.category_filter.findData("Operator"))
        self.assertEqual(dialog.results.topLevelItemCount(), 0)
        self.assertEqual(dialog.support_filter.currentText(), "Unsupported (0)")
        self.assertIsNone(dialog.results.currentItem())
        self.assertFalse(dialog.name_label.isVisible())
        self.assertIn("0 of", dialog.count_label.text())
        dialog.reset_button.click()
        self.assertTrue(dialog.name_label.isVisible())
        self.assertEqual(dialog.results.topLevelItemCount(), len(ENTRIES))
        self.assertFalse(dialog.reset_button.isEnabled())

    def test_details_copy_and_manual_are_explicit_actions(self):
        dialog = self.open_reference()
        clipboard = Mock()
        with patch.object(QApplication, "clipboard", return_value=clipboard), \
                patch.object(QDesktopServices, "openUrl") as open_url:
            dialog.search_input.setText("logopen")
            self.assertEqual(dialog.status_label.text(), "Partially supported")
            self.assertIn("binary", dialog.note.text())
            self.assertIn("logopen", dialog.example.text())
            open_url.assert_not_called()
            clipboard.setText.assert_not_called()
            dialog.copy_button.click()
            clipboard.setText.assert_called_once_with("logopen")
            dialog.manual_button.click()
            self.assertTrue(open_url.call_args.args[0].toString().endswith("/command/logopen.html"))
            dialog.search_input.setText("clearscreen")
            self.assertEqual(dialog.status_label.text(), "Unsupported")
            self.assertFalse(dialog.example.isVisible())
            self.assertEqual(dialog.copy_button.text(), "Copy name")

    def test_help_and_palette_share_a_modeless_window_without_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "settings.json"
            SettingsService(SettingsStore(config)).save(AppSettings(check_for_updates_on_launch=False))
            with patch.object(app, "default_config_path", return_value=config), \
                    patch.object(app.MainWindow, "prompt_current_session_settings"), \
                    patch.object(app.MainWindow, "prompt_session_settings"), \
                    patch("ComPort_Zone.ttl.runtime_executable", side_effect=AssertionError):
                window = app.MainWindow()
                try:
                    action = next(a for a in window.help_menu.actions() if a.text() == "TTL Language Reference...")
                    action.trigger()
                    dialog = window.findChild(TtlReferenceDialog)
                    self.assertTrue(dialog.isVisible())
                    self.assertFalse(dialog.isModal())
                    dialog.search_input.setText("settitle")
                    entry = next(e for e in window.command_palette_entries() if e.title == "TTL Language Reference")
                    entry.callback()
                    self.assertEqual(window.findChildren(TtlReferenceDialog), [dialog])
                    self.assertEqual(dialog.search_input.selectedText(), "settitle")
                    QTest.keyClick(dialog.search_input, Qt.Key.Key_Escape)
                    self.assertFalse(dialog.isVisible())
                    action.trigger()
                    self.assertTrue(dialog.isVisible())
                    self.assertEqual(window.findChildren(TtlReferenceDialog), [dialog])
                finally:
                    for session in window.iter_sessions():
                        session.shutdown()
                    window.deleteLater()
                    self.qt.processEvents()
