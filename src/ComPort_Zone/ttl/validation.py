"""Advisory checks on a TTL buffer. Never evaluate expressions or follow includes."""

from __future__ import annotations

from dataclasses import dataclass, field

from .syntax import UNSUPPORTED, WORD_OPERATORS, Token, tokenize_line


@dataclass(frozen=True, slots=True)
class Diagnostic:
    line_number: int
    start: int
    length: int
    message: str
    severity: str


@dataclass(slots=True)
class TtlAnalysis:
    """Findings and case-insensitive names collected in one pass over the buffer."""

    issues: list[Diagnostic] = field(default_factory=list)
    labels: dict[str, str] = field(default_factory=dict)
    variables: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class _Block:
    line: int
    opener: Token
    has_else: bool = False


_CLOSERS = {"if": "endif", "for": "next", "while": "endwhile", "until": "enduntil", "do": "loop"}
_UNARY = {"+", "-", "~", "!", "not"}
_BINARY = {
    "+", "-", "*", "/", "%", ">>", ">>>", "<<", "and", "or", "xor", "&", "|", "^",
    "=", "==", "<>", "!=", "<", ">", "<=", ">=", "&&", "||",
}
_STRINGS = {"string", "character"}
_VARIABLES = {"identifier", "system"}
_WAIT = {"wait", "waitln", "waitregex", "wait4all"}
_INTEGER = {
    "pause", "mpause", "setexitcode", "setsync", "setbaud", "setspeed", "setdtr", "setrts",
    "setflowctrl", "waitn", "waitevent",
}
# Check common signatures only. Many other commands have context-dependent options.
_ARGUMENTS = {
    **dict.fromkeys("break continue else end endif enduntil endwhile exit next return flushrecv "
                    "recvln testlink sendbreak logclose logpause logstart".split(), (0, 0)),
    **dict.fromkeys(_INTEGER, (1, 1)),
    **dict.fromkeys("connect changedir gethostname include loginfo logwrite settitle strlen".split(), (1, 1)),
    **dict.fromkeys("strcompare strconcat strdim intdim".split(), (2, 2)),
    **dict.fromkeys(_WAIT, (1, 10)),
    "disconnect": (0, 1),
    "waitrecv": (3, 3),
    "logopen": (3, 8),
    "for": (3, 3),
}


class _SyntaxError(Exception):
    def __init__(self, token: Token, message: str):
        self.token = token
        self.message = message


def _value_end(tokens: list[Token], start: int, *, integer: bool = False) -> int:
    """Find one argument or condition, checking operands without computing a value."""
    if start == len(tokens):
        raise _SyntaxError(tokens[-1], "Expected an expression.")
    if tokens[start].kind in _STRINGS:
        if integer:
            raise _SyntaxError(tokens[start], "Expected an integer expression.")
        # Contiguous quoted strings and character codes form one TTL string.
        end = start + 1
        while end < len(tokens) and tokens[end].kind in _STRINGS and tokens[end - 1].end == tokens[end].start:
            end += 1
        return end

    stack = []
    need_operand = True
    i = start
    while i < len(tokens):
        token = tokens[i]
        word = token.word
        if need_operand:
            if word == "(":
                stack.append(token)
            elif token.kind in _VARIABLES or token.kind == "number":
                need_operand = False
            elif word not in _UNARY:
                raise _SyntaxError(token, "Expected a number, variable or expression.")
        elif word in _BINARY:
            need_operand = True
        elif word == "[" and tokens[i - 1].kind in _VARIABLES:
            stack.append(token)
            need_operand = True
        elif stack and word in {")", "]"}:
            opening = stack.pop()
            if (opening.text, word) not in {("(", ")"), ("[", "]")}:
                raise _SyntaxError(token, f"Mismatched '{word}' after '{opening.text}'.")
        elif stack:
            raise _SyntaxError(token, "Expected an operator or closing delimiter.")
        else:
            break
        i += 1
    if stack:
        raise _SyntaxError(stack[-1], f"Unclosed '{stack[-1].text}'.")
    if need_operand:
        raise _SyntaxError(tokens[i - 1], "Missing operand after operator.")
    return i


def _check_expression(tokens: list[Token], start: int, *, integer: bool = False) -> None:
    end = _value_end(tokens, start, integer=integer)
    if end < len(tokens):
        raise _SyntaxError(tokens[end], "Unexpected text after expression.")


def _literal(token: Token) -> int:
    text = token.text.removeprefix("#")
    # Only byte codes and small flags are relevant. Bound conversion even
    # for a pasted line with thousands of digits.
    digits = text.removeprefix("$").lstrip("0") or "0"
    return int(digits, 16 if text.startswith("$") else 10) if len(digits) <= 3 else 256


class _Checker:
    def __init__(self, warn_unknown: bool):
        self.warn_unknown = warn_unknown
        self.analysis = TtlAnalysis()
        self.blocks: list[_Block] = []
        self.references: list[tuple[int, Token]] = []
        self.line = 0

    def report(self, token: Token, message: str, severity: str = "error", *, line: int | None = None) -> None:
        self.analysis.issues.append(Diagnostic(line or self.line, token.start, len(token.text), message, severity))

    def check(self, text: str) -> TtlAnalysis:
        comment = None
        for self.line, line in enumerate(text.split("\n"), 1):
            tokens, in_comment = tokenize_line(line.removesuffix("\r"), comment is not None)
            if not in_comment:
                comment = None
            elif comment is None or len(tokens) > 1:
                comment = self.line, tokens[-1]
            code = [token for token in tokens if token.kind != "comment"]
            if code:
                try:
                    self.check_line(code)
                except _SyntaxError as exc:
                    self.report(exc.token, exc.message)
        if comment:
            self.report(comment[1], "Unclosed block comment. Expected '*/'.", line=comment[0])
        for block in self.blocks:
            self.report(block.opener, f"Missing '{_CLOSERS[block.opener.word]}'.", line=block.line)
        for line, token in self.references:
            if token.word not in self.analysis.labels:
                self.report(token, f"Label '{token.text}' was not found in this file.", "warning", line=line)
        self.analysis.issues.sort(key=lambda issue: (issue.line_number, issue.start))
        return self.analysis

    def check_line(self, tokens: list[Token]) -> None:
        for token in tokens:
            if token.kind == "unterminated":
                raise _SyntaxError(token, "Unterminated string.")
            if token.kind == "invalid":
                raise _SyntaxError(token, f"Unexpected character '{token.text}'.")
            if token.kind == "character" and not 1 <= _literal(token) <= 255:
                raise _SyntaxError(token, "Character codes must be between 1 and 255.")

        head = tokens[0]
        if head.kind == "label":
            name = head.text[1:].strip()
            if not name or len(tokens) != 1:
                raise _SyntaxError(head, "Expected a single label name after ':'.")
            if name.lower() in self.analysis.labels:
                self.report(head, f"Duplicate label '{name.lower()}'.")
            self.analysis.labels.setdefault(name.lower(), name)
            return

        # Identifiers in expressions and arguments include output variables
        # introduced by commands like sprintf2. Ignore unrecognized command names.
        if head.kind != "identifier" or (len(tokens) > 1 and tokens[1].text in {"=", "["}):
            for token in tokens:
                if token.kind == "identifier":
                    self.analysis.variables.setdefault(token.word, token.text)

        # A single-line IF can precede another command, including another IF.
        start = 0
        while tokens[start].word == "if":
            end = _value_end(tokens, start + 1, integer=True)
            if end == len(tokens):
                raise _SyntaxError(tokens[start], "Expected 'then' or a command after the condition.")
            if tokens[end].word == "then":
                if end + 1 != len(tokens):
                    raise _SyntaxError(tokens[end + 1], "Start a new line after 'then'.")
                self.blocks.append(_Block(self.line, tokens[start]))
                return
            start = end
        self.statement(tokens[start:])

    def statement(self, tokens: list[Token]) -> None:
        head = tokens[0]
        word = head.word
        if head.kind in _VARIABLES:
            index = 1
            if len(tokens) > 1 and tokens[1].text == "[":
                index = _value_end(tokens, 2, integer=True)
                if index == len(tokens) or tokens[index].text != "]":
                    raise _SyntaxError(tokens[1], "Expected ']' after array index.")
                index += 1
            if index < len(tokens) and tokens[index].text == "=":
                _check_expression(tokens, index + 1)
            elif head.kind == "system" or index > 1 or (index < len(tokens) and tokens[index].text == "=="):
                self.report(head, "Expected '=' in assignment.")
            elif self.warn_unknown:
                self.report(head, f"Unknown TTL command '{head.text}'.", "warning")
            return
        if head.kind not in {"control", "builtin", "communication"} or word in WORD_OPERATORS or word == "then":
            raise _SyntaxError(head, "Expected a TTL command or assignment.")
        if word in {"goto", "call"}:
            if len(tokens) == 2 and tokens[1].kind == "reference":
                self.references.append((self.line, tokens[1]))
            else:
                self.report(head, f"'{word}' expects a label name without ':'.", "warning")
            return
        if word in UNSUPPORTED:
            self.report(head, f"'{word}' is valid TTL but unsupported by the CPZ bridge.", "compatibility")
        if word in _CLOSERS:
            self.blocks.append(_Block(self.line, head))
        elif word in _CLOSERS.values():
            if not self.blocks or _CLOSERS[self.blocks[-1].opener.word] != word:
                self.report(head, f"Unexpected '{word}' without a matching open block.")
            else:
                self.blocks.pop()
        elif word in {"elseif", "else"}:
            if not self.blocks or self.blocks[-1].opener.word != "if":
                self.report(head, f"'{word}' requires an open 'if' block.")
            elif self.blocks[-1].has_else:
                self.report(head, f"Unexpected '{word}' after 'else'.")
            elif word == "else":
                self.blocks[-1].has_else = True
        elif word in {"break", "continue"} and not any(b.opener.word != "if" for b in self.blocks):
            self.report(head, f"'{word}' requires a loop.")

        if word == "elseif":
            if tokens[-1].word != "then":
                raise _SyntaxError(head, "Expected 'then' after 'elseif' condition.")
            _check_expression(tokens[:-1], 1, integer=True)
        elif word in {"while", "until"}:
            _check_expression(tokens, 1, integer=True)
        elif word in {"do", "loop"} and len(tokens) > 1:
            if tokens[1].word not in {"while", "until"}:
                raise _SyntaxError(tokens[1], "Expected 'while' or 'until'.")
            _check_expression(tokens, 2, integer=True)
        elif word in _ARGUMENTS or head.kind in {"communication", "builtin"}:
            self.arguments(tokens)

    def arguments(self, tokens: list[Token]) -> None:
        head = tokens[0]
        word = head.word
        args = []
        i = 1
        while i < len(tokens):
            end = _value_end(tokens, i)
            args.append(tokens[i] if end == i + 1 else None)
            i = end
        if word not in _ARGUMENTS:
            if word in {"sprintf", "sprintf2"} and len(args) < (2 if word == "sprintf2" else 1):
                self.report(head, f"'{word}' needs a format string.", "warning")
            return
        low, high = _ARGUMENTS[word]
        if not low <= len(args) <= high:
            count = str(low) if low == high else f"{low} to {high}"
            noun = "argument" if count == "1" else "arguments"
            self.report(head, f"'{word}' expects {count} {noun}, found {len(args)}.", "warning")
        if word in _INTEGER and args and args[0] and args[0].kind in _STRINGS:
            self.report(args[0], f"'{word}' expects an integer.", "warning")
        if word == "for" and args and args[0] and args[0].kind not in _VARIABLES:
            self.report(args[0], "Use a variable as the loop counter.", "warning")
        if word in _WAIT:
            for arg in args:
                if arg and arg.kind == "number":
                    self.report(arg, f"'{word}' expects a string.", "warning")
        if word == "logopen":
            binary = args[1] if len(args) > 1 else None
            screen = args[6] if len(args) > 6 else None
            if binary and binary.kind == "number" and _literal(binary) == 0:
                self.report(binary, "CPZ supports only binary RX logs. Set the binary flag to 1.", "compatibility")
            if screen and screen.kind == "number" and _literal(screen) != 0:
                self.report(screen, "CPZ does not support logging the screen buffer.", "compatibility")


def analyze_ttl(text: str, *, warn_unknown: bool = True) -> TtlAnalysis:
    return _Checker(warn_unknown).check(text)


def validate_ttl(text: str, *, warn_unknown: bool = True) -> list[Diagnostic]:
    return analyze_ttl(text, warn_unknown=warn_unknown).issues
