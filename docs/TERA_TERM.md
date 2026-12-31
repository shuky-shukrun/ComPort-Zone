# Running Tera Term macros

Open a trusted `.ttl` file or choose **+ → New Command File** and switch
**Language** to **TTL**. Select the connected terminal that should receive
the commands and click **Run**. ComPort Zone uses the official Tera Term
macro engine. The selected ComPort Zone session owns the connection
and shows TX and RX. No Tera Term terminal or second COM handle is needed.

**Run only trusted macros.** The native engine can operate on local files,
execute programs and show dialogs with your Windows user's permissions.
Stopping a run does not undo earlier commands or stop programs the macro launched.

## Windows installer and portable ZIP

Both Windows packages include the official Tera Term 5.7.2 x64 macro
runtime. Install ComPort Zone or extract the entire portable ZIP, including
`app\runtimes\teraterm-5.7.2-x64`. You can run macros offline without
installing Tera Term. ComPort Zone keeps the connection and launches
`ttpmacro.exe` only when you run a macro.

An explicit `CPZ_TTL_RUNTIME` directory takes precedence. Otherwise the
packaged executable looks beside itself for the bundled runtime, then
uses the per-user runtime if the bundle directory is absent. A damaged
bundle fails verification. Reinstall or re-extract the package to repair it.

## Running from source or a Python installation

From the repository root, run the following in PowerShell.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\install_ttl_runtime.ps1
```

For an offline machine, copy the [installation script](../scripts/install_ttl_runtime.ps1)
and the **teraterm-5.7.2-x64.zip** asset from the
[official 5.7.2 release](https://github.com/TeraTermProject/teraterm/releases/tag/v5.7.2).
From the directory containing both files, run the following.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_ttl_runtime.ps1 -Archive .\teraterm-5.7.2-x64.zip
```

The script checks the archive SHA-256
`606b55a30bff0bb9fc8092ade1dbbeadbfc309e338e5b7839d7a10070b88a3d6`.
It copies the unmodified `ttpmacro.exe`, `ttpcmn.dll`, `portable.ini`,
`license.txt` and `teraterm.chm` into
`%LOCALAPPDATA%\ComPortZone\runtimes\teraterm-5.7.2-x64`. The desktop and CLI
check both binaries against pinned hashes at launch. Execution uses local
files only and requires a Windows desktop session capable of DDE.

For a custom install, pass `-Destination` and set `CPZ_TTL_RUNTIME` to that
directory in the environment of both CPZ entry points. Keep it separate from a
full Tera Term installation. CPZ rejects a directory containing `ttermpro.exe`.
No file associations, registry changes or new Python packages are required.

## Building Windows packages

The build downloads the official ZIP and verifies its SHA-256 before
extracting the five files listed above into the application folder. To build
with a local copy of the pinned archive, run the following from the repository
root with the build dependencies installed.

```powershell
.\scripts\build_exe.ps1 -TtlRuntimeArchive .\teraterm-5.7.2-x64.zip
```

The build checks the runtime files in the shared installer input and in the
finished ZIP. The release workflow also installs the package on its Windows
runner and runs both TTL and CPZ scripts against a UDP loopback endpoint.
To repeat the check on an installed or extracted package, pass the folder
containing `app` to the verifier.

```powershell
.\.venv\Scripts\python.exe scripts\check_ttl_bundle.py "C:\path\to\ComPort Zone" --smoke
```

### Third-party notices

Tera Term is copyright 1994–1998 T. Teranishi and 2004–2026 TeraTerm Project,
licensed under the three-clause BSD license. Keep the distribution's
`license.txt` and the **License and Copyright** section of the English help
(`teraterm.chm`) with any offline installation. The latter covers libraries
including Oniguruma, SFMT and LibreSSL. The
[upstream notices](https://teratermproject.github.io/manual/5/en/about/copyright.html)
are also available online. The CPZ repository contains no runtime binaries.

## Try the included loopback example

Start the [local server](../resources/tcp_echo_server.py) in one console.

```powershell
python resources/tcp_echo_server.py
```

In a second console, run the [saved macro](../resources/echo.ttl).

```powershell
comport-zone run resources/echo.ttl --host 127.0.0.1 --tcp-port 5025 --non-interactive
```

Expect three `PONG` replies, a line beginning with `TIME`, and exit code 0.
In the GUI, connect a TCP terminal to `127.0.0.1:5025`, then open the same
file in the editor and choose that terminal as the target. The terminal's
Run dialog, Quick Files, the editor's **Run in Terminal** menu,
`comport-zone files run LABEL` and the REPL's `/run path.ttl` also use the
native engine. The CLI's `--log` records rendered events. Use `--json` for
line-delimited events including raw RX in the `hex` field.

## Editing macros

New tabs start in **CPZ** mode. Switch a draft between **CPZ** and **TTL**
without losing text or undo history. **Ctrl+S** opens **Save As** with the
selected language's extension. After opening or saving a file, its extension
determines the language. The editor recognizes `.ttl` in any letter case.
When quitting the app, choose **Keep Draft** to restore an unsaved TTL tab
with its text, language and working folder next time. **Discard** removes
the draft. Restoring a tab never runs it.

### Running without saving

Both **Run** and **Run in Terminal** use the text in the editor when you start
the run. You can keep editing for the next run. The asterisk stays on an
unsaved tab.

| Editor state | File opened by Tera Term |
| --- | --- |
| New TTL draft | A temporary `.ttl` file in **Working folder** |
| Edited `.ttl` file | A temporary `.ttl` file beside the original |
| Saved, unchanged `.ttl` file | The original file |

The default working folder is `%LOCALAPPDATA%\ComPortZone\Drafts`. Choose
**Working folder…** to use an existing directory for relative `include`
paths and logs. The folder must be writable. CPZ removes the temporary
file when the macro finishes, stops or fails. Logs and other files the macro
creates remain. If the macro relies on its exact filename, save it before
running. Quick Files, the terminal's Run dialog and the CLI use saved files.

### Line endings

By default, `sendln` uses the selected terminal's line ending. For example,
if a device answers manual commands with **CRLF**, `sendln 'SYST:ERR?'`
sends the same bytes. If the session is set to **None**, CPZ keeps the
macro's CR so that `sendln` still terminates the line.

Check **Use script line endings** beside **Run** to preserve the macro's
bytes. In a narrow pane, open **⋯** to find the checkbox. The choice applies
to **Run** and **Run in Terminal** for this editor tab, including drafts.
Opening a file starts with the default. Quick Files and the terminal's
Run dialog always use the session default. The terminal reports the effective
line ending when each macro starts.

| TTL command | CRLF session, unchecked | Checked |
| --- | --- | --- |
| `sendln 'Q'` | Q + CRLF | Q + CR |
| `send 'Q' #13` | Q + CRLF | Q + CR |
| `send 'Q' #10` | Q + LF | Q + LF |
| `send 'Q' #13#10` | Q + CRLF | Q + CRLF |
| `send 'Q'` | Q | Q |
| `sendbinary 'Q' 13` | Q + CR | Q + CR |

Tera Term sends CPZ identical data for the first two rows. CPZ converts
only the final CR of a text write, including `sendtext`. If your macro
sends CR and LF in separate commands, check **Use script line endings**
to avoid sending an extra LF on a CRLF session. You can also send both
bytes in a single command with `send 'Q' #13#10`.

For the same override in `run`, `files run` or the REPL's `/run`, add
`--ttl-raw-eol`. It applies only to that invocation.

### Syntax highlighting

Highlighting, autocomplete and live
checks work without installing Tera Term or connecting to a device. Control words, terminal
commands, built-ins, system variables, labels, numbers, strings and comments
have distinct colors in light and dark themes. Character codes such as `#13`
are part of TTL strings. Use `;` for a line comment or `/* ... */` across lines.

### Autocomplete

Type two characters or press **Ctrl+Space** to open suggestions at the cursor.
Use the arrow keys to select a row and **Tab** to insert the name. **Esc**
closes the list. **Enter** starts a new line without accepting a suggestion.

| Type | Suggestions |
| --- | --- |
| `sen` | `send`, `sendln` and other matching commands, with a short description |
| `if res` | `result` and matching variables from this macro |
| `if result = 1 th` | `then` |
| `goto re` or `call re` | Matching labels such as `:Retry`, inserted as `Retry` |

Matching ignores case. The editor preserves the spelling of local names and
finds labels anywhere in the current file. It skips quoted strings and comments
and never reads included files. Commands that the CPZ bridge cannot run appear
last with a warning. Terminal history, Quick Commands and CPZ directives stay
out of the TTL list.

### Live checks

Hover over an underline for an explanation. The status bar counts each kind
of issue. Hover over the counts for a list of the first ten findings.

| Underline | Meaning | Example |
| --- | --- | --- |
| Red | Syntax error | An unfinished string, a missing operand or an unclosed `if … then` block |
| Orange | Possible mistake | An unknown command, a suspicious argument or a label missing from this file |
| Yellow | CPZ compatibility warning | A valid terminal operation such as `settitle` or a `logopen` request for a text log |

**Warn unknown commands** controls only unknown command warnings. The editor
keeps your CPZ and TTL choices separate. The checker uses the
[Tera Term 5.7.2 keyword list](https://github.com/TeraTermProject/teraterm/blob/v5.7.2/teraterm/ttpmacro/ttmparse.cpp)
and checks common command arguments. It never runs code, evaluates variables
or opens included files. A label defined in an include can therefore produce
a warning.

The checks are advisory and Tera Term makes the
final syntax decision when it runs the macro. CPZ parameter substitution
stays off for TTL. The CLI's `validate file.ttl` exits
2 without executing the file. `--param` is a CPZ-only option. TTL controls
its own timeouts and failure handling.

## TTL Language Reference

Choose **Help → TTL Language Reference** or search for `TTL` in the command
palette (**Ctrl+Shift+P**). Keep the reference open alongside the editor.
The catalog works offline, even without a connection or the macro runtime.

Use **Ctrl+F** to focus the search field. Type a name or several words such
as `binary log`. The search covers names, categories, descriptions, compatibility
notes and examples. Exact names and prefix matches appear first. Choose a
category or support level to narrow the list. The support counts reflect the
current search and category. **Reset** restores all entries.

Select a row or use the up and down arrows to read the details. **Copy name**
copies only the selected name. **Open manual** opens the corresponding
[Tera Term 5 manual](https://teratermproject.github.io/manual/5/en/macro/command/index.html)
page in your browser. The online manual can cover versions newer than the
pinned runtime.

| CPZ support | Meaning | Example |
| --- | --- | --- |
| Supported | The native engine or the CPZ session handles the operation. | `sendln` uses the session line ending by default. |
| Partially supported | The details explain which arguments, transports or run modes work. | `logopen` requires binary logging without screen capture. `setdtr` requires serial with flow control off. `inputbox` requires an interactive run. |
| Unsupported | The operation needs a terminal feature the CPZ bridge does not provide. | `settitle` needs a Tera Term window. |

These labels describe compatibility with CPZ. Individual argument combinations,
device capabilities and Windows permissions can still affect a run. The editor
warns about unsupported commands and specific incompatible options. A partially
supported command can be valid in the current session.

## Compatibility

| Area | Behavior |
| --- | --- |
| Native language | TTPMACRO handles variables, includes, loops, conditions, file and string operations, `timeout`, `mtimeout`, `result`, `inputstr` and regex captures. |
| TX | [Line endings](#line-endings) apply to a final CR in text. Explicit LF, CRLF and `sendbinary` bytes are preserved. CPZ writes immediately, including unterminated requests. |
| RX | `wait`, `waitln`, `waitregex`, `recvln` and `flushrecv` use the native receive buffer. `flushrecv` clears the macro buffer only. `setsync 1` gates each advise by encoded free space. Async mode has the engine's 16 KiB ring limit. A bridge backlog above 4 MiB fails the run. |
| Connection | `testlink` reports 2 when connected and 1 when linked but disconnected. A connected `connect` returns 2. After `disconnect`, `connect` reuses the same CPZ profile, ignoring host, port and switches in the TTL string. A failed attempt sets `result` to 1. `gethostname` returns the selected host or COM name. |
| Transports | Serial, raw TCP and UDP use the session's existing adapter. The macro sees a byte stream, including for UDP. USBTMC requires solicited reads and is rejected. CPZ supplies no Telnet or SSH negotiation. Unexpected link loss fails the macro, even if CPZ later reconnects. |
| Serial controls | `setbaud` / `setspeed`, `setflowctrl`, `setdtr`, `setrts` and `sendbreak` target the open port. DTR and RTS require flow control to be off. Changes affect the live connection and do not edit saved settings. |
| Logging | `logopen 'capture.bin' 1 0` creates a raw RX log. Use 1 as the second flag to append. `logpause`, `logstart`, `logwrite`, `loginfo`, `logclose` and `changedir` are supported. Paths start in the macro directory. The log closes on exit and is separate from CPZ session logging. Text logging, screen capture and log rotation are unsupported. |
| Run controls | Pause and Resume use the pinned engine's own control and verify the button state changed. Wait processing and timers can continue while paused. Stop or CLI Ctrl+C ends the owned macro process. A normal desktop or REPL run leaves the session open unless the script disconnects it. Standalone CLI runs release the endpoint on exit. |
| Errors | The bridge reports native error dialogs, failed writes, lost connections and unknown terminal operations. `--non-interactive` rejects native modal prompts. Use `setexitcode` to signal a failed application-level check. A wait timeout by itself does not fail a run. CLI exit codes 1–255 pass through, other nonzero statuses are reported and mapped to 1. Ctrl+C returns 130. |

The engine reads the file using its own encoding rules. For non-ASCII text,
use UTF-8 with a BOM. CPZ writes saved macros and draft snapshots in that form. Unmarked files
may be interpreted using a legacy encoding by TTPMACRO. Running the saved
file leaves it unchanged. The pinned runtime uses a `MAX_PATH` filename buffer.

Terminal window operations such as `clearscreen`, `settitle` and `showtt`,
protocol file transfers, broadcast, keyboard emulation, and serial delay
settings fail explicitly. Keep the DDE link for the entire run. Workflows
that use `unlink`, launch a different terminal or depend on that terminal's
screen, settings or plugins are outside the bridge. CPZ cannot mediate native
language operations that run entirely inside TTPMACRO.

## Protocol and verification

The adapter follows the pinned [client](https://github.com/TeraTermProject/teraterm/blob/v5.7.2/teraterm/ttpmacro/ttmdde.c),
[server](https://github.com/TeraTermProject/teraterm/blob/v5.7.2/teraterm/teraterm/ttdde.c),
[command identifiers](https://github.com/TeraTermProject/teraterm/blob/v5.7.2/teraterm/common/ttddecmnd.h)
and [binary encoding](https://github.com/TeraTermProject/teraterm/blob/v5.7.2/teraterm/common/ddelib.cpp).
Each child gets a private `/D=` topic under service `TERATERM`. The server
checks the DDE peer and control-window process IDs, handles `XTYP_EXECUTE`,
serves `PARAM` and posts `DATA` advises in `CF_OEMTEXT`. It sends connection
state via `WM_USER + 23`. Send frames contain a four-byte big-endian length
and one trailing NUL. Both directions escape bytes 00 and 01 as 01 01 and
01 02. A TX confirmation taking more than 850 ms fails the macro to stay
within the engine's one-second DDE deadline.

```powershell
.\run_tests.bat tests.test_ttl_reference tests.test_ttl_syntax tests.test_ttl_completion tests.test_ttl_editor tests.test_ttl tests.test_ttl_windows tests.test_ttl_packaging
```

The Windows tests run automatically when the pinned runtime is installed.
They use in-memory transports and loopback TCP. They cover the GUI, CLI,
Quick Files, REPL, native errors, connection state, stop, pause, independent
sessions, polling exclusion, binary traffic and synchronized buffering.
For the reference check, the same saved request/response macro produced
identical CR-terminated binary and UTF-8 bytes in CPZ and Tera Term 5.7.2
with Telnet disabled. In a separate run the standalone terminal held
unterminated writes until the test timed out. Do not rely on matching
packet boundaries or send timing.
