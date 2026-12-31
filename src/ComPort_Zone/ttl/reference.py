"""Offline TTL language reference for CPZ's pinned Tera Term runtime."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .completion import COMMAND_HINTS
from .syntax import BUILTINS, COMMUNICATION, CONTROL, SYSTEM_VARIABLES, UNSUPPORTED, WORD_OPERATORS


class Support(StrEnum):
    SUPPORTED = "Supported"
    PARTIAL = "Partially supported"
    UNSUPPORTED = "Unsupported"


# Membership comes exclusively from syntax.py. The extra metadata here explains
# behavior in CPZ, including constraints that depend on the session or arguments.
_CATEGORIES = {
    "Communication": COMMUNICATION,
    "Control": CONTROL,
    "Built-in": BUILTINS,
    "Operator": WORD_OPERATORS,
    "System variable": SYSTEM_VARIABLES,
}
_SERIAL = "Requires a connected serial port. Changes affect the live connection only."
_LINES = "Requires a connected serial port with flow control turned off."
_DIALOG = "Requires an interactive session. The CLI rejects modal prompts in --non-interactive mode."
_PASSWORD = "A missing password can trigger a prompt. The CLI rejects prompts in --non-interactive mode."
_LIMITS = {
    "connect": "CPZ reuses the selected connection profile. A different host, port or switch in the macro is ignored.",
    "disconnect": "CPZ disconnects the selected session immediately, even if the macro requests confirmation.",
    "logopen": "Only binary RX logs are available. Set binary to 1 and screen capture to 0. "
               "The append flag is 1 to keep existing data or 0 to overwrite it.",
    "waitevent": "CPZ owns the connection. Unlinking or losing the session ends the macro, so those events "
                 "cannot be used for recovery.",
    "wait4all": "Each macro is linked to one CPZ session. It cannot wait on several terminal windows.",
    "sendbreak": "Requires a connected serial port. TCP and UDP have no serial break signal.",
    "setbaud": _SERIAL,
    "setspeed": _SERIAL,
    "setflowctrl": _SERIAL,
    "setdtr": _LINES,
    "setrts": _LINES,
    **dict.fromkeys("dirnamebox filenamebox inputbox listbox messagebox passwordbox yesnobox".split(), _DIALOG),
    **dict.fromkeys(("getpassword", "getpassword2"), _PASSWORD),
}

_TRANSFER = "The CPZ bridge has no Tera Term file-transfer service."
_UNAVAILABLE = {
    **dict.fromkeys("sendfile recvfile scpsend scprecv kmtfinish kmtget".split(), _TRANSFER),
    **dict.fromkeys("sendbroadcast sendlnbroadcast sendmulticast sendlnmulticast setmulticastname".split(),
                    "CPZ routes each macro to one terminal. Broadcast and multicast require Tera Term windows."),
    "unlink": "CPZ requires the DDE link for the entire run. Closing it ends the macro.",
    "cygconnect": "CPZ cannot start a Cygwin terminal. Select an existing CPZ session.",
    "getmodemstatus": "The CPZ bridge does not expose a modem status register.",
    "logautoclosemode": "CPZ always closes the macro log when the run ends.",
    "logrotate": "CPZ does not rotate macro logs.",
    "setserialdelaychar": "CPZ writes the outgoing bytes without a per-character delay.",
    "setserialdelayline": "CPZ does not implement the Tera Term line delay setting.",
}

_SUMMARY = {
    **COMMAND_HINTS,
    "break": "Leave the current loop",
    "continue": "Skip to the next loop iteration",
    "do": "Begin a loop with an optional while or until condition",
    "loop": "End a do block with an optional while or until condition",
    "until": "Repeat until the condition becomes true",
    "enduntil": "Close an until loop",
    "while": "Repeat while the condition is true",
    "endwhile": "Close a while loop",
    "include": "Read another TTL file into the macro",
    "execcmnd": "Execute a TTL statement stored in a string",
    "end": "Finish the macro",
    "exit": "Leave the current include file or finish the main macro",
    "and": "Bitwise AND of two integers",
    "or": "Bitwise OR of two integers",
    "xor": "Bitwise exclusive OR of two integers",
    "not": "Invert the bits of an integer",
    "changedir": "Change the base directory for terminal log files",
    "gethostname": "Read the connected host or COM port name into a variable",
    "logclose": "Close the current macro log",
    "loginfo": "Read the log filename and option flags",
    "logpause": "Pause recording incoming bytes in the macro log",
    "logstart": "Resume a paused macro log",
    "logwrite": "Write a string directly to the open macro log",
    "setbaud": "Change the serial baud rate",
    "setspeed": "Change the serial baud rate (alias of setbaud)",
    "setflowctrl": "Change serial flow control",
    "setdtr": "Set or clear the DTR line",
    "setrts": "Set or clear the RTS line",
    "wait4all": "Wait for a match across linked terminals",
    "waitevent": "Wait for a timeout or a link or connection event",
    "waitn": "Read a specified number of bytes into inputstr",
    "waitrecv": "Check for a string at a position in a fixed-length receive buffer",
    "callmenu": "Invoke a Tera Term menu action",
    "clearscreen": "Clear a terminal screen",
    "closett": "Close the linked Tera Term window",
    "cygconnect": "Open a Cygwin connection",
    "dispstr": "Display a string on the terminal screen",
    "enablekeyb": "Enable or disable terminal keyboard input",
    "getmodemstatus": "Read serial modem status signals",
    "gettitle": "Read the terminal window title",
    "getttpos": "Read the terminal window position",
    "kmtfinish": "End a remote Kermit server session",
    "kmtget": "Request a file from a Kermit server",
    "loadkeymap": "Load a keyboard mapping file",
    "logautoclosemode": "Choose whether the log closes when the macro ends",
    "logrotate": "Configure terminal log rotation",
    "recvfile": "Capture incoming data directly to a file",
    "restoresetup": "Load terminal settings from a setup file",
    "sendbroadcast": "Send data to all terminal windows",
    "sendfile": "Transmit the contents of a file",
    "sendkcode": "Emulate a terminal keystroke",
    "sendlnbroadcast": "Send a line to all terminal windows",
    "sendlnmulticast": "Send a line to a named terminal group",
    "sendmulticast": "Send data to a named terminal group",
    "setdebug": "Change the terminal debug display mode",
    "setecho": "Change terminal local echo",
    "setmulticastname": "Assign a terminal to a multicast group",
    "setserialdelaychar": "Set the delay between serial characters",
    "setserialdelayline": "Set the delay between serial lines",
    "settitle": "Change the terminal window title",
    "showtt": "Change the visibility of the terminal window",
    "unlink": "Release the link to the terminal",
    "basename": "Extract the filename from a path",
    "beep": "Play a system beep",
    "bringupbox": "Bring the status dialog to the foreground",
    "clipb2var": "Read clipboard text into a variable",
    "closesbox": "Close the status dialog",
    "code2str": "Convert an integer character code to a string",
    "dirname": "Extract the directory portion of a path",
    "dirnamebox": "Ask the user to select a directory",
    "exec": "Launch a local program",
    "expandenv": "Expand environment variables in a string",
    "fileclose": "Close a file handle",
    "fileconcat": "Append the contents of one file to another",
    "filecopy": "Copy a file",
    "filecreate": "Create a file and obtain a handle",
    "filedelete": "Delete a file",
    "filelock": "Lock an open file",
    "filemarkptr": "Mark the current position in a file",
    "filenamebox": "Ask the user to select a filename",
    "fileopen": "Open a local file and obtain a handle",
    "fileread": "Read a specified amount of data from an open file",
    "filereadln": "Read the next line from a file",
    "filerename": "Rename or move a file",
    "filesearch": "Check whether a file exists",
    "fileseek": "Move the file pointer",
    "fileseekback": "Return to the marked file position",
    "filestat": "Read file size and timestamp information",
    "filestrseek": "Search forward for a string in a file",
    "filestrseek2": "Search backward for a string in a file",
    "filetruncate": "Change a file's length",
    "fileunlock": "Release a file lock",
    "filewrite": "Write data to an open file",
    "filewriteln": "Write a line to an open file",
    "findclose": "Release a file search handle",
    "findfirst": "Start a search for filenames matching a pattern",
    "findnext": "Get the next matching filename",
    "foldercreate": "Create a directory",
    "folderdelete": "Delete a directory",
    "foldersearch": "Check whether a directory exists",
    "getdate": "Format the current date as a string",
    "getdir": "Read the macro's current directory",
    "getenv": "Read an environment variable",
    "getfileattr": "Read a file's attributes",
    "getipv4addr": "Get local IPv4 addresses",
    "getipv6addr": "Get local IPv6 addresses",
    "getspecialfolder": "Get the path to a Windows special folder",
    "gettime": "Format the current time as a string",
    "getttdir": "Read the macro runtime installation directory",
    "getver": "Read or compare the Tera Term version",
    "ifdefined": "Check whether a variable exists and get its type in result",
    "inputbox": "Prompt for text and store the reply in inputstr",
    "int2str": "Convert an integer to a decimal string",
    "intdim": "Declare an integer array",
    "listbox": "Ask the user to choose an item from a list",
    "makepath": "Join a directory and filename into a path",
    "messagebox": "Display a message and wait for acknowledgment",
    "passwordbox": "Prompt for masked input and store it in inputstr",
    "random": "Generate a random integer",
    "regexoption": "Configure regular expression syntax and encoding",
    "rotateleft": "Rotate the bits of an integer to the left",
    "rotateright": "Rotate the bits of an integer to the right",
    "setdate": "Set the system date",
    "setdir": "Change the macro's working directory",
    "setdlgpos": "Position macro dialogs",
    "setenv": "Set an environment variable",
    "setfileattr": "Change file attributes",
    "settime": "Set the system clock",
    "show": "Change the visibility of the macro control window",
    "sprintf": "Write formatted text to inputstr",
    "statusbox": "Show or update a status message",
    "str2code": "Pack character bytes from a string into an integer",
    "str2int": "Convert a numeric string to an integer",
    "strconcat": "Append text to a string variable",
    "strcopy": "Copy a substring into another variable",
    "strdim": "Declare a string array",
    "strinsert": "Insert text into a string",
    "strjoin": "Join groupmatchstr values using a separator",
    "strlen": "Store the string length in result",
    "strmatch": "Match a regular expression against a string",
    "strremove": "Remove a substring by position and length",
    "strreplace": "Replace text using a regular expression",
    "strscan": "Find a substring and put its position in result",
    "strspecial": "Expand escape sequences in a string",
    "strsplit": "Split text into groupmatchstr variables",
    "strtrim": "Trim specified characters from both ends of a string",
    "tolower": "Convert text to lowercase",
    "toupper": "Convert text to uppercase",
    "uptime": "Read the millisecond counter since Windows started",
    "var2clipb": "Copy a value to the clipboard",
    "yesnobox": "Ask a yes or no question and store the answer in result",
    "paramcnt": "Number of macro arguments including the macro filename",
    "params": "Array of macro arguments, starting with the filename at index 1",
    "param1": "Filename of the running macro",
}

# Command families have identical semantics apart from the protocol or index.
for _prefix, _protocol in {
    "bplus": "B-Plus", "kmt": "Kermit", "quickvan": "Quick-VAN", "scp": "SCP",
    "xmodem": "XMODEM", "ymodem": "YMODEM", "zmodem": "ZMODEM",
}.items():
    for _suffix, _action in (("send", "Send"), ("recv", "Receive")):
        _SUMMARY[_prefix + _suffix] = f"{_action} a file using {_protocol}"
        _UNAVAILABLE[_prefix + _suffix] = _TRANSFER

for _algorithm in ("checksum8", "checksum16", "checksum32", "crc16", "crc32"):
    _SUMMARY[_algorithm] = f"Calculate {_algorithm.upper()} for a string"
    _SUMMARY[_algorithm + "file"] = f"Calculate {_algorithm.upper()} for a file"

for _verb, _action in {
    "del": "Delete", "get": "Retrieve", "is": "Check for", "set": "Store",
}.items():
    _SUMMARY[_verb + "password"] = f"{_action} a named password in a file"
    _SUMMARY[_verb + "password2"] = f"{_action} a named password in the password2 file format"

for _index in range(1, 10):
    _SUMMARY[f"groupmatchstr{_index}"] = f"Captured group {_index} from a regular expression or split string"
    if _index > 1:
        _SUMMARY[f"param{_index}"] = f"Macro argument at position {_index}"

_EXAMPLES = {
    "and": "flags = 7 and 3",
    "or": "flags = 1 or 4",
    "xor": "flags = 7 xor 2",
    "not": "flags = not 0",
    "send": "send 'PING' #13#10",
    "sendln": "sendln 'PING'",
    "sendtext": "sendtext 'Hello'",
    "sendbinary": "sendbinary 0 1 $FF",
    "wait": "wait 'OK' 'ERROR'",
    "waitln": "waitln 'PONG'",
    "waitregex": "waitregex 'value=([0-9]+)'",
    "recvln": "recvln\nstrcompare inputstr 'OK'",
    "inputstr": "recvln\nstrcompare inputstr 'OK'",
    "timeout": "timeout = 3\nwait 'OK'",
    "mtimeout": "timeout = 0\nmtimeout = 500",
    "setsync": "setsync 1",
    "testlink": "testlink\nif result <> 2 end",
    "connect": "connect ''",
    "disconnect": "disconnect 0",
    "gethostname": "gethostname host",
    "logopen": "logopen 'capture.bin' 1 0",
    "logwrite": "logwrite 'Checkpoint'#13#10",
    "setbaud": "setbaud 115200",
    "setspeed": "setspeed 115200",
    "setrts": "setrts 1",
    "setdtr": "setdtr 1",
    "setflowctrl": "setflowctrl 3",
    "pause": "pause 2",
    "mpause": "mpause 250",
    "goto": ":retry\nwait 'OK'\nif result = 0 goto retry",
    "call": "call probe\nend\n:probe\nsendln 'PING'\nreturn",
    "strcompare": "strcompare inputstr 'OK'",
    "sprintf2": "sprintf2 msg 'Value %d' result",
    "setexitcode": "setexitcode 1",
    "messagebox": "messagebox 'Done' 'Test'",
    "include": "include 'setup.ttl'",
    **dict.fromkeys(("if", "then", "else", "endif", "result"), "if result = 1 then\n  sendln 'NEXT'\nelse\n  end\nendif"),
    **dict.fromkeys(("for", "next"), "for i 1 3\n  sendln 'PING'\nnext"),
    **dict.fromkeys(("do", "loop"), "do\n  wait 'OK'\nloop until result = 1"),
}

# The Tera Term manual groups related words under a single page.
_MANUAL_PAGES = {
    **dict.fromkeys(("do", "loop"), "doloop"),
    **dict.fromkeys(("for", "next"), "fornext"),
    **dict.fromkeys(("if", "then", "elseif", "else", "endif"), "ifthenelseif"),
    **dict.fromkeys(("findfirst", "findnext", "findclose"), "findoperations"),
    "enduntil": "until",
    "endwhile": "while",
    **{word: word.removesuffix("file") for word in BUILTINS if word.endswith("file")},
}


@dataclass(frozen=True, slots=True)
class ReferenceEntry:
    name: str
    category: str
    support: Support
    description: str
    note: str
    example: str

    @property
    def manual_url(self) -> str:
        root = "https://teratermproject.github.io/manual/5/en/macro/"
        if self.name in SYSTEM_VARIABLES:
            return root + "syntax/variables.html"
        if self.name in WORD_OPERATORS:
            return root + "syntax/expressions.html"
        return root + f"command/{_MANUAL_PAGES.get(self.name, self.name)}.html"


def _support(name: str) -> tuple[Support, str]:
    if name in UNSUPPORTED:
        return Support.UNSUPPORTED, _UNAVAILABLE.get(
            name, "This operation requires a Tera Term terminal window or its settings. CPZ owns the session."
        )
    if name in _LIMITS:
        return Support.PARTIAL, _LIMITS[name]
    if name.startswith("param"):
        note = "The native engine receives the macro path as the first argument. CPZ supplies no additional arguments."
    elif name in ("sendln", "send", "sendtext"):
        note = (
            "By default, sendln and a final CR (#13) in text use the session line ending. "
            "Select Use script line endings or pass --ttl-raw-eol to keep CR. "
            "A session set to None also keeps CR. Explicit LF and CRLF stay unchanged."
        )
    elif name == "sendbinary":
        note = "Sends bytes exactly as supplied, regardless of the session line ending or editor checkbox."
    elif name in COMMUNICATION:
        note = "Uses the selected CPZ session. Macros can run on serial, raw TCP or UDP connections."
    else:
        note = "Handled by the native Tera Term macro engine. Local operations use your Windows account."
    return Support.SUPPORTED, note


def _entries() -> tuple[ReferenceEntry, ...]:
    entries = []
    for category, words in _CATEGORIES.items():
        for name in words:
            support, note = _support(name)
            entries.append(ReferenceEntry(name, category, support, _SUMMARY[name], note, _EXAMPLES.get(name, "")))
    return tuple(sorted(entries, key=lambda entry: entry.name))


ENTRIES = _entries()


def search_reference(
    query: str = "", *, category: str | None = None, support: Support | None = None,
) -> list[ReferenceEntry]:
    """Filter locally and put exact name and prefix matches before other hits."""
    terms = query.casefold().split()
    matches = []
    for entry in ENTRIES:
        if category and entry.category != category:
            continue
        if support and entry.support != support:
            continue
        text = f"{entry.name} {entry.category} {entry.description} {entry.note} {entry.example}".casefold()
        if all(term in text for term in terms):
            matches.append(entry)
    if terms:
        matches.sort(key=lambda entry: (entry.name != terms[0], not entry.name.startswith(terms[0])))
    return matches
