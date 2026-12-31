from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QSignalBlocker, QSize, Qt, QStringListModel, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QFontMetrics,
    QKeySequence,
    QPainter,
    QShortcut,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStyle,
    QTextEdit,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .batch import strip_c_style_comment
from .command_completion import (
    ACCEPT,
    CANCEL,
    DISMISS,
    NAVIGATE,
    classify_completion_key,
    move_completion_selection,
    resolve_completion_text,
)
from .command_file_service import (
    COMMAND_FILE_FILTER,
    COMMAND_FILE_SAVE_FILTER,
    TTL_SAVE_FILTER,
    CommandFileService,
    TtlDraft,
    default_ttl_draft_dir,
    is_ttl,
)
from .command_editor_core import (
    COMMENT_SNIPPETS,
    COMPLETION_TOKEN_CHARS,
    DEFAULT_KNOWN_COMMANDS,
    CommandEditorSources,
    CommandValidationIssue,
    command_text_from_line,
    command_token,
)
from .command_editor_highlighting import CommandFileHighlighter
from .command_run_targets import (
    NO_RUN_TARGET_LABEL,
    CommandRunRequest,
    CommandRunTargetService,
)
from .command_search import CommandSearchState, find_search_matches, replace_all_matches
from .icons import build_icon, set_button_icon
from .models import QUICK_COMMAND_SORT_MODES, QUICK_FILE_SORT_MODES, QuickCommand, QuickFile
from .quick_actions import quick_file_display_text, quick_group_name
from .quick_actions_panel import (
    item_ids_in_order,
    populate_quick_command_list,
    populate_quick_file_list,
    selected_item_id,
)
from .quick_actions_sidebar import QuickActionsSidebar, QuickActionsSidebarActions
from .themes import VS_CODE_DARK, ThemePalette
from .ttl.completion import CompletionContext, completion_context, suggestions as ttl_suggestions
from .ttl.validation import Diagnostic, TtlAnalysis, analyze_ttl
from .ttl_highlighting import TtlHighlighter, diagnostic_summary
from .ui.search_overlay import SearchOverlay
from .ui.tokens import DRAWER_MAX_W, DRAWER_MIN_W, FONT_BTN_H, FONT_BTN_W, SPLITTER_HANDLE
from .widgets import (
    ChevronComboBox,
    CompletionPopupDelegate,
    LineSpacingController,
    fit_overflow_groups,
    set_button_role,
    style_completion_popup,
)


def set_button_role(button: QPushButton, role: str) -> None:
    button.setProperty("role", role)
    button.style().unpolish(button)
    button.style().polish(button)
    button.update()


@dataclass(slots=True)
class CommandEditorQuickActionCallbacks:
    quick_commands_supplier: Callable[[], list[QuickCommand]] | None = None
    visible_quick_commands_supplier: Callable[[], list[QuickCommand]] | None = None
    quick_command_groups_supplier: Callable[[], list[str]] | None = None
    quick_command_hidden_groups_supplier: Callable[[], list[str]] | None = None
    quick_command_sort_mode_supplier: Callable[[], str] | None = None
    set_quick_command_sort_mode: Callable[[str], None] | None = None
    set_quick_command_group_visible: Callable[[str, bool], None] | None = None
    show_all_quick_command_groups: Callable[[], None] | None = None
    hide_all_quick_command_groups: Callable[[], None] | None = None
    add_quick_command: Callable[[], None] | None = None
    edit_quick_command: Callable[[str], None] | None = None
    delete_quick_command: Callable[[str], None] | None = None
    move_quick_command: Callable[[str, int], None] | None = None
    reorder_quick_commands: Callable[[list[str], str], None] | None = None
    import_quick_commands_csv: Callable[[], None] | None = None
    export_quick_commands_csv: Callable[[], None] | None = None
    dispatch_quick_command: Callable[[str], None] | None = None
    quick_files_supplier: Callable[[], list[QuickFile]] | None = None
    visible_quick_files_supplier: Callable[[], list[QuickFile]] | None = None
    quick_file_sort_mode_supplier: Callable[[], str] | None = None
    set_quick_file_sort_mode: Callable[[str], None] | None = None
    add_quick_file: Callable[[], None] | None = None
    edit_quick_file: Callable[[str], None] | None = None
    delete_quick_file: Callable[[str], None] | None = None
    move_quick_file: Callable[[str, int], None] | None = None
    reorder_quick_files: Callable[[list[str], str, bool], None] | None = None
    import_quick_files_csv: Callable[[], None] | None = None
    export_quick_files_csv: Callable[[], None] | None = None
    dispatch_quick_file: Callable[[str], None] | None = None


class LineNumberArea(QWidget):
    def __init__(self, editor: "CommandTextEdit") -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.line_number_area_paint_event(event)


class CommandTextEdit(QTextEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.line_number_area = LineNumberArea(self)
        self.completer: QCompleter | None = None
        self._completion_delegate: CompletionPopupDelegate | None = None
        self._completion_descriptions: dict[str, str] = {}
        # case-folded command -> description, for the inline current-line hint
        self._description_by_command: dict[str, str] = {}
        self._completion_palette: dict[str, str] | None = None
        self.completion_refresh_callback: Callable[[str], None] | None = None
        self.ttl_completion_callback: Callable[[CompletionContext], None] | None = None
        self.font_zoom_callback: Callable[[int], None] | None = None
        self.save_callback: Callable[[], None] | None = None
        self.save_as_callback: Callable[[], None] | None = None
        self.find_callback: Callable[[], None] | None = None
        self.replace_callback: Callable[[], None] | None = None
        self.search_extra_selections: list[QTextEdit.ExtraSelection] = []
        self.diagnostic_selections: list[QTextEdit.ExtraSelection] = []
        # Seed the gutter/search colors from the default palette so even the
        # pre-theme first frame is on-theme; apply_theme_palette overrides on load.
        self.line_number_background = QColor(VS_CODE_DARK.surface_alt)
        self.line_number_foreground = QColor(VS_CODE_DARK.muted)
        # Muted ink for the inline current-line command-description hint (matches the
        # grey description column in the completion popup).
        self.description_hint_color = QColor(VS_CODE_DARK.muted)
        self.current_line_background = QColor(VS_CODE_DARK.chip)
        self.search_match_background = QColor(VS_CODE_DARK.search_highlight)
        self.search_current_background = QColor(VS_CODE_DARK.accent_soft)
        self.search_match_foreground = QColor(VS_CODE_DARK.text)
        # QTextEdit (not QPlainTextEdit) so proportional line spacing actually
        # renders. QTextEdit has no firstVisibleBlock/updateRequest, so the gutter
        # is driven off the document layout + scrollbar instead (see below).
        self.document().blockCountChanged.connect(self.update_line_number_area_width)
        self.verticalScrollBar().valueChanged.connect(self._refresh_line_number_area)
        self.textChanged.connect(self._refresh_line_number_area)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        # reactive=False: a per-keystroke block reformat would break native undo
        # (see LineSpacingController). New lines inherit the height; we re-apply on
        # the one-shot setPlainText path below.
        self._line_spacing = LineSpacingController(self, reactive=False)
        self.update_line_number_area_width(0)
        self.highlight_current_line()

    def set_line_spacing(self, percent: int) -> None:
        """Set the line spacing as a percentage of the font's natural line height."""
        self._line_spacing.set_percent(percent)

    def setPlainText(self, text: str) -> None:
        # setPlainText resets every block to the default height, so re-apply spacing
        # to the freshly loaded content; then clear the undo stack so the load (and
        # its one-shot spacing pass) isn't an undoable step the user lands on.
        super().setPlainText(text)
        self._line_spacing.reapply()
        self.document().clearUndoRedoStacks()

    def apply_theme_palette(self, theme: ThemePalette) -> None:
        self.line_number_background = QColor(theme.surface_alt)
        self.line_number_foreground = QColor(theme.muted)
        self.description_hint_color = QColor(theme.muted)
        self.current_line_background = QColor(theme.chip)
        self.search_match_background = QColor(theme.search_highlight)
        self.search_current_background = QColor(theme.accent_soft)
        self.search_match_foreground = QColor(theme.text)
        self.set_completion_colors(
            text=theme.text,
            description=theme.muted,
            selection=theme.search_highlight,
            hover=theme.hover or theme.surface_alt,
            background=theme.window_alt,
            border=theme.border,
        )
        self.line_number_area.update()
        self._apply_extra_selections()

    def setCompleter(self, completer: QCompleter) -> None:
        self.completer = completer
        completer.setWidget(self)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        popup = completer.popup()
        self._completion_delegate = CompletionPopupDelegate(popup)
        self._completion_delegate.set_descriptions(self._completion_descriptions)
        if self._completion_palette is not None:
            self._completion_delegate.set_colors(**self._completion_palette)
        popup.setItemDelegate(self._completion_delegate)
        popup.setFont(self.font())
        popup.setObjectName("completionPopup")
        self._apply_completion_popup_style()
        popup.installEventFilter(self)
        completer.activated.connect(self.insert_completion)

    def set_completion_descriptions(self, mapping) -> None:
        self._completion_descriptions = {str(k): str(v) for k, v in dict(mapping or {}).items()}
        self._description_by_command = {
            command.casefold(): description
            for command, description in self._completion_descriptions.items()
            if description.strip()
        }
        if self._completion_delegate is not None:
            self._completion_delegate.set_descriptions(self._completion_descriptions)
            if self.completer is not None:
                self.completer.popup().viewport().update()
        # Re-render so the current line's inline description hint reflects the new map.
        self.viewport().update()

    def set_completion_colors(
        self,
        *,
        text: str,
        description: str,
        selection: str,
        hover: str,
        background: str,
        border: str,
    ) -> None:
        self._completion_palette = {
            "text": text,
            "description": description,
            "selection": selection,
            "hover": hover,
            "background": background,
            "border": border,
        }
        if self._completion_delegate is not None:
            self._completion_delegate.set_colors(
                text=text, description=description, selection=selection, hover=hover
            )
        self._apply_completion_popup_style()

    def _apply_completion_popup_style(self) -> None:
        if self.completer is None or self._completion_palette is None:
            return
        style_completion_popup(
            self.completer.popup(),
            background=self._completion_palette["background"],
            border=self._completion_palette["border"],
        )

    def set_completion_refresh_callback(self, callback: Callable[[str], None]) -> None:
        self.completion_refresh_callback = callback

    def set_font_zoom_callback(self, callback: Callable[[int], None]) -> None:
        self.font_zoom_callback = callback

    def set_save_callbacks(self, save_callback: Callable[[], None], save_as_callback: Callable[[], None]) -> None:
        self.save_callback = save_callback
        self.save_as_callback = save_as_callback

    def set_find_callbacks(self, find_callback: Callable[[], None], replace_callback: Callable[[], None]) -> None:
        self.find_callback = find_callback
        self.replace_callback = replace_callback

    def line_number_area_width(self) -> int:
        digits = len(str(max(1, self.document().blockCount())))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_area_width(self, _block_count: int = 0) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _refresh_line_number_area(self, *_args) -> None:
        # QTextEdit has no updateRequest(rect, dy); repaint the whole gutter on
        # scroll/edit and keep its width in step with the block count.
        self.update_line_number_area_width()
        self.line_number_area.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        content_rect = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(content_rect.left(), content_rect.top(), self.line_number_area_width(), content_rect.height())
        )

    def line_number_area_paint_event(self, event) -> None:
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), self.line_number_background)
        painter.setPen(self.line_number_foreground)
        # QTextEdit lacks firstVisibleBlock/contentOffset, so derive each block's
        # viewport position from cursorRect (it already accounts for scroll and the
        # document margin) and its height from the document layout. Both reflect the
        # active line spacing, so the numbers stay aligned with the wrapped text.
        layout = self.document().documentLayout()
        width = self.line_number_area.width() - 4
        line_height = self.fontMetrics().height()
        block = self.cursorForPosition(QPoint(0, 0)).block()
        while block.isValid():
            top = int(self.cursorRect(QTextCursor(block)).top())
            if top > event.rect().bottom():
                break
            if block.isVisible():
                height = int(layout.blockBoundingRect(block).height())
                if top + height >= event.rect().top():
                    painter.drawText(
                        0,
                        top,
                        width,
                        line_height,
                        Qt.AlignmentFlag.AlignRight,
                        str(block.blockNumber() + 1),
                    )
            block = block.next()

    def highlight_current_line(self) -> None:
        self._apply_extra_selections()

    def _current_line_selection(self) -> QTextEdit.ExtraSelection:
        selection = QTextEdit.ExtraSelection()
        selection.format.setBackground(self.current_line_background)
        selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        return selection

    def _apply_extra_selections(self) -> None:
        self.setExtraSelections([
            self._current_line_selection(), *self.search_extra_selections, *self.diagnostic_selections,
        ])

    def set_diagnostic_selections(self, selections: list[QTextEdit.ExtraSelection]) -> None:
        self.diagnostic_selections = selections
        self._apply_extra_selections()

    def viewportEvent(self, event) -> bool:
        if event.type() == QEvent.Type.ToolTip and self.diagnostic_selections:
            position = self.cursorForPosition(event.pos()).position()
            messages = [
                selection.format.toolTip()
                for selection in self.diagnostic_selections
                if selection.cursor.selectionStart() <= position < selection.cursor.selectionEnd()
            ]
            if messages:
                QToolTip.showText(event.globalPos(), "\n".join(messages), self.viewport())
                return True
        return super().viewportEvent(event)

    def set_search_highlights(self, ranges: list[tuple[int, int]], current_index: int = -1) -> None:
        selections: list[QTextEdit.ExtraSelection] = []
        for index, (start, end) in enumerate(ranges):
            if end <= start:
                continue
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(self.document())
            selection.cursor.setPosition(start)
            selection.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            selection.format.setBackground(
                self.search_current_background
                if index == current_index
                else self.search_match_background
            )
            selection.format.setForeground(self.search_match_foreground)
            selections.append(selection)
        self.search_extra_selections = selections
        self._apply_extra_selections()

    def _current_line_description(self) -> str:
        """Description of the saved command on the caret's line, or '' if none.

        Reuses the command-file line parser so ``SEND *IDN?`` and a bare ``*IDN?``
        both resolve, while scripting directives and comments resolve to nothing.
        Matching is case-insensitive to mirror SCPI's case-insensitive commands.
        """
        if self.ttl_completion_callback or not self._description_by_command:
            return ""
        stripped = strip_c_style_comment(self.textCursor().block().text())
        if not stripped or stripped.startswith("#"):
            return ""
        command_text = command_text_from_line(stripped)
        if not command_text:
            return ""
        return self._description_by_command.get(command_text.casefold(), "")

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        description = self._current_line_description()
        if description:
            self._paint_line_description(description)

    def _paint_line_description(self, description: str) -> None:
        block = self.textCursor().block()
        if not block.isValid() or not block.isVisible():
            return
        # EndOfBlock (not EndOfLine) so the hint sits past the full command even when
        # the line word-wraps — the editor wraps by default.
        end_of_line = QTextCursor(block)
        end_of_line.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        rect = self.cursorRect(end_of_line)
        font = QFont(self.font())
        font.setItalic(True)
        metrics = QFontMetrics(font)
        gap = metrics.horizontalAdvance("  ")
        x = rect.left() + gap
        available = self.viewport().width() - x - 6
        if available < 24:  # not enough room past the line to be legible
            return
        text = metrics.elidedText(description, Qt.TextElideMode.ElideRight, available)
        painter = QPainter(self.viewport())
        try:
            painter.setFont(font)
            painter.setPen(self.description_hint_color)
            painter.drawText(
                QRect(x, rect.top(), available, rect.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                text,
            )
        finally:
            painter.end()

    def _ttl_context(self) -> CompletionContext | None:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return None
        block = cursor.block()
        # Let Qt extract the prefix so characters outside the BMP count once
        # when passing a column to the Python tokenizer.
        cursor.setPosition(block.position(), QTextCursor.MoveMode.KeepAnchor)
        return completion_context(
            block.text(), len(cursor.selectedText()), in_comment=block.previous().userState() == 1,
        )

    def token_under_cursor(self) -> str:
        if self.ttl_completion_callback:
            context = self._ttl_context()
            return context.prefix if context else ""
        cursor = self.textCursor()
        position = cursor.positionInBlock()
        text = cursor.block().text()
        start = position
        while start > 0 and text[start - 1] in COMPLETION_TOKEN_CHARS:
            start -= 1
        end = position
        while end < len(text) and text[end] in COMPLETION_TOKEN_CHARS:
            end += 1
        return text[start:end]

    def insert_completion(self, completion: str) -> None:
        cursor = self.textCursor()
        if self.ttl_completion_callback:
            context = self._ttl_context()
            if context is None:
                return
            # TTL names are ASCII. Replace the whole identifier, including
            # any suffix to the right of the caret, without consuming operators.
            position = cursor.position()
            cursor.setPosition(position - len(context.prefix))
            cursor.setPosition(position + len(context.suffix), QTextCursor.MoveMode.KeepAnchor)
        else:
            token = self.token_under_cursor()
            if token:
                cursor.movePosition(QTextCursor.MoveOperation.Left, QTextCursor.MoveMode.KeepAnchor, len(token))
        cursor.insertText(completion)
        self.setTextCursor(cursor)

    def accept_current_completion(self) -> None:
        if not self.completer:
            return
        completion = resolve_completion_text(self.completer)
        if completion:
            self.insert_completion(completion)
        self.completer.popup().hide()

    def navigate_completion(self, key: Qt.Key) -> None:
        move_completion_selection(self.completer, key)

    def show_completions(self, *, forced: bool = False) -> None:
        if not self.completer:
            return
        if self.ttl_completion_callback:
            context = self._ttl_context()
            if context is None or (not forced and len(context.prefix) < 2):
                self.completer.popup().hide()
                return
            token = context.prefix
            self.ttl_completion_callback(context)
        else:
            token = self.token_under_cursor()
            if self.completion_refresh_callback:
                self.completion_refresh_callback(token)
            if not forced and len(token) < 2:
                self.completer.popup().hide()
                return
        self.completer.setCompletionPrefix(token)
        if self.completer.completionCount() <= 0:
            self.completer.popup().hide()
            return
        popup = self.completer.popup()
        popup.setFont(self.font())
        first_index = self.completer.completionModel().index(0, 0)
        if first_index.isValid():
            self.completer.setCurrentRow(0)
            popup.setCurrentIndex(first_index)
        rect = self.cursorRect()
        width = popup.sizeHintForColumn(0) + 6
        if self.completer.completionModel().rowCount() > self.completer.maxVisibleItems():
            width += popup.verticalScrollBar().sizeHint().width()
        width = max(width, self.fontMetrics().horizontalAdvance(token) + 60)
        rect.setWidth(min(width, 560))
        rect.setHeight(rect.height() + 8)  # nudge the popup a little below the input line
        self.completer.complete(rect)

    def eventFilter(self, watched, event) -> bool:
        try:
            popup = self.completer.popup() if self.completer else None
        except RuntimeError:
            return False
        if (
            popup is not None
            and watched is popup
            and event.type() == QEvent.Type.KeyPress
            and popup.isVisible()
        ):
            action = classify_completion_key(event.key())
            if action == NAVIGATE:
                self.navigate_completion(event.key())
                return True
            if action == ACCEPT:
                self.accept_current_completion()
                return True
            if action == DISMISS:
                # Enter closes the popup without accepting, then inserts a newline —
                # only Tab accepts, matching the terminal.
                popup.hide()
                self.insertPlainText("\n")
                return True
            if action == CANCEL:
                popup.hide()
                return True
        return super().eventFilter(watched, event)

    def event(self, event) -> bool:
        if (
            event.type() == QEvent.Type.ShortcutOverride
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
            and event.key() in {Qt.Key.Key_F, Qt.Key.Key_H, Qt.Key.Key_S}
        ):
            event.accept()
            return True
        return super().event(event)

    def wheelEvent(self, event) -> None:
        if self.font_zoom_callback and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = 1 if event.angleDelta().y() > 0 else -1
            self.font_zoom_callback(delta)
            event.accept()
            return
        super().wheelEvent(event)

    def _copy_current_line(self) -> None:
        """Ctrl+C with no selection copies the whole current line (with its newline),
        like VS Code / Notepad++."""
        QApplication.clipboard().setText(self.textCursor().block().text() + "\n")

    def _cut_current_line(self) -> None:
        """Ctrl+X with no selection cuts the whole current line, newline included —
        and for the last line takes the *preceding* newline so no empty line is left."""
        block = self.textCursor().block()
        text = block.text()
        cursor = QTextCursor(self.document())
        if block.next().isValid():
            cursor.setPosition(block.position())
            cursor.setPosition(block.next().position(), QTextCursor.MoveMode.KeepAnchor)
        elif block.previous().isValid():
            previous = block.previous()
            cursor.setPosition(previous.position() + len(previous.text()))
            cursor.setPosition(block.position() + len(text), QTextCursor.MoveMode.KeepAnchor)
        else:
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + len(text), QTextCursor.MoveMode.KeepAnchor)
        cursor.beginEditBlock()
        cursor.removeSelectedText()
        cursor.endEditBlock()
        QApplication.clipboard().setText(text + "\n")

    def _paste_clipboard(self) -> None:
        clip = QApplication.clipboard().text()
        if not clip:
            return
        cursor = self.textCursor()
        if cursor.hasSelection() or not clip.endswith("\n"):
            cursor.insertText(clip)
            self.setTextCursor(cursor)
            return
        # Whole-line paste (clipboard holds full lines, nothing selected): insert the
        # line(s) above the current one and keep the caret on its original text.
        position = cursor.position()
        line_cursor = QTextCursor(self.document())
        line_cursor.setPosition(cursor.block().position())
        line_cursor.beginEditBlock()
        line_cursor.insertText(clip)
        line_cursor.endEditBlock()
        restored = self.textCursor()
        restored.setPosition(min(position + len(clip), self.document().characterCount() - 1))
        self.setTextCursor(restored)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_F and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.find_callback:
                self.find_callback()
                event.accept()
                return
        if event.key() == Qt.Key.Key_H and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if self.replace_callback:
                self.replace_callback()
                event.accept()
                return
        if event.key() == Qt.Key.Key_S and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                if self.save_as_callback:
                    self.save_as_callback()
                    event.accept()
                    return
            elif self.save_callback:
                self.save_callback()
                event.accept()
                return
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            if event.key() in (Qt.Key.Key_C, Qt.Key.Key_X) and not self.textCursor().hasSelection():
                if event.key() == Qt.Key.Key_C:
                    self._copy_current_line()
                else:
                    self._cut_current_line()
                event.accept()
                return
            if event.key() == Qt.Key.Key_V:
                self._paste_clipboard()
                event.accept()
                return
        if self.completer and self.completer.popup().isVisible():
            action = classify_completion_key(event.key())
            if action == NAVIGATE:
                self.navigate_completion(event.key())
                event.accept()
                return
            if action == ACCEPT:
                self.accept_current_completion()
                event.accept()
                return
            if action == CANCEL:
                self.completer.popup().hide()
                event.accept()
                return
            if action == DISMISS:
                # Enter closes the popup without accepting, then falls through so the
                # base class inserts a newline — only Tab accepts, like the terminal.
                self.completer.popup().hide()
        is_completion_shortcut = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier) and event.key() == Qt.Key.Key_Space
        if not is_completion_shortcut:
            super().keyPressEvent(event)
        if is_completion_shortcut:
            self.show_completions(forced=True)
            return
        if event.text() and event.text()[-1] in COMPLETION_TOKEN_CHARS:
            self.show_completions()
        elif self.completer:
            self.completer.popup().hide()


class CommandFileEditorDialog(QDialog):
    stateChanged = Signal()

    def __init__(
        self,
        *,
        sources: CommandEditorSources,
        path: Path | None = None,
        draft_name: str = "Untitled",
        draft_language: str = "cpz",
        ttl_working_dir: Path | None = None,
        run_callback: Callable[[str | TtlDraft, Path | None], None] | None = None,
        font_change_callback: Callable[[int], None] | None = None,
        quick_files_supplier: Callable[[], list[QuickFile]] | None = None,
        quick_action_callbacks: CommandEditorQuickActionCallbacks | None = None,
        file_service: CommandFileService | None = None,
        run_target_service: CommandRunTargetService | None = None,
        theme_palette: ThemePalette | None = None,
        workspace_drawer_page_callback: Callable[[int], None] | None = None,
        workspace_drawer_width_callback: Callable[[int, object], None] | None = None,
        command_palette_callback: Callable[[], None] | None = None,
        embedded: bool = False,
        show_run_button: bool = True,
        show_workspace_side_panel: bool = False,
        notify_load_errors: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.sources = sources
        self.path = path
        self.draft_name = draft_name
        self.is_ttl = is_ttl(path) if path else draft_language == "ttl"
        self.ttl_working_dir = ttl_working_dir or default_ttl_draft_dir()
        # Set when the initial load of ``path`` failed (deleted/renamed/unreadable
        # file). The caller reports it — the constructor never blocks on a dialog
        # when notify_load_errors is False.
        self.load_error: str | None = None
        self.notify_load_errors = notify_load_errors
        self.run_callback = run_callback
        self.font_change_callback = font_change_callback
        self.quick_files_supplier = quick_files_supplier
        self.quick_action_callbacks = quick_action_callbacks or CommandEditorQuickActionCallbacks()
        self.file_service = file_service or CommandFileService()
        self.run_target_service = run_target_service
        self.workspace_drawer_page_callback = workspace_drawer_page_callback
        self.workspace_drawer_width_callback = workspace_drawer_width_callback
        self.command_palette_callback = command_palette_callback
        self._show_run_bar = self.run_target_service is not None and self.run_target_service.is_configured()
        self.embedded = embedded
        self.show_workspace_side_panel = show_workspace_side_panel
        self._local_quick_command_sort_mode = "Custom"
        self._local_quick_file_sort_mode = "Custom"
        self._quick_list_refreshing = False
        self._quick_file_list_refreshing = False
        self._applying_drawer_state = False
        self._dirty = False
        self.search_state = CommandSearchState()
        if self.embedded:
            self.setWindowFlags(Qt.WindowType.Widget)
        self.setWindowTitle("Command File Editor")
        # Embedded as a workspace tab the floor must stay below the pane's own minimum
        # (ui.tokens.WORKSPACE_PANE_MIN_W) — otherwise a squeezed pane can't shrink the
        # editor to fit and the command bar (Run button) spills past the pane's edge.
        # The bar copes by folding its controls into the ⋯ overflow as it narrows.
        if self.embedded:
            self.setMinimumSize(160, 220)
        else:
            self.setMinimumSize(620, 420)

        self.path_label = QLabel(self)
        self.path_label.setObjectName("editorPathLabel")
        self.path_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label = QLabel(self)
        self.status_label.setObjectName("editorStatusLabel")
        self.shortcut_save = QShortcut(QKeySequence("Ctrl+S"), self)
        self.shortcut_save.activated.connect(self.save)
        self.shortcut_save_as = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        self.shortcut_save_as.activated.connect(self.save_as)
        # Find/Replace are driven by the global edit.find / edit.replace commands
        # (Ctrl+F / Ctrl+H) which route to the active tab — a duplicate local
        # QShortcut here made Ctrl+F ambiguous app-wide and broke terminal search.

        self.warn_unknown = QCheckBox("Warn unknown commands", self)
        self.warn_unknown.setChecked(True)
        self.warn_unknown.toggled.connect(self._warn_unknown_changed)

        self.editor = CommandTextEdit(self)
        self.editor.setObjectName("commandFileEditor")
        self.editor.setFont(QFont("Cascadia Mono", 10))
        self.editor.set_save_callbacks(self.save, self.save_as)
        self.editor.set_find_callbacks(self.show_find_bar, self.show_replace_bar)
        if self.font_change_callback:
            self.editor.set_font_zoom_callback(self.font_change_callback)
        self.completion_model = QStringListModel(self)
        self.completer = QCompleter(self.completion_model, self)
        self.editor.setCompleter(self.completer)
        self.editor.set_completion_refresh_callback(self._refresh_completion_model)
        if self.is_ttl:
            self.editor.ttl_completion_callback = self._refresh_ttl_completions
        # Construct detached for TTL so even the first Qt rehighlight cannot
        # invoke the CPZ parser on a macro.
        self.highlighter = CommandFileHighlighter(
            self if self.is_ttl else self.editor.document(), self.sources
        )
        self.ttl_highlighter = TtlHighlighter(self.editor.document() if self.is_ttl else self)
        self._ttl_analysis = TtlAnalysis()
        self._ttl_warn_unknown = True
        self._ttl_summary = diagnostic_summary([])
        if theme_palette is not None:
            self.apply_theme_palette(theme_palette)
        self.editor.textChanged.connect(self._text_changed)

        # A draft has no extension yet. Opening or saving a file replaces
        # these controls with its path and the extension determines the mode.
        self._toolbar = QHBoxLayout()
        self._toolbar.setContentsMargins(8, 4, 6, 4)
        self._toolbar.setSpacing(3)
        source_row = QHBoxLayout()
        source_row.setSpacing(5)
        self._toolbar.addLayout(source_row, 1)
        self.language_label = QLabel("Language", self)
        self.language_label.setObjectName("editorSendLabel")
        self.language_combo = ChevronComboBox(self)
        self.language_combo.setAccessibleName("Script language")
        self.language_combo.setToolTip("CPZ Command Script (.cpz) or Tera Term Macro (.ttl)")
        self.language_combo.addItem("CPZ", "cpz")
        self.language_combo.addItem("TTL", "ttl")
        self.language_combo.setCurrentIndex(int(self.is_ttl))
        self.language_combo.currentIndexChanged.connect(self._draft_language_changed)
        self.working_folder_button = self._toolbar_icon("folder", "Choose working folder", self._choose_working_folder)
        self.working_folder_button.setText("Working folder…")
        source_row.addWidget(self.language_label)
        source_row.addWidget(self.language_combo)
        source_row.addWidget(self.working_folder_button)
        source_row.addWidget(self.path_label, 1)
        actions = QHBoxLayout()
        actions.setSpacing(3)
        actions.addStretch()
        self._toolbar.addLayout(actions)
        self.open_button = self._toolbar_icon("folder", "Open command file…", self.open_file)
        self.save_button = self._toolbar_icon("save", "Save (Ctrl+S)", self.save)
        self.save_as_button = self._toolbar_icon("save-as", "Save As… (Ctrl+Shift+S)", self.save_as)
        self.find_button = self._toolbar_icon("search", "Find (Ctrl+F)", self.show_find_bar)
        for button in (self.open_button, self.save_button, self.save_as_button, self.find_button):
            actions.addWidget(button)
        if not self.embedded:
            close_button = self._toolbar_icon("x", "Close", self.reject)
            actions.addWidget(close_button)

        line = QFrame(self)
        line.setObjectName("editorToolbarRule")
        line.setFrameShape(QFrame.Shape.HLine)

        self.editor_column = QWidget(self)
        self.editor_column.installEventFilter(self)
        editor_layout = QVBoxLayout(self.editor_column)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)
        editor_layout.addLayout(self._toolbar)
        editor_layout.addWidget(line)
        editor_layout.addWidget(self.editor, 1)
        editor_layout.addWidget(self._build_command_bar())

        # Floating find+replace overlay over the editor (Ctrl+F / Ctrl+H). Its
        # widgets are aliased onto the names the existing search logic expects.
        self.search_overlay = SearchOverlay(self.editor, with_replace=True, parent=self.editor_column)
        self.search_input = self.search_overlay.search_field
        self.replace_input = self.search_overlay.replace_field
        self.case_sensitive_check = self.search_overlay.case_button
        self.search_count_label = self.search_overlay.count_label
        self.search_input.textChanged.connect(lambda _: self.refresh_search_matches(reset=True))
        self.case_sensitive_check.toggled.connect(lambda _: self.refresh_search_matches(reset=True))
        self.search_overlay.findNext.connect(self.find_next)
        self.search_overlay.findPrevious.connect(self.find_previous)
        self.search_overlay.replaceOne.connect(self.replace_current)
        self.search_overlay.replaceAll.connect(self.replace_all)
        self.search_overlay.closeRequested.connect(self.hide_find_replace_bar)

        if self.show_workspace_side_panel:
            root_layout = QHBoxLayout(self)
            root_layout.setContentsMargins(0, 0, 0, 0)
            root_layout.setSpacing(0)
            self.workspace_splitter = QSplitter(Qt.Orientation.Horizontal, self)
            self.workspace_splitter.setChildrenCollapsible(False)
            self.workspace_splitter.setHandleWidth(SPLITTER_HANDLE)
            self.workspace_splitter.splitterMoved.connect(self._workspace_drawer_resized)
            self.workspace_splitter.addWidget(self._build_workspace_side_panel())
            self.workspace_splitter.addWidget(self.editor_column)
            self.workspace_splitter.setStretchFactor(0, 0)
            self.workspace_splitter.setStretchFactor(1, 1)
            root_layout.addWidget(self.workspace_splitter, 1)
        else:
            layout = QVBoxLayout(self)
            layout.addWidget(self.editor_column, 1)

        if self.path:
            self.load_path(self.path, notify_errors=self.notify_load_errors)
        else:
            self._update_draft_controls()
            self.editor.setPlainText("")
            self._dirty = False
            self.update_window_state()
            self.update_validation_status()
        self._refresh_completion_model()
        self.refresh_workspace_side_panel()
        self.refresh_run_targets()

    def _select_workspace_drawer_page(self, index: int) -> None:
        if not hasattr(self, "workspace_drawer"):
            return
        if self.workspace_drawer_page_callback is not None:
            self.workspace_drawer_page_callback(index)
            return
        self.workspace_drawer.select_page(index)

    def apply_drawer_state(self, collapsed: bool, width: int, page_index: int | None = None) -> None:
        if not hasattr(self, "workspace_drawer"):
            return
        self._applying_drawer_state = True
        if page_index is not None:
            self.workspace_drawer.select_page(page_index)
        self.workspace_drawer.panel.setVisible(not collapsed)
        rail_width = max(1, self.workspace_drawer.rail.maximumWidth())
        try:
            if collapsed:
                self.workspace_drawer.setMinimumWidth(rail_width)
                self.workspace_drawer.setMaximumWidth(rail_width)
                if hasattr(self, "workspace_splitter"):
                    self.workspace_splitter.setSizes([rail_width, max(700, self.width() - rail_width)])
                return
            drawer_width = max(220, min(width, 520))
            self.workspace_drawer.setMinimumWidth(DRAWER_MIN_W)
            self.workspace_drawer.setMaximumWidth(DRAWER_MAX_W)
            if hasattr(self, "workspace_splitter"):
                self.workspace_splitter.setSizes([drawer_width, max(700, self.width() - drawer_width)])
        finally:
            self._applying_drawer_state = False

    def _workspace_drawer_resized(self, pos: int, index: int) -> None:
        if self._applying_drawer_state or not hasattr(self, "workspace_splitter"):
            return
        if not hasattr(self, "workspace_drawer") or self.workspace_drawer.panel.isHidden():
            return
        sizes = self.workspace_splitter.sizes()
        if sizes and self.workspace_drawer_width_callback is not None:
            self.workspace_drawer_width_callback(sizes[0], self)

    def _quick_action_callback(self, name: str) -> Callable | None:
        return getattr(self.quick_action_callbacks, name, None)

    def _quick_commands(self) -> list[QuickCommand]:
        supplier = self._quick_action_callback("quick_commands_supplier")
        return list(supplier()) if supplier else list(self.sources.quick_commands)

    def _quick_files(self) -> list[QuickFile]:
        supplier = self._quick_action_callback("quick_files_supplier") or self.quick_files_supplier
        return list(supplier()) if supplier else []

    def _quick_command_sort_mode(self) -> str:
        supplier = self._quick_action_callback("quick_command_sort_mode_supplier")
        mode = str(supplier()) if supplier else self._local_quick_command_sort_mode
        return mode if mode in QUICK_COMMAND_SORT_MODES else "Custom"

    def _quick_file_sort_mode(self) -> str:
        supplier = self._quick_action_callback("quick_file_sort_mode_supplier")
        mode = str(supplier()) if supplier else self._local_quick_file_sort_mode
        return mode if mode in QUICK_FILE_SORT_MODES else "Custom"

    def _quick_command_groups(self) -> list[str]:
        supplier = self._quick_action_callback("quick_command_groups_supplier")
        if supplier:
            return list(supplier())
        names = {quick_group_name(command.group) for command in self._quick_commands()}
        return sorted(names, key=str.casefold)

    def _quick_command_hidden_groups(self) -> list[str]:
        supplier = self._quick_action_callback("quick_command_hidden_groups_supplier")
        if supplier:
            return list(supplier())
        return list(self.sources.quick_command_hidden_groups)

    def _visible_quick_commands(self) -> list[QuickCommand]:
        supplier = self._quick_action_callback("visible_quick_commands_supplier")
        if supplier:
            return list(supplier())
        hidden = {group.casefold() for group in self._quick_command_hidden_groups()}
        commands = [
            command
            for command in self._quick_commands()
            if quick_group_name(command.group).casefold() not in hidden
        ]
        mode = self._quick_command_sort_mode()
        if mode == "Title":
            return sorted(
                commands,
                key=lambda command: (
                    command.display_label().casefold(),
                    quick_group_name(command.group).casefold(),
                    command.command.casefold(),
                ),
            )
        if mode == "Group":
            return sorted(
                commands,
                key=lambda command: (
                    quick_group_name(command.group).casefold(),
                    command.display_label().casefold(),
                    command.command.casefold(),
                ),
            )
        return commands

    def _visible_quick_files(self) -> list[QuickFile]:
        supplier = self._quick_action_callback("visible_quick_files_supplier")
        quick_files = list(supplier()) if supplier else self._quick_files()
        if supplier:
            return quick_files
        mode = self._quick_file_sort_mode()
        if mode == "Title":
            return sorted(
                quick_files,
                key=lambda quick_file: (
                    quick_file_display_text(quick_file).casefold(),
                    quick_file.path.casefold(),
                ),
            )
        if mode == "Path":
            return sorted(
                quick_files,
                key=lambda quick_file: (
                    quick_file.path.casefold(),
                    quick_file_display_text(quick_file).casefold(),
                ),
            )
        return quick_files

    def _can_manually_reorder_quick_commands(self) -> bool:
        hidden = {group.casefold() for group in self._quick_command_hidden_groups()}
        group_names = {group.casefold() for group in self._quick_command_groups()}
        hidden_active = any(group in group_names for group in hidden)
        return (
            self._quick_command_sort_mode() == "Custom"
            and not hidden_active
            and self._quick_action_callback("reorder_quick_commands") is not None
        )

    def _set_quick_command_group_visible(self, group: str, visible: bool) -> None:
        callback = self._quick_action_callback("set_quick_command_group_visible")
        if callback:
            callback(group, visible)
            return
        group = quick_group_name(group)
        hidden = [
            hidden_group
            for hidden_group in self.sources.quick_command_hidden_groups
            if hidden_group.casefold() != group.casefold()
        ]
        if not visible:
            hidden.append(group)
        self.sources.quick_command_hidden_groups = hidden
        self.refresh_workspace_side_panel()
        self._refresh_completion_model()

    def _show_all_quick_command_groups(self) -> None:
        callback = self._quick_action_callback("show_all_quick_command_groups")
        if callback:
            callback()
            return
        self.sources.quick_command_hidden_groups = []
        self.refresh_workspace_side_panel()
        self._refresh_completion_model()

    def _hide_all_quick_command_groups(self) -> None:
        callback = self._quick_action_callback("hide_all_quick_command_groups")
        if callback:
            callback()
            return
        self.sources.quick_command_hidden_groups = self._quick_command_groups()
        self.refresh_workspace_side_panel()
        self._refresh_completion_model()

    def _quick_sort_changed(self) -> None:
        mode = self.quick_sort_combo.currentData()
        if not mode:
            return
        callback = self._quick_action_callback("set_quick_command_sort_mode")
        if callback:
            callback(str(mode))
            return
        self._local_quick_command_sort_mode = str(mode)
        self.refresh_workspace_side_panel()

    def _quick_file_sort_changed(self) -> None:
        mode = self.quick_file_sort_combo.currentData()
        if not mode:
            return
        callback = self._quick_action_callback("set_quick_file_sort_mode")
        if callback:
            callback(str(mode))
            return
        self._local_quick_file_sort_mode = str(mode)
        self.refresh_workspace_side_panel()

    def _add_menu_action(
        self,
        menu: QMenu,
        text: str,
        callback: Callable[[], None],
        *,
        icon: QStyle.StandardPixmap | None = None,
        enabled: bool = True,
    ) -> QAction:
        action = QAction(text, menu)
        if icon is not None:
            action.setIcon(build_icon(icon))
        action.setEnabled(enabled)
        action.triggered.connect(lambda _checked=False, callback=callback: callback())
        menu.addAction(action)
        return action

    def _refresh_quick_command_controls(self) -> None:
        if not hasattr(self, "quick_sort_combo"):
            return
        mode = self._quick_command_sort_mode()
        self.quick_sort_combo.blockSignals(True)
        index = self.quick_sort_combo.findData(mode)
        if index >= 0:
            self.quick_sort_combo.setCurrentIndex(index)
        self.quick_sort_combo.blockSignals(False)

        groups = self._quick_command_groups()
        hidden = {group.casefold() for group in self._quick_command_hidden_groups()}
        visible_count = sum(1 for group in groups if group.casefold() not in hidden)
        total_count = len(groups)
        if total_count == 0:
            group_text = "Groups: None"
        elif visible_count == total_count:
            group_text = "Groups: All"
        elif visible_count == 0:
            group_text = "Groups: Hidden"
        else:
            group_text = f"Groups: {visible_count}/{total_count}"
        self.quick_group_button.setText(group_text)

        old_menu = self.quick_group_button.menu()
        if old_menu is not None:
            old_menu.deleteLater()
        menu = QMenu(self.quick_group_button)
        self._add_menu_action(
            menu,
            "Show All Groups",
            self._show_all_quick_command_groups,
            icon=QStyle.StandardPixmap.SP_DialogApplyButton,
            enabled=total_count > 0 and visible_count < total_count,
        )
        self._add_menu_action(
            menu,
            "Hide All Groups",
            self._hide_all_quick_command_groups,
            icon=QStyle.StandardPixmap.SP_TrashIcon,
            enabled=total_count > 0 and visible_count > 0,
        )
        if groups:
            menu.addSeparator()
            for group in groups:
                action = QAction(group, menu)
                action.setCheckable(True)
                action.setChecked(group.casefold() not in hidden)
                action.toggled.connect(lambda checked, group=group: self._set_quick_command_group_visible(group, checked))
                menu.addAction(action)
        else:
            action = QAction("No groups yet", menu)
            action.setEnabled(False)
            menu.addAction(action)
        self.quick_group_button.setMenu(menu)

        can_reorder = self._can_manually_reorder_quick_commands()
        self.quick_command_list.setDragEnabled(can_reorder)
        self.quick_command_list.setAcceptDrops(can_reorder)
        self.quick_command_list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
            if can_reorder
            else QAbstractItemView.DragDropMode.NoDragDrop
        )
        self.quick_command_move_up_button.setEnabled(can_reorder and self.selected_quick_command_id() != "")
        self.quick_command_move_down_button.setEnabled(can_reorder and self.selected_quick_command_id() != "")
        if can_reorder:
            self.quick_command_list.setToolTip("Right-click a saved command for actions. Press and drag to reorder.")
        else:
            self.quick_command_list.setToolTip("Reorder is available only in Custom order with all groups visible.")

    def _refresh_quick_file_controls(self) -> None:
        if not hasattr(self, "quick_file_sort_combo"):
            return
        mode = self._quick_file_sort_mode()
        self.quick_file_sort_combo.blockSignals(True)
        index = self.quick_file_sort_combo.findData(mode)
        if index >= 0:
            self.quick_file_sort_combo.setCurrentIndex(index)
        self.quick_file_sort_combo.blockSignals(False)

        can_reorder = self._quick_action_callback("reorder_quick_files") is not None
        self.quick_file_list.setDragEnabled(can_reorder)
        self.quick_file_list.setAcceptDrops(can_reorder)
        self.quick_file_list.setDragDropMode(
            QAbstractItemView.DragDropMode.InternalMove
            if can_reorder
            else QAbstractItemView.DragDropMode.NoDragDrop
        )
        self.quick_file_move_up_button.setEnabled(can_reorder and self.selected_quick_file_id() != "")
        self.quick_file_move_down_button.setEnabled(can_reorder and self.selected_quick_file_id() != "")
        if can_reorder and mode == "Custom":
            self.quick_file_list.setToolTip("Double-click a saved command file to open it. Press and drag to reorder.")
        elif can_reorder:
            self.quick_file_list.setToolTip("Double-click to open. Dragging or moving a file switches this list to Custom order.")
        else:
            self.quick_file_list.setToolTip("Double-click or press Open to load the saved file into this editor.")

    def _refresh_quick_action_buttons(self) -> None:
        command_id = self.selected_quick_command_id()
        command_count = len(self._quick_commands())
        self.insert_quick_command_button.setEnabled(bool(command_id))
        self.add_quick_command_button.setEnabled(self._quick_action_callback("add_quick_command") is not None)
        self.edit_quick_command_button.setEnabled(bool(command_id) and self._quick_action_callback("edit_quick_command") is not None)
        self.delete_quick_command_button.setEnabled(bool(command_id) and self._quick_action_callback("delete_quick_command") is not None)
        self.import_quick_commands_button.setEnabled(self._quick_action_callback("import_quick_commands_csv") is not None)
        self.export_quick_commands_button.setEnabled(command_count > 0 and self._quick_action_callback("export_quick_commands_csv") is not None)

        file_id = self.selected_quick_file_id()
        file_count = len(self._quick_files())
        self.open_quick_file_button.setEnabled(bool(file_id))
        self.add_quick_file_button.setEnabled(self._quick_action_callback("add_quick_file") is not None)
        self.edit_quick_file_button.setEnabled(bool(file_id) and self._quick_action_callback("edit_quick_file") is not None)
        self.delete_quick_file_button.setEnabled(bool(file_id) and self._quick_action_callback("delete_quick_file") is not None)
        self.import_quick_files_button.setEnabled(self._quick_action_callback("import_quick_files_csv") is not None)
        self.export_quick_files_button.setEnabled(file_count > 0 and self._quick_action_callback("export_quick_files_csv") is not None)
        self._refresh_quick_command_controls()
        self._refresh_quick_file_controls()

    def _run_optional_quick_action(self, name: str, *args) -> None:
        callback = self._quick_action_callback(name)
        if callback:
            callback(*args)

    def _edit_selected_quick_command(self) -> None:
        command_id = self.selected_quick_command_id()
        if command_id:
            self._run_optional_quick_action("edit_quick_command", command_id)

    def _delete_selected_quick_command(self) -> None:
        command_id = self.selected_quick_command_id()
        if command_id:
            self._run_optional_quick_action("delete_quick_command", command_id)

    def _move_selected_quick_command(self, direction: int) -> None:
        command_id = self.selected_quick_command_id()
        if command_id:
            self._run_optional_quick_action("move_quick_command", command_id, direction)

    def _edit_selected_quick_file(self) -> None:
        quick_file_id = self.selected_quick_file_id()
        if quick_file_id:
            self._run_optional_quick_action("edit_quick_file", quick_file_id)

    def _delete_selected_quick_file(self) -> None:
        quick_file_id = self.selected_quick_file_id()
        if quick_file_id:
            self._run_optional_quick_action("delete_quick_file", quick_file_id)

    def _move_selected_quick_file(self, direction: int) -> None:
        quick_file_id = self.selected_quick_file_id()
        if not quick_file_id:
            return
        reorder = self._quick_action_callback("reorder_quick_files")
        if reorder:
            reorder(item_ids_in_order(self.quick_file_list), quick_file_id, True)
        self._run_optional_quick_action("move_quick_file", quick_file_id, direction)

    def _persist_quick_command_order(self) -> None:
        if self._quick_list_refreshing or not self._can_manually_reorder_quick_commands():
            return
        callback = self._quick_action_callback("reorder_quick_commands")
        if callback:
            callback(item_ids_in_order(self.quick_command_list), self.selected_quick_command_id())

    def _persist_quick_file_order(self) -> None:
        if self._quick_file_list_refreshing:
            return
        callback = self._quick_action_callback("reorder_quick_files")
        if callback:
            callback(item_ids_in_order(self.quick_file_list), self.selected_quick_file_id(), True)

    def _build_workspace_side_panel(self) -> QWidget:
        drawer = QuickActionsSidebar(
            actions=QuickActionsSidebarActions(
                command_primary=self.dispatch_selected_quick_command,
                file_primary=self.dispatch_selected_quick_file,
                add_command=lambda: self._run_optional_quick_action("add_quick_command"),
                edit_command=self._edit_selected_quick_command,
                delete_command=self._delete_selected_quick_command,
                move_command_up=lambda: self._move_selected_quick_command(-1),
                move_command_down=lambda: self._move_selected_quick_command(1),
                import_commands=lambda: self._run_optional_quick_action("import_quick_commands_csv"),
                export_commands=lambda: self._run_optional_quick_action("export_quick_commands_csv"),
                add_file=lambda: self._run_optional_quick_action("add_quick_file"),
                edit_file=self._edit_selected_quick_file,
                delete_file=self._delete_selected_quick_file,
                move_file_up=lambda: self._move_selected_quick_file(-1),
                move_file_down=lambda: self._move_selected_quick_file(1),
                import_files=lambda: self._run_optional_quick_action("import_quick_files_csv"),
                export_files=lambda: self._run_optional_quick_action("export_quick_files_csv"),
            ),
            command_primary_label="Insert",
            file_primary_label="Open",
            command_tooltip="Right-click a saved command for actions. Press and drag to reorder.",
            file_tooltip="Double-click a saved command file to open it. Press and drag to reorder.",
            command_double_clicked=self.dispatch_selected_quick_command,
            file_double_clicked=self.dispatch_selected_quick_file,
            command_sort_changed=self._quick_sort_changed,
            file_sort_changed=self._quick_file_sort_changed,
            command_order_changed=self._persist_quick_command_order,
            file_order_changed=self._persist_quick_file_order,
            command_selection_changed=self._refresh_quick_action_buttons,
            file_selection_changed=self._refresh_quick_action_buttons,
            settings_callback=self.command_palette_callback,
            on_page_requested=self._select_workspace_drawer_page,
            parent=self,
        )
        self.quick_command_list = drawer.quick_command_list
        self.quick_file_list = drawer.quick_file_list
        self.quick_sort_combo = drawer.quick_sort_combo
        self.quick_group_button = drawer.quick_group_button
        self.quick_file_sort_combo = drawer.quick_file_sort_combo
        self.insert_quick_command_button = drawer.command_primary_button
        self.open_quick_file_button = drawer.file_primary_button
        self.add_quick_command_button = drawer.add_command_button
        self.edit_quick_command_button = drawer.edit_command_button
        self.delete_quick_command_button = drawer.delete_command_button
        self.quick_command_move_up_button = drawer.quick_command_move_up_button
        self.quick_command_move_down_button = drawer.quick_command_move_down_button
        self.import_quick_commands_button = drawer.import_quick_commands_button
        self.export_quick_commands_button = drawer.export_quick_commands_button
        self.add_quick_file_button = drawer.add_file_button
        self.edit_quick_file_button = drawer.edit_file_button
        self.delete_quick_file_button = drawer.delete_file_button
        self.quick_file_move_up_button = drawer.quick_file_move_up_button
        self.quick_file_move_down_button = drawer.quick_file_move_down_button
        self.import_quick_files_button = drawer.import_quick_files_button
        self.export_quick_files_button = drawer.export_quick_files_button
        self.workspace_drawer = drawer
        self.workspace_drawer_pages = drawer.pages
        self.workspace_drawer_rail = drawer.rail
        self.quick_actions_panel = drawer
        return drawer

    def _build_command_bar(self) -> QWidget:
        """Bottom status/command bar: validation status + line-wrap toggle +
        the (shrunk) send-to target + a green Run button."""
        bar = QFrame(self)
        bar.setObjectName("commandBar")
        self._command_bar = bar
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(6)
        self.status_label.setParent(bar)
        # Let the status text yield its space as the bar narrows (it's mirrored in the
        # window footer), so the controls have room before they fold into ⋯.
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.status_label, 1)
        layout.addWidget(self.warn_unknown)
        self.wrap_toggle = self._status_toggle("wrap", "Wrap long lines", self._toggle_wrap)
        self.wrap_toggle.setChecked(True)  # QTextEdit wraps to widget width by default
        layout.addWidget(self.wrap_toggle)
        # ⋯ overflow: as the bar narrows these secondary controls fold into its menu,
        # keeping only the Run button (mirrors the terminal's command bar).
        self.command_overflow_button = QToolButton(bar)
        self.command_overflow_button.setObjectName("commandBarOverflow")
        self.command_overflow_button.setText("⋯")
        self.command_overflow_button.setToolTip("More controls")
        self.command_overflow_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.command_overflow_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.command_overflow_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._command_overflow_menu = QMenu(self.command_overflow_button)
        self._command_overflow_menu.aboutToShow.connect(self._build_command_overflow_menu)
        self.command_overflow_button.setMenu(self._command_overflow_menu)
        self.command_overflow_button.hide()
        self._overflow_collapsed: set = set()
        if self._show_run_bar:
            self._send_label = QLabel("Send to", bar)
            self._send_label.setObjectName("editorSendLabel")
            self.run_target_combo = ChevronComboBox(bar)
            self.run_target_combo.setMinimumWidth(110)
            self.run_target_combo.setMaximumWidth(210)
            self.run_target_combo.setToolTip("Run target terminal")
            self.ttl_raw_eol = QCheckBox("Use script line endings", bar)
            self.ttl_raw_eol.setVisible(self.is_ttl)
            self.ttl_raw_eol.setToolTip(
                "<b>Unchecked (default)</b> — Match manual commands.<br>"
                "On a CRLF terminal, <code>sendln</code> sends CRLF.<br>"
                "<b>Checked</b> — Keep the script’s exact bytes.<br>"
                "In this mode, <code>sendln</code> always sends CR.<br><br>"
                "This also applies to a final CR (<code>#13</code>) in text.<br>"
                "If the terminal uses <b>None</b>, both modes keep CR.<br>"
                "LF, CRLF and <code>sendbinary</code> stay unchanged."
            )
            self.run_button = QPushButton("Run", bar)
            self.run_button.setObjectName("editorRunButton")
            self.run_button.setCursor(Qt.CursorShape.PointingHandCursor)
            set_button_icon(self.run_button, "play", 12, "#ffffff")
            self.run_button.clicked.connect(self.send_to_selected_target)
            self.send_to_target_button = self.run_button  # back-compat alias
            layout.addWidget(self._send_label)
            layout.addWidget(self.run_target_combo)
            layout.addWidget(self.ttl_raw_eol)
            layout.addWidget(self.command_overflow_button)
            layout.addWidget(self.run_button)
        elif self.font_change_callback and not self.embedded:
            layout.addWidget(self.command_overflow_button)
            self._add_font_controls(layout, bar)
        else:
            layout.addWidget(self.command_overflow_button)
        bar.installEventFilter(self)
        return bar

    def eventFilter(self, watched, event) -> bool:
        if watched is getattr(self, "_command_bar", None) and event.type() == QEvent.Type.Resize:
            self._relayout_command_bar()
        if watched is getattr(self, "editor_column", None) and event.type() == QEvent.Type.Resize:
            self._update_draft_controls()
        return super().eventFilter(watched, event)

    def _update_draft_controls(self) -> None:
        draft = self.path is None
        width = self.editor_column.width()
        compact = width < 490
        # A split pane can be narrower than the language picker and file actions.
        self._toolbar.setDirection(
            QHBoxLayout.Direction.TopToBottom if draft and width < 285 else QHBoxLayout.Direction.LeftToRight
        )
        self.language_label.setVisible(draft and not compact)
        self.language_combo.setVisible(draft)
        self.working_folder_button.setVisible(draft and self.is_ttl)
        self.working_folder_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonIconOnly if compact else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        if draft and self.is_ttl:
            self.working_folder_button.setToolTip(
                f"Choose the folder for temporary macros, includes and logs.\n{self.ttl_working_dir}"
            )
            self.path_label.setText(self.ttl_working_dir.name or str(self.ttl_working_dir))
            self.path_label.setToolTip(str(self.ttl_working_dir))
        else:
            self.path_label.setText(str(self.path) if self.path else "Unsaved command file")
            self.path_label.setToolTip(str(self.path) if self.path else "")

    def _draft_language_changed(self) -> None:
        if self.path is not None:
            return
        self._set_path(None, draft_language=self.language_combo.currentData())
        self.update_window_state()
        self.update_validation_status()
        self.editor.setFocus()

    def _choose_working_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "TTL Working Folder", str(self.ttl_working_dir))
        if folder:
            self.ttl_working_dir = Path(folder)
            self._update_draft_controls()
            self.stateChanged.emit()

    def _relayout_command_bar(self) -> None:
        """Fold secondary controls into ⋯ as the bar narrows, keeping Run visible."""
        if not hasattr(self, "command_overflow_button"):
            return
        groups = [[self.warn_unknown], [self.wrap_toggle]]
        fixed = []
        if self._show_run_bar:
            fixed = [self.run_button]
            if self.is_ttl:
                groups.append([self.ttl_raw_eol])
            else:
                self.ttl_raw_eol.hide()
            groups.append([self._send_label, self.run_target_combo])
        collapsed = fit_overflow_groups(self._command_bar, fixed, groups, self.command_overflow_button)
        self._overflow_collapsed = {widget for group in collapsed for widget in group}

    def _build_command_overflow_menu(self) -> None:
        menu = self._command_overflow_menu
        menu.clear()
        collapsed = self._overflow_collapsed
        show_eol = self._show_run_bar and self.ttl_raw_eol in collapsed
        menu.setToolTipsVisible(show_eol)
        if self.warn_unknown in collapsed:
            action = menu.addAction("Warn unknown commands")
            action.setCheckable(True)
            action.setChecked(self.warn_unknown.isChecked())
            action.triggered.connect(lambda checked: self.warn_unknown.setChecked(checked))
        if self.wrap_toggle in collapsed:
            action = menu.addAction("Wrap long lines")
            action.setCheckable(True)
            action.setChecked(self.wrap_toggle.isChecked())
            action.triggered.connect(lambda _checked=False: self.wrap_toggle.click())
        if show_eol:
            action = menu.addAction(self.ttl_raw_eol.text())
            action.setCheckable(True)
            action.setChecked(self.ttl_raw_eol.isChecked())
            action.setToolTip(self.ttl_raw_eol.toolTip())
            action.toggled.connect(self.ttl_raw_eol.setChecked)
        if self._show_run_bar and self.run_target_combo in collapsed:
            if not menu.isEmpty():
                menu.addSeparator()
            target_menu = menu.addMenu("Run on")
            for index in range(self.run_target_combo.count()):
                action = target_menu.addAction(self.run_target_combo.itemText(index))
                action.setCheckable(True)
                action.setChecked(index == self.run_target_combo.currentIndex())
                action.triggered.connect(
                    lambda _checked=False, idx=index: self.run_target_combo.setCurrentIndex(idx)
                )
        if menu.isEmpty():
            menu.addAction("No hidden controls").setEnabled(False)

    def _toolbar_icon(self, icon: str, tip: str, callback) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("editorToolButton")
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_button_icon(button, icon, 15)
        button.clicked.connect(callback)
        return button

    def _status_toggle(self, icon: str, tip: str, slot) -> QToolButton:
        button = QToolButton(self)
        button.setObjectName("statusToggleButton")
        button.setCheckable(True)
        button.setToolTip(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setProperty("iconName", icon)
        set_button_icon(button, icon, 14)
        button.toggled.connect(slot)
        return button

    def _toggle_wrap(self, checked: bool) -> None:
        self.editor.setLineWrapMode(
            QTextEdit.LineWrapMode.WidgetWidth if checked else QTextEdit.LineWrapMode.NoWrap
        )

    def _add_font_controls(self, layout: QHBoxLayout, parent: QWidget) -> None:
        font_label = QLabel("Font", parent)
        font_label.setObjectName("editorFontControlsLabel")
        font_label.setToolTip("Editor font size")
        font_down = QPushButton("-", parent)
        font_down.setObjectName("editorFontSizeButton")
        font_down.setFixedSize(QSize(FONT_BTN_W, FONT_BTN_H))
        font_down.setAccessibleName("Decrease editor font size")
        font_down.setToolTip("Decrease editor font size")
        font_down.clicked.connect(lambda: self.font_change_callback(-1) if self.font_change_callback else None)
        font_up = QPushButton("+", parent)
        font_up.setObjectName("editorFontSizeButton")
        font_up.setFixedSize(QSize(FONT_BTN_W, FONT_BTN_H))
        font_up.setAccessibleName("Increase editor font size")
        font_up.setToolTip("Increase editor font size")
        font_up.clicked.connect(lambda: self.font_change_callback(1) if self.font_change_callback else None)
        layout.addWidget(font_label)
        layout.addWidget(font_down)
        layout.addWidget(font_up)

    def setPlainText(self, text: str) -> None:
        self.editor.setPlainText(text)
        self._dirty = True
        self.update_window_state()
        self.update_validation_status()

    def text(self) -> str:
        return self.editor.toPlainText()

    def is_dirty(self) -> bool:
        return self._dirty

    def display_name(self) -> str:
        return self.path.name if self.path else self.draft_name

    def tab_title(self) -> str:
        suffix = " *" if self._dirty else ""
        return f"{self.display_name()}{suffix}"

    def status_summary(self) -> str:
        if self.is_ttl:
            return f"Tera Term | {self.display_name()} | {self._ttl_status()}"
        issues = self.sources.validation_issues(self.text(), warn_unknown=self.warn_unknown.isChecked())
        errors = len([issue for issue in issues if issue.severity == "error"])
        warnings = len(issues) - errors
        saved_state = "Unsaved" if self._dirty else "Saved"
        if errors:
            issue_text = f"{errors} error(s)"
        elif warnings:
            issue_text = f"{warnings} warning(s)"
        else:
            issue_text = "No syntax issues"
        return f"Command file | {self.display_name()} | {saved_state} | {issue_text}"

    def _ttl_status(self) -> str:
        state = "Unsaved" if self._dirty or self.path is None else "Saved"
        return f"{self._ttl_summary} · {state}"

    @property
    def ttl_diagnostics(self) -> list[Diagnostic]:
        return self._ttl_analysis.issues

    def _check_ttl(self) -> None:
        self._ttl_analysis = analyze_ttl(self.text(), warn_unknown=self._ttl_warn_unknown)
        self._ttl_summary = diagnostic_summary(self.ttl_diagnostics)
        self.editor.set_diagnostic_selections(self.ttl_highlighter.selections(self.ttl_diagnostics))
        details = [f"Line {issue.line_number} · {issue.message}" for issue in self.ttl_diagnostics[:10]]
        details.append("Tera Term checks the macro at runtime.")
        self.status_label.setToolTip("\n".join(details))

    def validation_errors(self) -> list[CommandValidationIssue]:
        if self.is_ttl:
            # Static TTL diagnostics are advisory. The native engine owns execution.
            return []
        return [
            issue
            for issue in self.sources.validation_issues(self.text(), warn_unknown=False)
            if issue.severity == "error"
        ]

    def apply_editor_font(self, font: QFont, line_spacing: int = 100) -> None:
        # Formatting can emit textChanged. A new draft or saved macro must
        # stay clean when the workspace applies its font and line spacing.
        with QSignalBlocker(self.editor) if self.is_ttl or self.path is None else nullcontext():
            self.editor.setFont(font)
            self.editor.document().setDefaultFont(font)
            self.editor.set_line_spacing(line_spacing)
        self.editor.update_line_number_area_width(0)

    def apply_theme_palette(self, theme: ThemePalette) -> None:
        self.editor.apply_theme_palette(theme)
        self.highlighter.apply_theme(theme)
        with QSignalBlocker(self.editor):
            self.ttl_highlighter.apply_theme(theme)
            if self.ttl_highlighter.document() is not None:
                self.editor.set_diagnostic_selections(self.ttl_highlighter.selections(self.ttl_diagnostics))

    def restore_text(self, text: str, *, dirty: bool) -> None:
        self.editor.setPlainText(text)
        self._dirty = dirty
        self.update_window_state()
        self.update_validation_status()

    def _warn_unknown_changed(self, checked: bool) -> None:
        if self.is_ttl:
            self._ttl_warn_unknown = checked
            self._check_ttl()
        else:
            self.highlighter.set_warn_unknown(checked)
        self.update_validation_status()

    def _text_changed(self) -> None:
        self._dirty = True
        if self.is_ttl:
            self._check_ttl()
        self._refresh_completion_model()
        self.refresh_search_matches(reset=False)
        self.update_window_state()
        self.update_validation_status()

    def _refresh_completion_model(self, prefix: str = "") -> None:
        if self.is_ttl:
            self.completion_model.setStringList([])
            self.editor.set_completion_descriptions({})
            return
        self.completion_model.setStringList(self.sources.suggestions(self.text(), prefix=prefix, exclude=prefix))
        set_descriptions = getattr(self.editor, "set_completion_descriptions", None)
        if callable(set_descriptions):
            set_descriptions(
                {
                    command.command: command.description.strip()
                    for command in self.sources.quick_commands
                    if command.description.strip()
                }
            )

    def _refresh_ttl_completions(self, context: CompletionContext) -> None:
        rows = ttl_suggestions(context, self._ttl_analysis)
        self.completion_model.setStringList(list(rows))
        self.editor.set_completion_descriptions(rows)

    def refresh_workspace_side_panel(self) -> None:
        if not hasattr(self, "quick_command_list"):
            return
        self.sources.quick_commands = self._quick_commands()
        self.sources.quick_command_hidden_groups = self._quick_command_hidden_groups()
        selected_command_id = self.selected_quick_command_id()
        self._quick_list_refreshing = True
        self._refresh_quick_command_controls()
        populate_quick_command_list(
            self.quick_command_list,
            self._visible_quick_commands(),
            selected_id=selected_command_id,
            label_limit=30,
            group_limit=10,
            draggable=self._can_manually_reorder_quick_commands(),
        )
        self._quick_list_refreshing = False

        selected_file_id = self.selected_quick_file_id()
        quick_files = self._visible_quick_files()
        self._quick_file_list_refreshing = True
        self._refresh_quick_file_controls()
        populate_quick_file_list(
            self.quick_file_list,
            quick_files,
            selected_id=selected_file_id,
            label_limit=32,
            draggable=self._quick_action_callback("reorder_quick_files") is not None,
        )
        self._quick_file_list_refreshing = False
        self._refresh_quick_action_buttons()
        self._refresh_completion_model()

    def refresh_run_targets(self) -> None:
        if not hasattr(self, "run_target_combo"):
            return
        selected_id = self.run_target_combo.currentData()
        self.run_target_combo.blockSignals(True)
        self.run_target_combo.clear()
        targets = self.run_target_service.targets() if self.run_target_service else []
        for target in targets:
            self.run_target_combo.addItem(target.label, target.id)
        if selected_id is not None:
            index = self.run_target_combo.findData(selected_id)
            if index >= 0:
                self.run_target_combo.setCurrentIndex(index)
        has_targets = self.run_target_combo.count() > 0
        if not has_targets:
            self.run_target_combo.addItem(NO_RUN_TARGET_LABEL, None)
        self.run_target_combo.setEnabled(has_targets)
        self.send_to_target_button.setEnabled(has_targets)
        self.run_target_combo.blockSignals(False)

    def selected_quick_command_id(self) -> str:
        return selected_item_id(self.quick_command_list) if hasattr(self, "quick_command_list") else ""

    def selected_quick_file_id(self) -> str:
        return selected_item_id(self.quick_file_list) if hasattr(self, "quick_file_list") else ""

    def selected_quick_command(self) -> QuickCommand | None:
        command_id = self.selected_quick_command_id()
        return next((command for command in self._quick_commands() if command.id == command_id), None)

    def selected_quick_file(self) -> QuickFile | None:
        quick_file_id = self.selected_quick_file_id()
        return next((quick_file for quick_file in self._quick_files() if quick_file.id == quick_file_id), None)

    def insert_selected_quick_command(self) -> None:
        command = self.selected_quick_command()
        if not command:
            return
        text = f"HEX {command.command}" if command.send_mode == "Hex Bytes" else command.command
        self.insert_text_at_cursor(text)

    def insert_text_at_cursor(self, text: str) -> None:
        if not text:
            return
        cursor = self.editor.textCursor()
        cursor.insertText(text)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def focus_input(self) -> None:
        """Focus the editor with the caret at the end of the document, so it is ready
        to type into (used on launch and tab activation)."""
        cursor = self.editor.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.editor.setTextCursor(cursor)
        self.editor.setFocus()

    def open_selected_quick_file(self) -> None:
        quick_file = self.selected_quick_file()
        if not quick_file:
            return
        if self.confirm_save_or_discard_if_dirty():
            self.load_path(Path(quick_file.path))

    def dispatch_selected_quick_command(self) -> None:
        callback = self._quick_action_callback("dispatch_quick_command")
        if callback:
            callback(self.selected_quick_command_id())
            return
        self.insert_selected_quick_command()

    def dispatch_selected_quick_file(self) -> None:
        callback = self._quick_action_callback("dispatch_quick_file")
        if callback:
            callback(self.selected_quick_file_id())
            return
        self.open_selected_quick_file()

    def set_workspace_drawer_visible(self, visible: bool) -> None:
        if not hasattr(self, "workspace_drawer"):
            return
        if visible:
            self.workspace_drawer.setVisible(True)
            return
        self.workspace_drawer.setVisible(False)
        self.workspace_drawer.setMinimumWidth(0)
        self.workspace_drawer.setMaximumWidth(0)
        if hasattr(self, "workspace_splitter"):
            self.workspace_splitter.setSizes([0, max(700, self.width())])

    def run_request(self) -> CommandRunRequest:
        directory = None
        if self.is_ttl and (self.path is None or self._dirty):
            directory = self.path.parent if self.path else self.ttl_working_dir
        return CommandRunRequest(
            self.text(), self.path, self.display_name(), ttl_snapshot_dir=directory,
            ttl_raw_eol=self.is_ttl and self._show_run_bar and self.ttl_raw_eol.isChecked(),
        )

    def send_to_selected_target(self) -> None:
        if not self.run_target_service:
            return
        self.refresh_run_targets()
        target_id = self.run_target_combo.currentData() if hasattr(self, "run_target_combo") else None
        if target_id is None:
            QApplication.beep()
            return
        errors = self.validation_errors()
        if errors:
            self.update_validation_status()
            QApplication.beep()
            return
        if not self.run_target_service.run(self.run_request(), int(target_id)):
            QApplication.beep()

    def show_find_bar(self) -> None:
        self._open_search(show_replace=False)

    def show_replace_bar(self) -> None:
        self._open_search(show_replace=True)

    def _open_search(self, *, show_replace: bool) -> None:
        selection = self.editor.textCursor().selectedText()
        seed = selection if "\u2029" not in selection else ""
        self.search_overlay.open_for(seed, replace=show_replace)
        self.refresh_search_matches(reset=True)

    def hide_find_replace_bar(self) -> None:
        self.search_overlay.hide()
        self.search_state.clear()
        self.editor.set_search_highlights([])
        self.editor.setFocus()

    def refresh_search_matches(self, *, reset: bool) -> None:
        if not hasattr(self, "search_input"):
            return
        cursor_position = self.editor.textCursor().selectionStart()
        match = self.search_state.refresh(
            self.text(),
            self.search_input.text(),
            case_sensitive=self.case_sensitive_check.isChecked(),
            cursor_position=cursor_position,
            reset=reset,
        )
        if match is None:
            self.search_count_label.setText("0/0")
            self.editor.set_search_highlights([])
            return
        self._select_current_search_match()

    def _select_current_search_match(self) -> None:
        match = self.search_state.current_match
        if match is None:
            self.search_count_label.setText("0/0")
            self.editor.set_search_highlights(self.search_state.matches, self.search_state.current_index)
            return
        start, end = match
        cursor = self.editor.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        self.editor.setTextCursor(cursor)
        self.editor.ensureCursorVisible()
        self.search_count_label.setText(self.search_state.count_label)
        self.editor.set_search_highlights(self.search_state.matches, self.search_state.current_index)

    def find_next(self) -> None:
        if not self.search_state.matches:
            self.refresh_search_matches(reset=True)
        if not self.search_state.matches:
            QApplication.beep()
            return
        self.search_state.move_next()
        self._select_current_search_match()

    def find_previous(self) -> None:
        if not self.search_state.matches:
            self.refresh_search_matches(reset=True)
        if not self.search_state.matches:
            QApplication.beep()
            return
        self.search_state.move_previous()
        self._select_current_search_match()

    def replace_current(self) -> None:
        if not self.search_state.matches:
            self.refresh_search_matches(reset=True)
        match = self.search_state.current_match
        if match is None:
            QApplication.beep()
            return
        start, end = match
        cursor = self.editor.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(self.replace_input.text())
        self.editor.setTextCursor(cursor)
        self.refresh_search_matches(reset=True)

    def replace_all(self) -> None:
        matches = find_search_matches(
            self.text(),
            self.search_input.text(),
            case_sensitive=self.case_sensitive_check.isChecked(),
        )
        if not matches:
            QApplication.beep()
            return
        replacement = self.replace_input.text()
        self.editor.setPlainText(replace_all_matches(self.text(), matches, replacement))
        self.search_state.clear()
        self.refresh_search_matches(reset=True)
        self.status_label.setText(f"Replaced {len(matches)} match(es).")

    def update_window_state(self) -> None:
        dirty = "*" if self._dirty else ""
        self.setWindowTitle(f"{dirty}{self.display_name()} - Command File Editor")
        self.stateChanged.emit()

    def update_validation_status(self) -> None:
        if self.is_ttl:
            self.status_label.setText(self._ttl_status())
            self.stateChanged.emit()
            return
        issues = self.sources.validation_issues(self.text(), warn_unknown=self.warn_unknown.isChecked())
        errors = [issue for issue in issues if issue.severity == "error"]
        warnings = [issue for issue in issues if issue.severity != "error"]
        if not issues:
            self.status_label.setText("No syntax issues.")
            self.stateChanged.emit()
            return
        preview = "; ".join(f"Line {issue.line_number}: {issue.message}" for issue in issues[:3])
        suffix = "" if len(issues) <= 3 else f"; +{len(issues) - 3} more"
        self.status_label.setText(f"{len(errors)} error(s), {len(warnings)} warning(s): {preview}{suffix}")
        self.stateChanged.emit()

    def confirm_discard_if_dirty(self) -> bool:
        if not self._dirty:
            return True
        return (
            QMessageBox.question(
                self,
                "Command File Editor",
                "Discard unsaved command-file changes?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            == QMessageBox.StandardButton.Yes
        )

    def confirm_save_or_discard_if_dirty(self) -> bool:
        if not self._dirty:
            return True
        message = QMessageBox(self)
        message.setWindowTitle("Command File Editor")
        message.setText(f"Save changes to {self.display_name()} before continuing?")
        message.setIcon(QMessageBox.Icon.Warning)
        save_button = message.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard_button = message.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
        cancel_button = message.addButton(QMessageBox.StandardButton.Cancel)
        message.setDefaultButton(save_button)
        message.exec()
        clicked = message.clickedButton()
        if clicked is save_button:
            return self.save()
        if clicked is discard_button:
            return True
        return clicked is not cancel_button and False

    def new_file(self) -> None:
        if not self.confirm_save_or_discard_if_dirty():
            return
        self.ttl_working_dir = default_ttl_draft_dir()
        self._set_path(None, text="")
        self._dirty = False
        self.update_window_state()
        self.update_validation_status()

    def open_file(self) -> None:
        if not self.confirm_save_or_discard_if_dirty():
            return
        start_dir = str(self.file_service.default_open_dir(self.path))
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Command File",
            start_dir,
            COMMAND_FILE_FILTER,
        )
        if path:
            self.load_path(Path(path))

    def _set_path(self, path: Path | None, *, text: str | None = None, draft_language: str = "cpz") -> None:
        ttl = is_ttl(path) if path else draft_language == "ttl"
        if self.is_ttl or ttl:
            self.completer.popup().hide()
            self.editor.ttl_completion_callback = self._refresh_ttl_completions if ttl else None
        self.path = path
        self.is_ttl = ttl
        if self._show_run_bar:
            # Opening a different document resets the override. Save As keeps it.
            if text is not None:
                self.ttl_raw_eol.setChecked(False)
            self._relayout_command_bar()
        with QSignalBlocker(self.language_combo):
            self.language_combo.setCurrentIndex(int(ttl))
        self._update_draft_controls()
        active, inactive = (
            (self.ttl_highlighter, self.highlighter) if ttl else (self.highlighter, self.ttl_highlighter)
        )
        switched = active.document() is not self.editor.document()
        if switched:
            # Changing formats is not a text edit. Detach before attaching so
            # only one highlighter ever handles the active document.
            with QSignalBlocker(self.editor), QSignalBlocker(self.warn_unknown):
                inactive.setDocument(None)
                active.setDocument(self.editor.document())
                self.warn_unknown.setChecked(self._ttl_warn_unknown if ttl else self.highlighter.warn_unknown)
            if not ttl:
                self._ttl_analysis = TtlAnalysis()
                self.editor.set_diagnostic_selections([])
                self.status_label.setToolTip("")
        # On Open, replace the outgoing buffer before invoking the new parser.
        # Save As changes language in place without emitting textChanged.
        if text is not None:
            self.editor.setPlainText(text)
        else:
            self._refresh_completion_model()
            if switched and ttl:
                self._check_ttl()
        if switched:
            with QSignalBlocker(self.editor):
                active.rehighlight()

    def load_path(self, path: Path, *, notify_errors: bool = True) -> bool:
        try:
            text = self.file_service.load_text(path)
        except (OSError, UnicodeError) as exc:
            # A modal here would be invisible (and would hang the app) when the
            # tab is being built before the main window is on screen — workspace
            # restore for a file that was deleted since the last run. Callers that
            # opt out get an empty buffer still bound to the path, and report the
            # failure themselves via ``load_error``.
            self.load_error = str(exc)
            if notify_errors:
                QMessageBox.warning(self, "Open Command File", str(exc))
                return False
            self._set_path(path, text="")
            self._dirty = False
            self.update_window_state()
            self.update_validation_status()
            self.status_label.setText(f"Could not open {path.name}: {exc}")
            return False
        self.load_error = None
        self._set_path(path, text=text)
        self._dirty = False
        self.update_window_state()
        self.update_validation_status()
        return True

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        return self._save_to(self.path)

    def _save_to(self, path: Path) -> bool:
        try:
            self.file_service.save_text(path, self.text())
        except OSError as exc:
            QMessageBox.warning(self, "Save Command File", str(exc))
            return False
        if path != self.path:
            self._set_path(path)
        self._dirty = False
        self.update_window_state()
        if self.is_ttl:
            self.update_validation_status()
        else:
            self.status_label.setText(f"Saved {self.path}")
        return True

    def save_as(self) -> bool:
        start = self.file_service.default_save_path(self.path)
        if self.is_ttl and self.path is None:
            start = start.with_suffix(".ttl")
            if self.ttl_working_dir.is_dir():
                start = self.ttl_working_dir / start.name
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Save Command File",
            str(start),
            COMMAND_FILE_SAVE_FILTER,
            TTL_SAVE_FILTER if self.is_ttl else "",
        )
        if not path:
            return False
        destination = Path(path)
        if not destination.suffix and (selected_filter == TTL_SAVE_FILTER or (not selected_filter and self.is_ttl)):
            destination = destination.with_suffix(".ttl")
            # The dialog could only confirm overwriting the name it returned.
            if destination.exists() and QMessageBox.question(
                self, "Save Command File", f"Replace {destination}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) != QMessageBox.StandardButton.Yes:
                return False
        return self._save_to(destination)

    def run_buffer(self) -> None:
        if self.validation_errors():
            self.update_validation_status()
            QApplication.beep()
            return
        if self.run_callback:
            request = self.run_request()
            self.run_callback(request.script, request.path)
            if self.is_ttl:
                self.status_label.setText("Running macro snapshot." if request.ttl_snapshot_dir else "Running saved macro.")
            else:
                self.status_label.setText("Running editor buffer.")

    def reject(self) -> None:
        if self.confirm_discard_if_dirty():
            super().reject()
