"""Case-insensitive TTL completion using only the current macro and the pinned catalog."""

from __future__ import annotations

from dataclasses import dataclass

from .syntax import (
    BUILTINS, COMMUNICATION, CONTROL, SYSTEM_VARIABLES, UNSUPPORTED, WORD_OPERATORS,
    Token, tokenize_line,
)
from .validation import TtlAnalysis

# The popup displays these hints separately. Accepting a row inserts just the name.
COMMAND_HINTS = {
    "send": "Send data without adding a line ending",
    "sendln": "Append the session line ending (CR in script mode)",
    "sendbinary": "Send raw bytes",
    "sendtext": "Send text without adding a line ending",
    "sendbreak": "Send a serial break",
    "wait": "Wait for one of up to 10 strings",
    "waitln": "Wait for a matching line",
    "waitregex": "Wait for a regular expression",
    "recvln": "Read a line into inputstr",
    "flushrecv": "Clear the macro receive buffer",
    "setsync": "Set synchronous receive mode",
    "testlink": "Check the connection in result",
    "connect": "Reconnect the selected CPZ session",
    "disconnect": "Disconnect the selected session",
    "logopen": "Open a binary RX log",
    "if": "Test a condition or start an if block",
    "then": "Start the conditional block",
    "elseif": "Test another condition",
    "else": "Run the fallback branch",
    "endif": "Close the if block",
    "for": "Loop from the start value to the end value",
    "next": "Advance the for loop",
    "goto": "Jump to a label",
    "call": "Call a subroutine by label",
    "return": "Return from a subroutine",
    "pause": "Delay in seconds",
    "mpause": "Delay in milliseconds",
    "strcompare": "Compare two strings",
    "sprintf2": "Write formatted text to a variable",
    "setexitcode": "Set the macro exit code",
    "result": "Result of the last command",
    "timeout": "Wait timeout in seconds",
    "mtimeout": "Additional timeout in milliseconds",
    "inputstr": "Received or entered text",
    "matchstr": "Matched text from a regular expression",
}

# Put common alternatives together and keep bridge-incompatible operations last.
_COMMON = (
    "send", "sendln", "wait", "waitln", "waitregex", "recvln", "pause", "mpause",
    "if", "for", "goto", "call", "result", "timeout", "mtimeout", "inputstr", "matchstr",
)
_COMMANDS = CONTROL | COMMUNICATION | BUILTINS
_VALUES = SYSTEM_VARIABLES | WORD_OPERATORS
_NAMES = _COMMANDS | _VALUES
_ORDER = (*_COMMON, *sorted(_NAMES.difference(_COMMON, UNSUPPORTED)), *sorted(UNSUPPORTED))


@dataclass(frozen=True, slots=True)
class CompletionContext:
    prefix: str
    suffix: str
    scope: str


def _scope(code: list[Token]) -> str:
    if not code:
        return "statement"
    if code[-1].word in {"goto", "call"}:
        return "label"
    if code[-1].word in {"do", "loop"}:
        return "loop"
    # A complete IF condition can be followed by THEN or an inline statement.
    if (code[0].word in {"if", "elseif"}
            and (code[-1].kind in {"identifier", "system", "number"} or code[-1].text in {")", "]"})
            and not any(t.kind in {"communication", "builtin"} for t in code)):
        return "condition" if code[0].word == "if" else "elseif"
    return "value"


def completion_context(line: str, column: int, *, in_comment: bool = False) -> CompletionContext | None:
    """Identify the name around the caret. Column is a Python character offset."""
    tokens, still_in_comment = tokenize_line(line, in_comment)
    if not line and still_in_comment:
        return None
    code = []
    for token in tokens:
        if token.start > column:
            break
        if token.kind == "comment":
            if column < token.end or (column == len(line) and (still_in_comment or token.text.startswith(";"))):
                return None
            continue
        if token.kind == "label":
            return None
        if column <= token.end:
            if token.kind in {"identifier", "system", "control", "builtin", "communication", "reference"}:
                return CompletionContext(line[token.start:column], line[column:token.end], _scope(code))
            if column < token.end or token.kind in {"unterminated", "invalid", "number", "character"}:
                return None
        code.append(token)
    return CompletionContext("", "", _scope(code))


def _description(name: str) -> str:
    if name in UNSUPPORTED:
        return "Unsupported by the CPZ bridge"
    if name in COMMAND_HINTS:
        return COMMAND_HINTS[name]
    if name in SYSTEM_VARIABLES:
        return "System variable"
    if name in COMMUNICATION:
        return "Communication command"
    if name in BUILTINS:
        return "Built-in command"
    if name in WORD_OPERATORS:
        return "Operator"
    return "Control word"


def suggestions(context: CompletionContext, analysis: TtlAnalysis) -> dict[str, str]:
    """Return insertion text and popup descriptions in display order."""
    prefix = context.prefix.lower()

    def matches(name: str) -> bool:
        return name.startswith(prefix) and (name != prefix or bool(context.suffix))

    if context.scope == "label":
        labels = analysis.labels
        return {labels[key]: "Label" for key in sorted(labels) if matches(key)}
    if context.scope == "loop":
        return {name: _description(name) for name in ("while", "until") if matches(name)}

    candidates = _NAMES if context.scope in {"statement", "condition"} else _VALUES
    rows = {}
    if context.scope in {"condition", "elseif"} and matches("then"):
        rows["then"] = _description("then")
    # Prefer common verbs on a new line and local names in argument positions.
    if context.scope == "statement":
        for name in _COMMON:
            if name in _COMMANDS and matches(name):
                rows[name] = _description(name)
    names = analysis.variables
    active = prefix + context.suffix.lower()
    for key in sorted(names):
        if key != active and matches(key):
            rows[names[key]] = "Macro variable"
    for name in _ORDER:
        if name in candidates and matches(name):
            rows[name] = _description(name)
    return rows
