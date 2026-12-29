"""Lexical rules shared by the TTL editor and its static checks. No runtime needed."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Tera Term 5.7.2, CheckReservedWord in teraterm/ttpmacro/ttmparse.cpp
# and the initial system variables in ttl.cpp. Keep in sync with the pinned
# runtime. Terminal commands are split by CPZ bridge support, not TTL validity.
CONTROL = frozenset("""
break call continue do else elseif end endif enduntil endwhile execcmnd exit for goto if
include loop mpause next pause return then until while
""".split())
WORD_OPERATORS = frozenset({"and", "not", "or", "xor"})

UNSUPPORTED = frozenset("""
bplusrecv bplussend callmenu clearscreen closett cygconnect dispstr enablekeyb
getmodemstatus gettitle getttpos kmtfinish kmtget kmtrecv kmtsend loadkeymap logautoclosemode
logrotate quickvanrecv quickvansend recvfile restoresetup scprecv scpsend sendbroadcast
sendfile sendkcode sendlnbroadcast sendlnmulticast sendmulticast setdebug setecho
setmulticastname setserialdelaychar setserialdelayline settitle showtt unlink xmodemrecv
xmodemsend ymodemrecv ymodemsend zmodemrecv zmodemsend
""".split())
COMMUNICATION = UNSUPPORTED | frozenset("""
changedir connect disconnect flushrecv gethostname logclose loginfo logopen logpause
logstart logwrite recvln send sendbinary sendbreak sendln sendtext setbaud setdtr setflowctrl
setrts setspeed setsync testlink wait wait4all waitevent waitln waitn waitrecv waitregex
""".split())
BUILTINS = frozenset("""
basename beep bringupbox checksum16 checksum16file checksum32 checksum32file checksum8
checksum8file clipb2var closesbox code2str crc16 crc16file crc32 crc32file delpassword
delpassword2 dirname dirnamebox exec expandenv fileclose fileconcat filecopy filecreate
filedelete filelock filemarkptr filenamebox fileopen fileread filereadln filerename
filesearch fileseek fileseekback filestat filestrseek filestrseek2 filetruncate fileunlock
filewrite filewriteln findclose findfirst findnext foldercreate folderdelete foldersearch
getdate getdir getenv getfileattr getipv4addr getipv6addr getpassword getpassword2
getspecialfolder gettime getttdir getver ifdefined inputbox int2str intdim ispassword
ispassword2 listbox makepath messagebox passwordbox random regexoption rotateleft rotateright
setdate setdir setdlgpos setenv setexitcode setfileattr setpassword setpassword2 settime show
sprintf sprintf2 statusbox str2code str2int strcompare strconcat strcopy strdim strinsert
strjoin strlen strmatch strremove strreplace strscan strspecial strsplit strtrim tolower
toupper uptime var2clipb yesnobox
""".split())

SYSTEM_VARIABLES = frozenset({
    "result", "inputstr", "timeout", "mtimeout", "matchstr", "paramcnt", "params",
    *(f"groupmatchstr{i}" for i in range(1, 10)),
    *(f"param{i}" for i in range(1, 10)),
})

_WORD_KINDS = {
    word: kind
    for kind, words in (
        ("control", CONTROL | WORD_OPERATORS),
        ("communication", COMMUNICATION),
        ("builtin", BUILTINS),
        ("system", SYSTEM_VARIABLES),
    )
    for word in words
}

_TOKEN = re.compile(
    r"(?P<space>[ \t]+)|(?P<comment>;.*)"
    r"""|(?P<string>'[^']*'|"[^"]*")|(?P<unterminated>['"].*)"""
    r"|(?P<label>:[ \t]*[a-zA-Z0-9_]*)"
    r"|(?P<character>#(?:\$[a-fA-F0-9]+|[0-9]+))"
    r"|(?P<number>\$[a-fA-F0-9]+|[0-9]+)"
    r"|(?P<identifier>[a-zA-Z_][a-zA-Z0-9_]*)"
    r"|(?P<operator>>{2,3}|<<|==|!=|<>|<=|>=|&&|\|\||[-+*/%<>=!~&|^()\[\]])"
    r"|(?P<invalid>.)"
)
_LABEL_NAME = re.compile(r"[a-zA-Z0-9_]+")


@dataclass(frozen=True, slots=True)
class Token:
    kind: str
    start: int
    text: str

    @property
    def word(self) -> str:
        return self.text.lower()

    @property
    def end(self) -> int:
        return self.start + len(self.text)


def tokenize_line(line: str, in_comment: bool = False) -> tuple[list[Token], bool]:
    """Return non-space tokens with Python offsets and the next line's comment state."""
    tokens = []
    pos = 0
    expect_label = False
    while pos < len(line):
        start = pos
        if in_comment or line.startswith("/*", pos):
            close = line.find("*/", pos if in_comment else pos + 2)
            in_comment = close < 0
            pos = len(line) if in_comment else close + 2
            tokens.append(Token("comment", start, line[start:pos]))
            continue
        if expect_label and (match := _LABEL_NAME.match(line, pos)):
            kind = "reference"
        else:
            match = _TOKEN.match(line, pos)
            kind = match.lastgroup
        pos = match.end()
        if kind == "space":
            continue
        text = match.group()
        if kind == "identifier":
            kind = _WORD_KINDS.get(text.lower(), kind)
        tokens.append(Token(kind, start, text))
        expect_label = kind == "control" and text.lower() in {"goto", "call"}
    return tokens, in_comment
