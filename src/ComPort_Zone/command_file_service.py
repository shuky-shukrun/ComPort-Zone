from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

# ``.cpz`` is the native ComPort Zone command file; ``.txt``/``.cmd``/``.scr`` stay
# supported for opening/adding. Open shows every command file by default; Save As
# defaults to ``.cpz`` (the first filter) while still allowing other extensions.
COMMAND_FILE_FILTER = "Command Files (*.cpz *.txt *.cmd *.scr *.ttl);;ComPort Zone Files (*.cpz);;Tera Term Macros (*.ttl);;All Files (*)"
TTL_SAVE_FILTER = "Tera Term Macros (*.ttl)"
COMMAND_FILE_SAVE_FILTER = f"ComPort Zone Files (*.cpz);;{TTL_SAVE_FILTER};;Command Files (*.txt *.cmd *.scr);;All Files (*)"
DEFAULT_COMMAND_FILE_NAME = "command-file.cpz"

# The extensions the GUI opens as command-file editor tabs (the ``.cpz`` association,
# ``comport-zone path.cmd`` on the shell, and drag-drop into the tab area all agree on
# this set). Kept here as the single source of truth — import it rather than re-listing.
COMMAND_FILE_EXTENSIONS = (".cpz", ".cmd", ".txt", ".scr", ".ttl")


def is_ttl(path: Path | None) -> bool:
    return path is not None and path.suffix.lower() == ".ttl"


def default_ttl_draft_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ComPortZone" / "Drafts"


@dataclass(frozen=True, slots=True)
class TtlDraft:
    """The editor contents and base directory captured when Run was pressed."""

    text: str
    directory: Path


def looks_like_command_file(path: str | Path) -> bool:
    """True when ``path`` has a recognised command-file extension."""
    return Path(path).suffix.lower() in COMMAND_FILE_EXTENSIONS


class CommandFileService:
    def __init__(self, *, encoding: str = "utf-8") -> None:
        self.encoding = encoding

    def load_text(self, path: Path) -> str:
        if is_ttl(path):
            # Unmodified macros run from the original file, in its own encoding.
            try:
                return path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                return path.read_text(encoding="mbcs" if sys.platform == "win32" else "latin-1")
        return path.read_text(encoding=self.encoding)

    def save_text(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8-sig" if is_ttl(path) else self.encoding)

    def default_open_dir(self, current_path: Path | None) -> Path:
        return current_path.parent if current_path else Path.cwd()

    def default_save_path(self, current_path: Path | None) -> Path:
        return current_path or Path.cwd() / DEFAULT_COMMAND_FILE_NAME
