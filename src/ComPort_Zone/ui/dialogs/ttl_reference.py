"""Modeless, offline TTL lookup. Only the manual button opens a browser."""

from __future__ import annotations

from collections import Counter

from PySide6.QtCore import QEvent, QSignalBlocker, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ...icons import build_icon, set_button_icon
from ...ttl import RUNTIME_VERSION
from ...ttl.reference import ENTRIES, ReferenceEntry, Support, search_reference
from ...widgets import ChevronComboBox


def _status_icon(color: str) -> QIcon:
    dot = QPixmap(24, 24)
    dot.fill(Qt.GlobalColor.transparent)
    painter = QPainter(dot)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(3, 3, 18, 18)
    painter.end()
    return QIcon(dot)


def _label(text: str = "", style: str = "") -> QLabel:
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(style)
    return label


class TtlReferenceDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ttlReference")
        self.setWindowTitle("TTL Language Reference")
        self.resize(960, 590)
        self.setMinimumSize(800, 490)
        self._icons = {
            Support.SUPPORTED: _status_icon("#26ae72"),
            Support.PARTIAL: _status_icon("#e69a22"),
            Support.UNSUPPORTED: _status_icon("#e65461"),
        }
        self._matches: list[ReferenceEntry] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(_label("TTL Language Reference", "dialogTitle"))
        heading.addStretch()
        heading.addWidget(_label(f"Tera Term {RUNTIME_VERSION}", "ttlMuted"))
        layout.addLayout(heading)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.search_input = QLineEdit()
        self.search_input.setAccessibleName("Search TTL reference")
        self.search_input.setPlaceholderText("Search names, descriptions and examples")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.addAction(build_icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search_input.installEventFilter(self)
        filters.addWidget(self.search_input, 1)
        self.category_filter = ChevronComboBox()
        self.category_filter.setAccessibleName("Category")
        self.category_filter.addItem("All categories", None)
        for category in sorted({entry.category for entry in ENTRIES}):
            self.category_filter.addItem(category, category)
        filters.addWidget(self.category_filter)
        self.support_filter = ChevronComboBox()
        self.support_filter.setAccessibleName("CPZ support")
        self.support_filter.addItem("All support levels", None)
        for status in Support:
            self.support_filter.addItem(self._icons[status], status.value, status.value)
        # Reserve room for the icon, the largest count and the combo's chevron.
        count_width = self.support_filter.fontMetrics().horizontalAdvance(f" ({len(ENTRIES)})")
        self.support_filter.setMinimumWidth(self.support_filter.sizeHint().width() + count_width + 14)
        filters.addWidget(self.support_filter)
        self.reset_button = QPushButton("Reset")
        self.reset_button.clicked.connect(self.reset_filters)
        filters.addWidget(self.reset_button)
        layout.addLayout(filters)

        self.pages = QStackedWidget()
        content = QWidget()
        body = QHBoxLayout(content)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        self.results = QTreeWidget()
        self.results.setObjectName("ttlResults")
        self.results.setAccessibleName("Matching TTL entries")
        self.results.setHeaderLabels(["Name", "Category", "CPZ support"])
        self.results.setRootIsDecorated(False)
        self.results.setUniformRowHeights(True)
        self.results.setIconSize(QSize(12, 12))
        header = self.results.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.results.currentItemChanged.connect(self._show_details)
        body.addWidget(self.results, 3)
        body.addWidget(self._build_details(), 2)
        self.pages.addWidget(content)
        empty = _label("No matching entries. Try another search or reset the filters.", "ttlMuted")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pages.addWidget(empty)
        layout.addWidget(self.pages, 1)

        footer = QHBoxLayout()
        self.count_label = _label(style="ttlMuted")
        footer.addWidget(self.count_label)
        footer.addStretch()
        close_button = QPushButton("Close")
        close_button.clicked.connect(self.close)
        footer.addWidget(close_button)
        layout.addLayout(footer)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self.focus_search)
        self.search_input.textChanged.connect(self._refresh)
        self.category_filter.currentIndexChanged.connect(self._refresh)
        self.support_filter.currentIndexChanged.connect(self._refresh)
        self._refresh()
        self.search_input.setFocus()

    def _build_details(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("ttlDetails")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        self.name_label = _label(style="ttlName")
        self.description = _label()
        self.status_label = _label(style="ttlStatus")
        self.note = _label(style="ttlMuted")
        self.example_title = _label("Example", "ttlStatus")
        self.example = _label(style="ttlExample")
        for label in (self.name_label, self.description, self.note, self.example):
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        for label in (self.description, self.note, self.example):
            label.setWordWrap(True)
        layout.addWidget(self.name_label)
        layout.addWidget(self.description)
        layout.addSpacing(6)
        status = QHBoxLayout()
        self.status_dot = QLabel()
        status.addWidget(self.status_dot)
        status.addWidget(self.status_label, 1)
        layout.addLayout(status)
        layout.addWidget(self.note)
        layout.addSpacing(6)
        layout.addWidget(self.example_title)
        layout.addWidget(self.example)
        layout.addStretch()
        actions = QHBoxLayout()
        self.copy_button = QPushButton("Copy name")
        set_button_icon(self.copy_button, "copy", 14)
        self.copy_button.clicked.connect(self._copy_name)
        self.manual_button = QPushButton("Open manual")
        self.manual_button.setToolTip("Open the Tera Term 5 manual in your browser")
        self.manual_button.clicked.connect(self._open_manual)
        actions.addWidget(self.copy_button)
        actions.addWidget(self.manual_button)
        actions.addStretch()
        layout.addLayout(actions)
        return panel

    def focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    def reset_filters(self) -> None:
        with QSignalBlocker(self.search_input), QSignalBlocker(self.category_filter), QSignalBlocker(self.support_filter):
            self.search_input.clear()
            self.category_filter.setCurrentIndex(0)
            self.support_filter.setCurrentIndex(0)
        self._refresh()
        self.focus_search()

    def _refresh(self) -> None:
        status = self.support_filter.currentData()
        entries = search_reference(self.search_input.text(), category=self.category_filter.currentData())
        counts = Counter(entry.support for entry in entries)
        for index, level in enumerate(Support, 1):
            self.support_filter.setItemText(index, f"{level} ({counts[level]})")
        self._matches = [entry for entry in entries if not status or entry.support == status]
        self.reset_button.setEnabled(bool(self.search_input.text() or status or self.category_filter.currentData()))
        self.count_label.setText(f"{len(self._matches)} of {len(ENTRIES)} entries")
        self.pages.setCurrentIndex(0 if self._matches else 1)
        with QSignalBlocker(self.results):
            self.results.clear()
            for entry in self._matches:
                item = QTreeWidgetItem([entry.name, entry.category, entry.support.value])
                item.setIcon(2, self._icons[entry.support])
                item.setToolTip(0, entry.description)
                item.setToolTip(2, entry.note)
                self.results.addTopLevelItem(item)
        if self._matches:
            self.results.setCurrentItem(self.results.topLevelItem(0))
            self.results.scrollToTop()

    def _current(self) -> ReferenceEntry | None:
        item = self.results.currentItem()
        return self._matches[self.results.indexOfTopLevelItem(item)] if item else None

    def _show_details(self) -> None:
        entry = self._current()
        if not entry:
            return
        self.name_label.setText(entry.name)
        self.description.setText(entry.description)
        self.status_dot.setPixmap(self._icons[entry.support].pixmap(14, 14))
        self.status_label.setText(entry.support.value)
        self.note.setText(entry.note)
        self.example_title.setVisible(bool(entry.example))
        self.example.setVisible(bool(entry.example))
        self.example.setText(entry.example)
        self.copy_button.setText("Copy name")

    def _copy_name(self) -> None:
        if entry := self._current():
            QApplication.clipboard().setText(entry.name)
            self.copy_button.setText("Copied")

    def _open_manual(self) -> None:
        if entry := self._current():
            QDesktopServices.openUrl(QUrl(entry.manual_url))

    def eventFilter(self, watched, event) -> bool:
        if watched is self.search_input and event.type() == QEvent.Type.KeyPress and self._matches:
            if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.results.indexOfTopLevelItem(self.results.currentItem())
                step = 1 if event.key() == Qt.Key.Key_Down else -1
                row = max(0, min(len(self._matches) - 1, row + step))
                self.results.setCurrentItem(self.results.topLevelItem(row))
                return True
        return super().eventFilter(watched, event)
