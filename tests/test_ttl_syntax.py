"""Portable checks for the editor's TTL dialect, independent of Qt and TTPMACRO."""

import unittest
from pathlib import Path

from ComPort_Zone.command_file_service import CommandFileService
from ComPort_Zone.ttl.syntax import BUILTINS, COMMUNICATION, CONTROL, UNSUPPORTED, tokenize_line
from ComPort_Zone.ttl.validation import validate_ttl


class TtlSyntaxTests(unittest.TestCase):
    def test_echo_example_and_case_insensitive_keywords(self):
        example = Path(__file__).resolve().parents[1] / "resources" / "echo.ttl"
        self.assertEqual(validate_ttl(CommandFileService().load_text(example)), [])
        tokens, state = tokenize_line("iF ReSult <> $FF SeNdLn inputstr #13#$0A ; note")
        self.assertFalse(state)
        self.assertEqual([t.kind for t in tokens], [
            "control", "system", "operator", "number", "communication",
            "system", "character", "character", "comment",
        ])
        self.assertTrue(UNSUPPORTED <= COMMUNICATION)
        self.assertEqual(validate_ttl("timeout = 1\npause 2\nsendln\nrecvln\nstrlen inputstr\nend"), [])

    def test_quoted_text_comments_and_concatenation(self):
        text = """/* if result = 1 then
sendln 'not closed
*/ sendln "/* ; */ {{value}} //' " #13#10 ; 'ignored
strcompare 'a'"b"#13 'c'
/* comment */ waitregex 'a;[0-9]+' /* next */ ; endif"""
        self.assertEqual(validate_ttl(text), [])
        tokens, state = tokenize_line("sendln 'a;b' /* tail")
        self.assertTrue(state)
        self.assertEqual([t.text for t in tokens], ["sendln", "'a;b'", "/* tail"])
        tokens, state = tokenize_line('*/ sprintf2 msg "%s" groupmatchstr9', state)
        self.assertFalse(state)
        self.assertEqual([t.kind for t in tokens], ["comment", "builtin", "identifier", "string", "system"])

    def test_control_blocks_and_inline_conditions(self):
        text = """
intdim values 10
for i 0 9
    values[i] = (i + 2) * -3
    if (values[i] <= 0) && not (i = 2) then
        if i <> 3 continue
    elseif i = 3 then
        do while result
            if result = 2 break
        loop until !result
    else
        while i < 9
            if result x = values[i + 1] >>> 2
        endwhile
    endif
next
until timeout
    mpause (mtimeout + 10) * 2
enduntil
if result = 2 if timeout = 0 goto done
:Done
"""
        self.assertEqual(validate_ttl(text), [])

    def test_unmatched_blocks_and_else_order(self):
        issues = validate_ttl("if 1 then\nelse\nelseif 2 then\nelse\nnext\nendif\nwhile 1\nfor i 1 2")
        self.assertEqual([i.line_number for i in issues], [3, 4, 5, 7, 8])
        self.assertTrue(all(i.severity == "error" for i in issues))
        self.assertIn("endwhile", issues[-2].message)
        self.assertIn("next", issues[-1].message)

    def test_malformed_syntax_has_precise_spans(self):
        for text, span in [
            ("sendln 'a; broken", "'a; broken"), ('wait "oops', '"oops'),
            ("timeout =", "="), ("x = 1 +", "+"), ("x = 1 2", "2"),
            ("x = (2 + 3", "("), ("x = a[1)", ")"), ("x = 1 / * 2", "*"),
            ("sprintf2 msg '%d' (i + 1", "("),
            ("if result <> then", "then"), ("if result = 1", "if"),
            ("if 'true' end", "'true'"), ("array['index'] = 0", "'index'"),
            ("if 1 then end", "end"), ("endwhile", "endwhile"), ("break", "break"),
            ("send #256", "#256"), ("send #$00", "#$00"), ("sendln #", "#"),
            ("goto missing\n  /* comment\nignored", "/* comment"),
        ]:
            with self.subTest(text=text):
                errors = [i for i in validate_ttl(text) if i.severity == "error"]
                self.assertEqual(len(errors), 1)
                issue = errors[0]
                line = text.splitlines()[issue.line_number - 1]
                self.assertEqual(line[issue.start:issue.start + issue.length], span)

    def test_labels_forward_references_and_includes_are_buffer_local(self):
        issues = validate_ttl("call Retry\n:retry\n:RETRY\ninclude 'other.ttl'\nif result goto external")
        self.assertEqual([(i.line_number, i.severity) for i in issues], [(3, "error"), (5, "warning")])
        self.assertIn("external", issues[1].message)
        self.assertEqual(validate_ttl("goto 123abc\n:123abc\ncall send\n:send"), [])

    def test_unknown_toggle_is_independent_of_argument_checks(self):
        text = "if result sndln 'oops'\nwait\npause 'two'\nrecvln 1\nwaitregex 42\nfor i 1\nnext"
        self.assertEqual([i.line_number for i in validate_ttl(text)], [1, 2, 3, 4, 5, 6])
        issues = validate_ttl(text, warn_unknown=False)
        self.assertEqual([i.line_number for i in issues], [2, 3, 4, 5, 6])
        self.assertTrue(all(i.severity == "warning" for i in issues))
        self.assertEqual(validate_ttl("wait " + " ".join(["'ok'"] * 10)), [])
        self.assertEqual(validate_ttl("wait " + " ".join(["'ok'"] * 11))[0].severity, "warning")

    def test_unsupported_terminal_operations_are_valid_ttl(self):
        text = """if result = 1 SETTITLE 'window'
sendfile 'file' 0
clearscreen 0
logopen 'capture.txt' 0 1
logopen 'screen.bin' 1 0 0 0 0 1
logopen 'capture.bin' 1 0
logopen filename binary append
sendbinary 0 1 $FF
setspeed 9600
messagebox 'clearscreen' 'settitle'
"""
        issues = validate_ttl(text)
        self.assertEqual([i.line_number for i in issues], [1, 2, 3, 4, 5])
        self.assertTrue(all(i.severity == "compatibility" for i in issues))

    def test_all_reserved_commands_are_recognized_in_command_position(self):
        for command in CONTROL | COMMUNICATION | BUILTINS:
            with self.subTest(command=command):
                tokens, _ = tokenize_line(command.upper())
                self.assertIn(tokens[0].kind, {"control", "communication", "builtin"})
