"""Qt presentation for TTL. Keep native command-file formats independent."""

from __future__ import annotations

from collections import Counter

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextEdit

from .themes import VS_CODE_DARK, ThemePalette, mix_hex
from .ttl.syntax import tokenize_line
from .ttl.validation import Diagnostic


def _qt_length(text: str) -> int:
    # Qt indexes the document in UTF-16 units, including surrogate pairs.
    return len(text) if text.isascii() else len(text.encode("utf-16-le", "surrogatepass")) // 2


def diagnostic_summary(issues: list[Diagnostic]) -> str:
    counts = Counter(issue.severity for issue in issues)
    parts = []
    for severity, label in (("error", "error"), ("warning", "warning"), ("compatibility", "compatibility warning")):
        if count := counts[severity]:
            parts.append(f"{count} {label}{'s' if count != 1 else ''}")
    return ", ".join(parts) or "No issues found"


class TtlHighlighter(QSyntaxHighlighter):
    def __init__(self, parent, theme: ThemePalette = VS_CODE_DARK) -> None:
        super().__init__(parent)
        self.apply_theme(theme)

    def apply_theme(self, theme: ThemePalette) -> None:
        dark = QColor(theme.field).lightness() < 128
        colors = {
            "control": theme.script,
            "communication": "#65b5ff" if dark else "#155bbc",
            "builtin": "#52d5dc" if dark else "#006d79",
            "system": "#ffab70" if dark else "#a5410c",
            "string": "#98d891" if dark else "#22733b",
            "number": "#e6dc89" if dark else "#776500",
            "label": "#ffca58" if dark else "#905500",
            "comment": mix_hex("#80b486" if dark else "#397344", theme.muted, 0.7),
        }
        self.formats = {}
        for kind, color in colors.items():
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if kind in {"control", "label"}:
                fmt.setFontWeight(QFont.Weight.Bold)
            self.formats[kind] = fmt
        self.formats["reference"] = self.formats["label"]
        self.formats["character"] = self.formats["number"]
        self.formats["unterminated"] = self.formats["string"]
        self.underline_colors = {
            "error": QColor(theme.error),
            "warning": QColor("#ff963d" if dark else "#c55b08"),
            "compatibility": QColor("#f6d954" if dark else "#997b00"),
        }
        self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        tokens, in_comment = tokenize_line(text, self.previousBlockState() == 1)
        self.setCurrentBlockState(int(in_comment))
        offset = 0
        for token in tokens:
            length = _qt_length(token.text)
            if fmt := self.formats.get(token.kind):
                self.setFormat(token.start + offset, length, fmt)
            offset += length - len(token.text)

    def selections(self, issues: list[Diagnostic]) -> list[QTextEdit.ExtraSelection]:
        """Keep cross-line diagnostics separate from the incremental block formats."""
        document = self.document()
        selections = []
        for issue in issues:
            block = document.findBlockByNumber(issue.line_number - 1)
            line = block.text()
            start = block.position() + _qt_length(line[:issue.start])
            length = _qt_length(line[issue.start:issue.start + issue.length])
            selection = QTextEdit.ExtraSelection()
            selection.cursor = QTextCursor(block)
            selection.cursor.setPosition(start)
            selection.cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
            selection.format.setUnderlineStyle(QTextCharFormat.UnderlineStyle.WaveUnderline)
            selection.format.setUnderlineColor(self.underline_colors[issue.severity])
            selection.format.setToolTip(f"{issue.severity.title()} · {issue.message}")
            selections.append(selection)
        return selections
