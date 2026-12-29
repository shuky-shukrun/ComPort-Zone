"""TTL completion uses the current macro only and never needs the native runtime."""

import unittest

from ComPort_Zone.ttl.completion import completion_context, suggestions
from ComPort_Zone.ttl.syntax import BUILTINS, COMMUNICATION, CONTROL, SYSTEM_VARIABLES, UNSUPPORTED
from ComPort_Zone.ttl.validation import analyze_ttl


class TtlCompletionTests(unittest.TestCase):
    def complete(self, line, source="", *, column=None, in_comment=False):
        context = completion_context(line, len(line) if column is None else column, in_comment=in_comment)
        if context is None:
            return {}
        return suggestions(context, analyze_ttl(source + "\n" + line))

    def test_catalog_uses_case_insensitive_prefixes_and_marks_compatibility(self):
        catalog = self.complete("")
        self.assertTrue(CONTROL | COMMUNICATION | BUILTINS | SYSTEM_VARIABLES <= catalog.keys())
        self.assertEqual(len(catalog), len({name.lower() for name in catalog}))
        for word in UNSUPPORTED:
            self.assertIn("Unsupported", catalog[word])
        rows = self.complete("  SeN")
        self.assertEqual(list(rows)[:2], ["send", "sendln"])
        self.assertIn("CR", rows["sendln"])
        self.assertTrue(all(word.startswith("sen") for word in rows))
        self.assertLess(list(rows).index("sendtext"), list(rows).index("sendfile"))
        self.assertNotIn("send", self.complete("SEND"))
        self.assertIn("sprintf2", self.complete("spr"))
        self.assertIn("pause", self.complete("pa"))
        self.assertIn("endif", self.complete("end"))

    def test_names_from_code_preserve_case_and_do_not_include_literals_or_unknown_commands(self):
        source = """RetryCount = 1
retrycount = retrycount + 1
intdim Readings 4
for Row 1 4
    sprintf2 Response '%d' Readings[Row]
next
Rejected 'string'
sendln 'Remark'
; ReallyIgnored = 4
/* RemainsHidden = 'no'
Removed = 4 */
:Retry
"""
        self.assertEqual(list(self.complete("if re", source)), ["Readings", "Response", "RetryCount", "result"])
        self.assertEqual(list(self.complete("sendln ro", source)), ["Row"])
        self.assertEqual(list(self.complete("if RetryCount-re", source))[:3], ["Readings", "Response", "RetryCount"])
        self.assertEqual(list(self.complete("sendln RetryCount", source)), [])
        self.assertEqual(list(self.complete("sendln resX", column=10)), ["result"])

    def test_label_context_handles_forward_targets_and_reserved_names(self):
        source = """:Retry
:retry
:Return
:123Start
; :Refused
/* :Removed */
labelText = ':Red'
"""
        self.assertEqual(list(self.complete("if result <> 0 GOTO Re", source)), ["Retry", "Return"])
        self.assertEqual(list(self.complete("call ", source)), ["123Start", "Retry", "Return"])
        self.assertEqual(list(self.complete("goto 12", source)), ["123Start"])
        self.assertEqual(self.complete("call Missing", source), {})
        self.assertEqual(self.complete(":Ret", source), {})

    def test_condition_inline_command_array_and_operator_contexts(self):
        self.assertEqual(list(self.complete("if res")), ["result"])
        self.assertEqual(list(self.complete("if result = 0 th")), ["then"])
        self.assertEqual(list(self.complete("elseif result = 1 th")), ["then"])
        self.assertIn("sendln", self.complete("if (result <> 0) se"))
        self.assertIn("and", self.complete("if result an"))
        self.assertIn("groupmatchstr3", self.complete("sendln groupm"))
        self.assertEqual(list(self.complete("a[ti")), ["timeout"])
        self.assertEqual(list(self.complete("x = val*mt")), ["mtimeout"])
        self.assertEqual(list(self.complete("do ")), ["while", "until"])
        self.assertEqual(list(self.complete("loop un")), ["until"])
        self.assertEqual(self.complete("sendln sen"), {})

    def test_suppressed_in_comments_strings_and_literals(self):
        for text in ["; sen", "sendln 'sen", 'sendln "sen', "sendln #13", "x = $FF",
                     "/* sen", "x = 34", "send '/*' ; sen"]:
            with self.subTest(text=text):
                self.assertIsNone(completion_context(text, len(text)))
        self.assertIsNone(completion_context("sendln 'send'", 11))
        self.assertIsNone(completion_context("/* send */", 7))
        self.assertIsNone(completion_context("", 0, in_comment=True))
        self.assertIsNone(completion_context("send", 4, in_comment=True))
        self.assertIn("sendln", self.complete("*/ sen", in_comment=True))
        self.assertIn("timeout", self.complete("send ';' ti"))
