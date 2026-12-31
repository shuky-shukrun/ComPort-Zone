"""TTL highlighting, inline diagnostics and language switching in the real editor."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont, QHelpEvent, QTextCharFormat, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QToolTip

from ComPort_Zone.command_editor import CommandFileEditorDialog
from ComPort_Zone.command_editor_core import CommandEditorSources
from ComPort_Zone.command_file_service import TTL_SAVE_FILTER, CommandFileService, TtlDraft
from ComPort_Zone.command_run_targets import CommandRunTargetService
from ComPort_Zone.models import QuickCommand
from ComPort_Zone.themes import COMPORT_DARK, COMPORT_LIGHT


class TtlEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.macro = self.root / "example.TtL"
        self.run = Mock()

    def open_editor(self, text, *, cpz=False):
        path = self.root / "original.cpz" if cpz else self.macro
        CommandFileService().save_text(path, text)
        dialog = CommandFileEditorDialog(
            sources=CommandEditorSources(), path=path, theme_palette=COMPORT_DARK, run_callback=self.run,
        )
        self.addCleanup(dialog.deleteLater)
        self.qt.processEvents()
        self.dialog = dialog
        self.editor = dialog.editor
        self.document = self.editor.document()
        return dialog

    def formats(self, line):
        block = self.document.findBlockByNumber(line - 1)
        return [(item.start, item.length, QTextCharFormat(item.format)) for item in block.layout().formats()]

    def colors(self, line):
        return [fmt.foreground().color().name() for _, _, fmt in self.formats(line)]

    def focus_at_end(self):
        self.dialog.show()
        self.addCleanup(self.dialog.hide)
        self.editor.setFocus()
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.qt.processEvents()
        return self.dialog.completer.popup()

    def test_draft_language_switch_preserves_text_undo_and_cpz_tools(self):
        dialog = CommandFileEditorDialog(sources=CommandEditorSources(), run_callback=self.run)
        self.addCleanup(dialog.deleteLater)
        edit = dialog.editor
        self.assertEqual(dialog.language_combo.currentData(), "cpz")
        self.assertTrue(dialog.working_folder_button.isHidden())
        dialog.language_combo.setCurrentText("TTL")
        self.qt.processEvents()
        self.assertFalse(dialog.is_dirty())
        self.assertFalse(dialog.working_folder_button.isHidden())
        self.assertIs(dialog.ttl_highlighter.document(), edit.document())
        self.assertIsNotNone(edit.ttl_completion_callback)
        dialog.language_combo.setCurrentText("CPZ")
        dialog.setPlainText("HEX 5")
        errors = dialog.validation_errors()
        self.assertTrue(errors)
        cpz_rows = dialog.completion_model.stringList()
        edit.moveCursor(QTextCursor.MoveOperation.End)
        edit.insertPlainText("\nif result then")
        with patch.object(CommandEditorSources, "validation_issues", side_effect=AssertionError):
            dialog.language_combo.setCurrentText("TTL")
            self.qt.processEvents()
            self.assertEqual(dialog.text(), "HEX 5\nif result then")
            self.assertTrue(dialog.ttl_diagnostics)
            self.assertFalse(dialog.validation_errors())
            self.assertIn("Unsaved", dialog.status_label.text())
            edit.undo()
            self.assertEqual(dialog.text(), "HEX 5")
        dialog.language_combo.setCurrentText("CPZ")
        self.assertIsNone(edit.ttl_completion_callback)
        self.assertIs(dialog.highlighter.document(), edit.document())
        self.assertEqual(dialog.validation_errors(), errors)
        self.assertEqual(dialog.completion_model.stringList(), cpz_rows)
        self.assertEqual(edit.diagnostic_selections, [])
        dialog.run_buffer()
        self.run.assert_not_called()
        dialog.setPlainText("SEND {{name}}")
        dialog.run_buffer()
        self.run.assert_called_once_with("SEND {{name}}", None)

    def test_ttl_draft_folder_run_and_save_as(self):
        dialog = CommandFileEditorDialog(sources=CommandEditorSources(), run_callback=self.run)
        self.addCleanup(dialog.deleteLater)
        dialog.language_combo.setCurrentText("TTL")
        with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.root)):
            dialog.working_folder_button.click()
        text = "sendln 'héllo {{literal}}'"
        dialog.setPlainText(text)
        dialog.run_buffer()
        self.run.assert_called_once_with(TtlDraft(text, self.root), None)
        self.assertTrue(dialog.is_dirty())
        self.assertIsNone(dialog.path)
        with patch.object(QFileDialog, "getSaveFileName", return_value=("", "")) as choose:
            self.assertFalse(dialog.save())
            self.assertEqual(Path(choose.call_args.args[2]), self.root / "command-file.ttl")
            self.assertEqual(choose.call_args.args[4], TTL_SAVE_FILTER)
        self.assertTrue(dialog.is_ttl)
        self.assertTrue(dialog.is_dirty())
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.root / "probe"), TTL_SAVE_FILTER)):
            QTest.keyClick(dialog.editor, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(dialog.path, self.root / "probe.ttl")
        self.assertEqual(dialog.path.read_bytes(), text.encode("utf-8-sig"))
        self.assertTrue(dialog.language_combo.isHidden())
        self.assertTrue(dialog.working_folder_button.isHidden())
        self.assertFalse(dialog.is_dirty())
        self.assertEqual(dialog.run_request().script, text)
        dialog.new_file()
        self.assertFalse(dialog.is_ttl)
        self.assertFalse(dialog.language_combo.isHidden())
        self.assertTrue(dialog.working_folder_button.isHidden())

    def test_script_line_endings_checkbox_is_per_ttl_tab_and_available_in_overflow(self):
        service = CommandRunTargetService(targets_supplier=lambda: [(1, "COM12")], run_callback=self.run)
        dialog = CommandFileEditorDialog(sources=CommandEditorSources(), run_target_service=service)
        self.addCleanup(dialog.deleteLater)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        dialog.setMinimumSize(150, 150)
        dialog.resize(1000, 480)
        dialog.show()
        self.addCleanup(dialog.hide)
        self.qt.processEvents()
        check = dialog.ttl_raw_eol
        self.assertTrue(check.isHidden())
        dialog.language_combo.setCurrentText("TTL")
        self.qt.processEvents()
        self.assertTrue(check.isVisible())
        self.assertFalse(check.isChecked())
        self.assertEqual(check.text(), "Use script line endings")
        for detail in ("default", "sendln", "#13", "CR", "None", "sendbinary"):
            self.assertIn(detail, check.toolTip())
        check.click()
        self.assertFalse(dialog.is_dirty())
        dialog.setPlainText("sendln 'Q'")
        dialog.run_button.click()
        request, target = self.run.call_args.args
        self.assertEqual(target, 1)
        self.assertIsInstance(request.script, TtlDraft)
        self.assertTrue(request.ttl_raw_eol)
        self.assertTrue(dialog._save_to(self.macro))
        self.assertTrue(dialog.run_request().ttl_raw_eol)
        self.assertEqual(dialog.run_request().script, "sendln 'Q'")
        second = CommandFileEditorDialog(sources=CommandEditorSources(), path=self.macro, run_target_service=service)
        self.addCleanup(second.deleteLater)
        self.assertFalse(second.run_request().ttl_raw_eol)
        dialog.resize(300, 480)
        for _ in range(4):
            self.qt.processEvents()
        self.assertTrue(check.isHidden())
        dialog._build_command_overflow_menu()
        menu = dialog._command_overflow_menu
        action = next(item for item in menu.actions() if item.text() == check.text())
        self.assertTrue(action.isChecked())
        self.assertTrue(menu.toolTipsVisible())
        self.assertEqual(action.toolTip(), check.toolTip())
        action.trigger()
        self.assertFalse(dialog.run_request().ttl_raw_eol)
        self.assertFalse(dialog.is_dirty())
        check.setChecked(True)
        dialog.new_file()
        self.assertFalse(dialog.run_request().ttl_raw_eol)
        dialog._build_command_overflow_menu()
        self.assertNotIn(check.text(), [item.text() for item in menu.actions()])

    def test_failed_save_as_keeps_draft_mode_folder_and_text(self):
        dialog = CommandFileEditorDialog(
            sources=CommandEditorSources(), draft_language="ttl", ttl_working_dir=self.root,
        )
        self.addCleanup(dialog.deleteLater)
        dialog.setPlainText("send 'original'")
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(self.root / "other.cpz"), "")), \
                patch.object(dialog.file_service, "save_text", side_effect=OSError("denied")), \
                patch("ComPort_Zone.command_editor.QMessageBox.warning"):
            self.assertFalse(dialog.save_as())
        self.assertIsNone(dialog.path)
        self.assertTrue(dialog.is_dirty())
        self.assertEqual(dialog.run_request().script, TtlDraft("send 'original'", self.root))

    def test_ttl_popup_typing_navigation_and_tab_insert_only_the_name(self):
        with patch.object(CommandEditorSources, "suggestions", side_effect=AssertionError), \
                patch("ComPort_Zone.command_editor.command_text_from_line", side_effect=AssertionError):
            dialog = self.open_editor("    ")
            popup = self.focus_at_end()
            QTest.keyClicks(self.editor, "S")
            self.assertFalse(popup.isVisible())
            QTest.keyClicks(self.editor, "eN")
            self.assertTrue(popup.isVisible())
            self.assertEqual(dialog.completer.currentCompletion(), "send")
            QTest.keyClick(popup, Qt.Key.Key_Down)
            self.assertEqual(popup.currentIndex().data(), "sendln")
            self.assertIn("CR", self.editor._completion_descriptions["sendln"])
            self.assertEqual(self.editor._current_line_description(), "")
            QTest.keyClick(popup, Qt.Key.Key_Tab)
            self.assertEqual(dialog.text(), "    sendln")
            self.assertFalse(popup.isVisible())
            self.assertTrue(dialog.is_dirty())
            self.assertEqual(dialog.ttl_diagnostics, [])
            self.editor.undo()
            self.assertEqual(dialog.text(), "    SeN")

    def test_ctrl_space_at_empty_statement_keeps_saved_macro_runnable(self):
        dialog = self.open_editor("SendBuffer = 'HELLO'\n")
        popup = self.focus_at_end()
        QTest.keyClick(self.editor, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(popup.isVisible())
        rows = dialog.completion_model.stringList()
        self.assertEqual(rows[:2], ["send", "sendln"])
        self.assertIn("SendBuffer", rows)
        self.assertNotIn("@@wait", rows)
        self.assertNotIn("MEAS:VOLT?", rows)
        QTest.keyClick(popup, Qt.Key.Key_Escape)
        self.assertFalse(dialog.is_dirty())
        self.assertEqual(dialog.validation_errors(), [])

    def test_ctrl_space_forward_label_esc_and_enter_use_existing_keyboard_policy(self):
        dialog = self.open_editor("if result <> 1 goto \n:Retry\n:Stop")
        popup = self.focus_at_end()
        self.editor.moveCursor(QTextCursor.MoveOperation.Start)
        self.editor.moveCursor(QTextCursor.MoveOperation.EndOfBlock)
        QTest.keyClick(self.editor, Qt.Key.Key_Space, Qt.KeyboardModifier.ControlModifier)
        self.assertTrue(popup.isVisible())
        self.assertEqual(dialog.completion_model.stringList(), ["Retry", "Stop"])
        QTest.keyClick(popup, Qt.Key.Key_Escape)
        self.assertFalse(popup.isVisible())
        self.assertFalse(dialog.is_dirty())
        QTest.keyClicks(self.editor, "re")
        QTest.keyClick(popup, Qt.Key.Key_Tab)
        self.assertEqual(dialog.text(), "if result <> 1 goto Retry\n:Retry\n:Stop")
        self.assertEqual(dialog.ttl_diagnostics, [])
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.insertPlainText("\n")
        QTest.keyClicks(self.editor, "wai")
        self.assertTrue(popup.isVisible())
        QTest.keyClick(popup, Qt.Key.Key_Return)
        self.assertTrue(dialog.text().endswith("\nwai\n"))
        self.assertFalse(popup.isVisible())

    def test_forced_completion_at_midword_keeps_operators_unicode_and_suffix_text(self):
        dialog = self.open_editor("/* 🔌 */ x = 2*reSbad-1 ; tail")
        popup = self.focus_at_end()
        cursor = self.document.find("reS")
        cursor.clearSelection()
        self.editor.setTextCursor(cursor)
        self.editor.show_completions(forced=True)
        self.assertTrue(popup.isVisible())
        self.assertEqual(dialog.completer.currentCompletion(), "result")
        self.editor.accept_current_completion()
        self.assertEqual(dialog.text(), "/* 🔌 */ x = 2*result-1 ; tail")
        self.assertEqual(dialog.ttl_diagnostics, [])

    def test_ctrl_space_and_typing_skip_strings_comments_numbers_and_selected_text(self):
        dialog = self.open_editor("")
        popup = self.focus_at_end()
        for before in ["; ", "/*\n", "sendln '", 'wait "', "/* one */ /* two\n\n"]:
            with self.subTest(before=before):
                dialog.setPlainText(before)
                self.editor.moveCursor(QTextCursor.MoveOperation.End)
                QTest.keyClicks(self.editor, "se")
                self.assertFalse(popup.isVisible())
                self.editor.show_completions(forced=True)
                self.assertFalse(popup.isVisible())
        QTest.keyClicks(self.editor, " */ sen")
        self.assertTrue(popup.isVisible())
        QTest.keyClick(popup, Qt.Key.Key_Escape)
        dialog.setPlainText("send #13")
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.show_completions(forced=True)
        self.assertFalse(popup.isVisible())
        self.editor.selectAll()
        self.editor.show_completions(forced=True)
        self.assertFalse(popup.isVisible())
        self.assertEqual(dialog.text(), "send #13")

    def test_popup_refreshes_names_on_restore_and_open_without_leaking_cpz_sources(self):
        dialog = self.open_editor("Reading = 1\nsendln re")
        popup = self.focus_at_end()
        dialog.sources.history_commands = ["READ:CURR?"]
        dialog.sources.quick_commands = [QuickCommand(label="Read", command="READ?", description="Read value")]
        self.editor.show_completions()
        self.assertEqual(dialog.completion_model.stringList(), ["Reading", "result"])
        dialog.restore_text("Response = 1\nsendln re", dirty=False)
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.show_completions()
        self.assertEqual(dialog.completion_model.stringList(), ["Response", "result"])
        cpz = self.root / "example.cpz"
        CommandFileService().save_text(cpz, "REA")
        self.assertTrue(dialog.load_path(cpz))
        self.assertFalse(popup.isVisible())
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.show_completions()
        expected = dialog.sources.suggestions("REA", prefix="REA", exclude="REA")
        self.assertEqual(dialog.completion_model.stringList(), expected)
        self.assertIn("READ:CURR?", expected)
        self.assertEqual(self.editor._completion_descriptions, {"READ?": "Read value"})
        self.assertTrue(dialog.load_path(self.macro))
        self.assertFalse(popup.isVisible())
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.show_completions()
        self.assertEqual(dialog.completion_model.stringList(), ["Reading", "result"])
        self.assertFalse(dialog.is_dirty())

    def test_save_as_restores_cpz_completion_list_and_insertion(self):
        dialog = self.open_editor("SIN", cpz=True)
        popup = self.focus_at_end()
        self.editor.show_completions()
        original = dialog.completion_model.stringList()
        self.assertEqual(dialog.completer.currentCompletion(), "SINK:CURR")
        for path in [self.macro, self.root / "back.cpz"]:
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                self.assertTrue(dialog.save_as())
            self.assertFalse(popup.isVisible())
            self.editor.show_completions()
            if path == self.macro:
                self.assertFalse(popup.isVisible())
                self.assertNotIn("SINK:CURR", dialog.completion_model.stringList())
        self.assertEqual(dialog.completion_model.stringList(), original)
        self.editor.accept_current_completion()
        self.assertEqual(dialog.text(), "SINK:CURR")

    def test_formats_multiline_comments_and_change_of_theme(self):
        dialog = self.open_editor("""if result <> $FF then
sendln "if ; #13" #13 ; comment
/* wait
endif */ strcompare inputstr 'a'
endif
:retry
goto Retry""")
        self.assertIs(dialog.ttl_highlighter.document(), self.document)
        self.assertEqual(dialog.ttl_diagnostics, [])
        control, system, number, then = self.colors(1)
        communication, string, char_code, comment = self.colors(2)
        self.assertEqual(self.colors(3), [comment])
        more_comment, builtin, other_system, other_string = self.colors(4)
        label, = self.colors(6)
        self.assertEqual(self.colors(7), [control, label])
        self.assertEqual(len({control, system, number, communication, string, comment, builtin, label}), 8)
        self.assertEqual((then, char_code, more_comment, other_system, other_string),
                         (control, number, comment, system, string))
        dialog.apply_theme_palette(COMPORT_LIGHT)
        dialog.apply_editor_font(QFont("Consolas", 12), line_spacing=140)
        self.qt.processEvents()
        self.assertNotEqual(self.colors(1)[0], control)
        self.assertFalse(dialog.is_dirty())
        self.assertFalse(dialog.validation_errors())

    def test_squiggles_status_tooltip_and_search_coexist(self):
        dialog = self.open_editor("sndln 'x'\nsettitle 'window'\nif 1 then")
        self.assertIn("1 error, 1 warning, 1 compatibility warning", dialog.status_label.text())
        self.assertIn("1 compatibility warning", dialog.status_summary())
        self.assertIn("Line 3", dialog.status_label.toolTip())
        self.assertFalse(dialog.is_dirty())
        dialog.run_buffer()
        self.run.assert_called_once_with(dialog.text(), self.macro)
        dialog.show()
        self.addCleanup(dialog.hide)
        self.qt.processEvents()
        selections = self.editor.diagnostic_selections
        self.assertEqual([s.cursor.selectedText() for s in selections], ["sndln", "settitle", "if"])
        self.assertEqual(len({s.format.underlineColor().name() for s in selections}), 3)
        self.assertTrue(all(s.format.underlineStyle() == QTextCharFormat.UnderlineStyle.WaveUnderline
                            for s in selections))
        point = self.editor.cursorRect(QTextCursor(self.document)).center()
        viewport = self.editor.viewport()
        event = QHelpEvent(QEvent.Type.ToolTip, point, viewport.mapToGlobal(point))
        with patch.object(QToolTip, "showText") as show:
            self.qt.sendEvent(viewport, event)
            self.assertIn("Unknown TTL command", show.call_args.args[1])
        self.editor.set_search_highlights([(0, 5)])
        self.assertEqual(len(self.editor.extraSelections()), 5)
        dialog.warn_unknown.setChecked(False)
        self.assertFalse(dialog.is_dirty())
        self.assertEqual([d.severity for d in dialog.ttl_diagnostics], ["compatibility", "error"])
        self.assertEqual(len(self.editor.extraSelections()), 4)
        dialog.apply_theme_palette(COMPORT_LIGHT)
        self.assertEqual(self.editor.diagnostic_selections[-1].format.underlineColor().name(), COMPORT_LIGHT.error)
        self.assertFalse(dialog.is_dirty())

    def test_edits_clear_diagnostics_across_lines_and_save_preserves_status(self):
        dialog = self.open_editor("if result then\ngoto retry")
        self.assertEqual(len(dialog.ttl_diagnostics), 2)
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.editor.insertPlainText("\nendif\n:retry")
        self.assertEqual(dialog.ttl_diagnostics, [])
        self.assertEqual(self.editor.diagnostic_selections, [])
        self.assertFalse(dialog.validation_errors())
        dialog.run_buffer()
        self.run.assert_called_once_with(TtlDraft(dialog.text(), self.root), self.macro)
        self.assertTrue(dialog.is_dirty())
        self.assertEqual(CommandFileService().load_text(self.macro), "if result then\ngoto retry")
        self.editor.undo()
        self.assertEqual(len(dialog.ttl_diagnostics), 2)
        self.assertTrue(dialog.save())
        self.assertIn("1 error, 1 warning", dialog.status_label.text())
        self.assertFalse(dialog.validation_errors())
        dialog.restore_text("/*\nif broken\n*/\nend", dirty=False)
        self.assertFalse(dialog.is_dirty())
        self.assertEqual(dialog.ttl_diagnostics, [])
        self.assertEqual(self.colors(2), self.colors(1))

    def test_utf16_offsets_after_astral_chars(self):
        self.open_editor("sendln '🔌' #13\n/* 🔌 */ wait 'bad")
        self.assertEqual(self.formats(1)[-1][:2], (12, 3))
        self.assertEqual(self.editor.diagnostic_selections[0].cursor.selectedText(), "'bad")

    def test_switching_restores_cpz_formats_validation_and_toggle(self):
        text = "LOOP 2\nSEND {{name}}\nHEX 5\nENDLOOP\nUNKNOWN:CMD 1"
        dialog = self.open_editor(text, cpz=True)
        original = dialog.path
        dialog.warn_unknown.setChecked(False)
        before = [self.formats(line) for line in range(1, 6)]
        errors = dialog.validation_errors()
        self.assertTrue(errors)
        status = dialog.status_label.text()
        macro = "sendln '{{name}}' #13\nbadcmd\nendif"
        CommandFileService().save_text(self.macro, macro)
        with patch.object(CommandEditorSources, "validation_issues", return_value=[]) as cpz:
            self.assertTrue(dialog.load_path(self.macro))
            self.qt.processEvents()
            self.assertTrue(dialog.warn_unknown.isChecked())
            self.assertEqual(dialog.completion_model.stringList(), [])
            self.assertEqual([d.severity for d in dialog.ttl_diagnostics], ["warning", "error"])
            self.assertIsNone(dialog.highlighter.document())
            dialog.warn_unknown.setChecked(False)
            dialog.warn_unknown.setChecked(True)
            cpz.assert_not_called()
        with patch("ComPort_Zone.command_editor.analyze_ttl", side_effect=AssertionError):
            self.assertTrue(dialog.load_path(original))
            self.qt.processEvents()
            self.assertIsNone(dialog.ttl_highlighter.document())
            self.assertIs(dialog.highlighter.document(), self.document)
            self.assertEqual(self.editor.diagnostic_selections, [])
            self.assertEqual(dialog.status_label.toolTip(), "")
            self.assertFalse(dialog.warn_unknown.isChecked())
            self.assertEqual(dialog.validation_errors(), errors)
            self.assertEqual(dialog.status_label.text(), status)
            self.assertEqual([self.formats(line) for line in range(1, 6)], before)

    def test_save_as_changes_language_without_editing(self):
        dialog = self.open_editor("HEX 5", cpz=True)
        self.assertTrue(dialog.validation_errors())
        for path in [self.macro, self.root / "back.cpz"]:
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(path), "")):
                self.assertTrue(dialog.save_as())
            self.qt.processEvents()
            self.assertFalse(dialog.is_dirty())
            self.assertEqual(dialog.text(), "HEX 5")
            self.assertEqual(bool(dialog.validation_errors()), path != self.macro)
            self.assertEqual(bool(self.editor.diagnostic_selections), path == self.macro)
