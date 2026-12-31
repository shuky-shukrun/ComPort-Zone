<div align="center">

# ComPort Zone

**A modern serial terminal and device-automation workbench for Windows.**

Connect to COM ports, TCP and UDP endpoints, and USBTMC instruments, watch traffic in a structured terminal, fire off saved commands, and run repeatable command files — in an IDE-style desktop app or a matching headless CLI.

![Version](https://img.shields.io/badge/version-1.1.0-3aa675)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB)
![UI](https://img.shields.io/badge/UI-PySide6-41cd52)

<img src="docs/media/comport-zone-terminal.png" alt="ComPort Zone connected to COM6, showing colored TX/RX traffic and the favorites drawer" width="900">

</div>

[User manual](docs/USER_MANUAL.md) · [Download PDF](https://github.com/shuky-shukrun/ComPort-Zone/releases/latest/download/comport-zone-user-manual.pdf) · [Narrated walkthrough and captions](https://github.com/shuky-shukrun/ComPort-Zone/releases/latest#user-manual-and-tutorial)

## What it's for

ComPort Zone is built for the work that happens on a bench: bringing up a new board, debugging firmware over a serial console, talking to instruments and power supplies, and running the same verification steps over and over. It pairs a fast, readable terminal with a saved-command library and a small command-file language, so the manual probing you do once becomes a script you can re-run forever — and the same engine is available headless for CI and automation.

- **Terminal-first** — a structured, color-coded terminal with an integrated `TX>` prompt, timestamps, search, and history.
- **Built for repetition** — save commands, star favorites, and codify sequences into runnable command files with waits and response checks.
- **Connections** — use RS-232 or USB-serial COM ports, raw TCP, UDP, or [USBTMC instruments](#usbtmc-instruments-with-ni-visa).
- **One tool, two faces** — a polished PySide6 desktop app and a `comport-zone` CLI that share the same settings.

## Features

### A structured, live terminal

Every byte is laid out in clean columns — timestamp, direction, and message — with TX in green, RX in blue, and errors and system notices clearly distinguished. Type after the `TX>` prompt and press **Enter** to send; recall earlier commands with the **Up/Down** arrows; autocomplete from history and saved commands with **Ctrl+Space**. Open multiple tabs for independent sessions, search within the active terminal, toggle hex/text display, and zoom with **Ctrl + mouse wheel**.

<div align="center">
<img src="docs/media/comport-zone-live-session.gif" alt="A live serial session: identify, check errors, configure, and read back measurements" width="820">
</div>

### Quick commands, favorites, and history

Keep the commands you use most one click away. The left drawer carries four curated views: **Favorites** (your starred commands and files), **Saved Commands** (the full library, organized into groups, in text or raw-hex mode), **Files** (saved command-file paths), and **History** (everything you've recently sent — re-send it, star it, or promote it to a saved command). Import and export libraries as CSV to share them across machines and teammates.

<div align="center">
<img src="docs/media/comport-zone-quick-actions.gif" alt="Cycling the drawer through Favorites, Saved Commands, Files, and History" width="820">
</div>

### Command-file automation and a built-in editor

Turn a manual sequence into a repeatable script. Command files run top to bottom and understand a small, readable DSL — `SEND`, `WAIT`, `HEX`, `EXPECT`, response `CAPTURE`, variables with `SET` plus `NAME:INCREMENT` / `NAME:DECREMENT`, operator checkpoints with `PAUSE`, messages with `LOG`, repeatable `LOOP` blocks with `BREAK`, and `IF` conditions, plus `{{parameters}}` you fill in at run time. Run them from a terminal tab, the drawer, or the CLI, with **Pause / Resume / Stop** controls and a status line.

The integrated editor opens command files as workspace tabs with line numbers, syntax highlighting, autocomplete, optional unknown-command warnings, find-and-replace, and a one-click run bar that targets any connected session.

<div align="center">
<img src="docs/media/comport-zone-command-editor.png" alt="The command-file editor with syntax-highlighted batch DSL and a run bar" width="900">
</div>

### Control Panel: monitor and drive your gear

Build a control panel of the values you keep checking — voltages, temperatures, fault flags — and let it poll them in the background. Each tile is one command with its own interval, response parse rule (first line or a regex capture), and ordered color rules that turn the tile green/amber/red from the reply; LED tiles make GO/NO-GO states readable across the room, control tiles (button or toggle) *send* on click for ON/OFF rails or zeroing offsets, **setpoint tiles** drive a slider+field with optional readback for analog setpoints, **enum tiles** offer dropdown mode selection with indicator-follows-readback, and **computed tiles** show derived values like `{Volts} * {Amps}` over your other tiles. Every writing tile is gated by a header **Master Arm** toggle — the panel boots disarmed, Esc disarms instantly, and unbinding force-disarms. Numeric tiles paint a 120 s sparkline under the value; double-click any one to open a full chart page with span presets (1/5/30/60 min) and a hover crosshair. A control panel binds to one of your open terminal tabs and shares its connection — or, with per-entry overrides, one panel can drive **multiple devices at once**. Poll traffic stays out of the transcript so the terminal remains yours for manual commands; polling pauses automatically while the port is disconnected or a command file is running, and resumes by itself. Transitions into FAIL/ERROR ring a bell with an unseen badge, flash the taskbar, and (optionally) play a short tone — silenceable per tile or globally. Optional CSV logging captures every parsed value (and every control send, marked with a `kind` column) for unattended runs and audit. Arrange tiles on a drag-and-drop grid (with 2×1/2×2 sizes), keep named control panels in your library and the drawer's Control Panels page, star favorites, share them as JSON, and they restore with your workspace — `File > New Control Panel` or **Ctrl+Shift+D** to manage them.

<div align="center">
<img src="docs/media/comport-zone-control-panel.png" alt="A Control Panel of live value, LED, and status tiles bound to a power supply, with the master-arm header and Favorite Control Panels drawer" width="900">
</div>

<div align="center">
<img src="docs/media/comport-zone-control-panel-chart.png" alt="The full-page chart for a numeric Control Panel tile, with span presets, follow-live, and a hover readout" width="900">
</div>

### A workspace that splits

Drag tabs into side-by-side or stacked panes to watch a terminal while you edit the script that drives it, or compare two devices at once. The drawer, themes, terminal font, and settings stay consistent across panes.

<div align="center">
<img src="docs/media/comport-zone-split-workspace.png" alt="Split workspace with the command-file editor beside a live terminal" width="900">
</div>

### Serial, TCP, and UDP connectivity

Full control over the serial line — port, baud rate, data bits, parity, stop bits, flow control, DTR/RTS, line ending, and auto-reconnect — or point a tab at a raw TCP host/port for network-connected gear, or at a UDP host/port for datagram devices. Connection settings open per tab, and a status bar always shows the active endpoint's state.

UDP is client-only and connectionless: a reply is one whole datagram, so devices that answer without a line terminator work out of the box, and there is no auto-reconnect because there is no link to lose.

<div align="center">
<img src="docs/media/comport-zone-connection.png" alt="The connection settings dialog for a serial port" width="540">
</div>

### USBTMC instruments with NI-VISA

Use **USBTMC** for a USB Test and Measurement instrument that exposes a VISA resource ending in `::INSTR`. If the instrument appears as a COM port, choose **Serial**.

1. Install [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html) on the Windows PC. ComPort Zone includes the PyVISA Python interface. The native VISA driver is a separate installation. For an existing source checkout, rerun `.\setup_dev.bat` to install the Python dependency.
2. Connect the instrument and select its USBTMC mode if the instrument offers several USB modes. Check that NI Measurement & Automation Explorer (NI MAX) shows the device under **Devices and Interfaces**. Close any open test panel before connecting.
3. In a terminal tab, open **Connection Settings**, choose **USBTMC**, and click **Find USBTMC instruments**. Select the resource with the correct serial number, or paste its full name from NI MAX, for example `USB0::0x1234::0x5678::SN123::INSTR`.
4. Start with **LF** and a **2000 ms** I/O timeout. Click **OK**. For an instrument that supports SCPI identification, send `*IDN?` in Text mode. Look for its manufacturer and model in the reply.

ComPort Zone requests one complete VISA message after a SCPI query such as `MEAS:VOLT?`. Ordinary commands send without waiting for a reply. If your instrument responds to every command, enable **Read after every write**. This also works with Hex Bytes, which sends exactly the bytes you enter. Text mode adds the selected line ending once. Replies can contain embedded newlines or end without a newline.

If the list is empty, check the cable and USB mode in NI MAX. A `USB…::RAW` interface requires a different protocol. If a query times out, check the command and line ending in the instrument manual, then increase the timeout for slow measurements. A timeout leaves the session open. If an idle instrument disappears from Windows or VISA discovery, the tab normally changes to **Closed** within about a second. This check sends no commands. Some instruments keep their USB interface visible when you switch to another connection. In that case the tab can stay open until an I/O operation fails. To resume, restore the USB connection and click **Connect**. USBTMC has no automatic retry or passive listening.

For automation, see [USBTMC CLI flags and examples](docs/CLI_REFERENCE.md#usbtmc-flags).

### Keyboard-first, with a command palette

Press **Ctrl+Shift+P** to jump to any action — connect, run a command file, split the workspace, open settings — without leaving the keyboard. Six built-in themes (including ComPort Zone Dark/Light, VS Code Dark, and Windows Terminal) and adjustable terminal fonts let you make it yours.

<div align="center">
<img src="docs/media/comport-zone-command-palette.png" alt="The command palette" width="560">
</div>

### A headless CLI

Everything that matters for automation is scriptable. `comport-zone` shares the GUI's settings and exposes ports, one-shot sends, listening, command-file runs, quick libraries, history, and an interactive REPL — with stable exit codes for CI. The connect-using commands take a **serial COM port** (`--port`), a **raw TCP endpoint** (`--host` / `--tcp-port`), a **UDP endpoint** (`--udp-host` / `--udp-port`), or a **USBTMC resource** (`--usbtmc`).

```powershell
comport-zone send "*IDN?" --port COM6 --read-after 500
comport-zone run bringup.cpz --port COM6 --param RANGE=10
comport-zone listen --host 192.168.1.50 --tcp-port 5025 --timestamps --duration 10
comport-zone send ping --udp-host 192.168.1.50 --udp-port 5025 --expect PONG
```

See [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md) for the full command, flag, and exit-code reference and local TCP and UDP smoke tests.

## Getting started

### Install

After cloning the repository, run the setup script:

```powershell
.\setup_dev.bat
```

It creates or reuses a `.venv`, installs ComPort Zone in editable mode with its dependencies, and runs the test suite. Useful flags: `-SkipTests`, `-WithBuild`, `-RecreateVenv`.

Prefer to do it by hand?

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
```

### Run

```powershell
.\launch_app.bat
```

Once installed, the console script also launches the desktop app:

```powershell
comport-zone
```

> **Looking for a ready-to-run build?** Releases ship a Windows installer (`ComPort_Zone-X.Y.Z-win64-setup.exe`) and a portable zip — no Python required. See [Building a Windows executable](#building-a-windows-executable).

## Command files

Both the Windows installer and portable ZIP include the official runtime for [Tera Term macros (`.ttl`)](docs/TERA_TERM.md). You can run macros offline without installing Tera Term. For source or Python installations, run `.\scripts\install_ttl_runtime.ps1` once.

Choose **+ → New Command File**, switch **Language** to **TTL**, select a connected terminal and click **Run** to try a macro without saving. For a saved file, you can also use `comport-zone run file.ttl --host 127.0.0.1 --tcp-port 5025`. ComPort Zone owns the connection and displays TX/RX.

Press **Ctrl+Space** for suggestions and search **Help → TTL Language Reference** for command support. On serial, TCP and UDP, `sendln` uses the terminal's line ending by default. Select **Use script line endings** or pass `--ttl-raw-eol` to keep the macro's exact bytes. See the [hands-on example](docs/USER_MANUAL.md#run-a-tera-term-macro). Run only trusted macros because they can access files and launch programs.

The editor [highlights TTL, offers autocomplete and checks for common mistakes](docs/TERA_TERM.md#editing-macros) even without the runtime. Type two characters or press **Ctrl+Space** for suggestions and **Tab** to accept. Hover over an underline to see a syntax error, warning or CPZ compatibility note.

Open **Help → TTL Language Reference** to [search the catalog](docs/TERA_TERM.md#ttl-language-reference) by name or description, filter by CPZ support level and see examples and restrictions while editing a macro.

Plain-text command files (run from a terminal tab's **Run** button, the drawer, or `comport-zone run`) send each non-empty line as a command. They also support a small DSL:

Start with the [command-file guide](docs/COMMAND_FILES.md) for step-by-step desktop and CLI instructions, the full command reference, and a [runnable scripting example](src/ComPort_Zone/assets/example-scripting.cpz). The example uses the local TCP echo server, so you can try loops, response capture, variables, conditions, and logging without a device. Fresh installations include **Scripting (loops and capture)** in the Files drawer.

```text
# Comment, or // C-style comment
*IDN?                       // a bare line is sent as-is
SEND version                // same as a bare line
WAIT 1000                   // pause 1000 ms before the next step
EXPECT ComPort              // require matching RX text before continuing
CAPTURE VOLTAGE REGEX VOLT:\s*([0-9.]+) // save the first regex group as $VOLTAGE
SET LIMIT 12.5               // create or replace a runtime variable
LIMIT:INCREMENT 0.5          // mutate a numeric runtime variable
PAUSE Inspect the output     // show a Return/Space checkpoint popup
LOG Voltage is $VOLTAGE      // write a message to the run log
HEX 55 AA 01 0D             // send raw bytes, no line ending
LOOP 3                      // repeat the enclosed block three times
    SEND STATUS?
    WAIT 500
ENDLOOP
IF {{MODE=FAST}} == FAST   // select a branch from a parameter value
    SEND FAST:COMMAND
ELSE
    SEND SAFE:COMMAND
ENDIF
LOOP FOREVER
    SEND STATUS?
    CAPTURE STATE REGEX STATE:(\w+)
    IF $STATE == READY
        BREAK                 // leave the innermost loop
    ENDIF
ENDLOOP
```

- **`SEND <text>`** sends text with the active line ending; a bare line does the same.
- **`WAIT <ms>`** pauses before the next step.
- **`HEX <bytes>`** sends raw bytes with no line ending.
- **`EXPECT <text>`** waits (up to one second, unless `@@expect-timeout` changes it) for RX text containing `<text>`; if it doesn't arrive, the run stops with an error. RX is still shown in the terminal, and matches can span multiple chunks.
- **`CAPTURE <name> REGEX <pattern>`** waits for a regex match using the EXPECT timeout, stores its first capture group (or the full match when there is no group), and makes it available as `$name` to later text-bearing steps. Use `$$` for a literal dollar sign.
- **`SET <name> <value>`** creates or replaces a case-sensitive runtime `$name`. Matching quotes around the whole value are removed.
- **`<name>:INCREMENT [amount]`** and **`<name>:DECREMENT [amount]`** add to or subtract from an existing numeric runtime variable. The amount defaults to `1` and may be a non-negative decimal, parameter, or numeric runtime variable.
- **`PAUSE [message]`** creates an operator checkpoint. In the desktop app, a modal popup displays the resolved message; press Return/Enter/Space or click **Continue**. In the CLI, press Enter when prompted.
- **`LOG <message>`** writes a visible `MSG` entry after resolving runtime variables. The desktop renders it in italic script-message color without a `LOG:` prefix.
- **`LOOP <count>` ... `ENDLOOP`** repeats the enclosed steps exactly `<count>` times. Loops may be nested.
- **`LOOP FOREVER` ... `ENDLOOP`** repeats until you press **Stop** in the desktop app or interrupt the CLI with Ctrl+C. `LOOP INFINITE` is accepted as an alias.
- **`BREAK`** immediately leaves the innermost enclosing loop. Using it outside a loop is a validation error.
- **`IF <left> <operator> <right>` ... `ELSE` ... `ENDIF`** selects one branch. `ELSE` is optional, conditions may be nested, and condition blocks may appear inside loops.

Successful scripting internals (`SET`, variable actions, `WAIT`, control-flow markers, settings,
and successful `EXPECT`/`CAPTURE`) stay out of the terminal transcript. Batch
lifecycle messages and errors remain visible, while script `SEND`/`HEX` traffic
and device replies retain the normal TX/RX presentation.

Condition operators are `==`, `!=`, `<`, `<=`, `>`, `>=`, `CONTAINS`, and `NOT CONTAINS`. Relational operators require numbers; equality compares numerically when both values are numbers and otherwise compares case-sensitive text. Quote a literal that contains spaces:

```text
IF {{VOLTAGE=13.5}} >= 12
    SEND HIGH:RANGE
ENDIF

IF "DEVICE READY" CONTAINS READY
    SEND START
ENDIF

SEND MEAS:VOLT?
CAPTURE VOLTAGE REGEX VOLT:\s*([0-9.]+)\s+V
IF $VOLTAGE > 12
    SEND OUTPUT:OFF
ENDIF
```

### Settings (`@@`)

`@@` directives set execution properties that persist from that line to the end of the run (or until the same one is set again). They must start the line and are never sent to the device:

```text
@@wait 200            # pause 200 ms before each following command
@@expect-timeout 2000 # give EXPECT up to 2000 ms (default 1000)
@@on-error continue   # a failed step logs a warning instead of stopping the run
@@send-mode hex       # read following bare / SEND lines as raw hex bytes
```

- **`@@wait <ms>`** delays before every following command (`0` disables).
- **`@@expect-timeout <ms>`** sets the timeout for following `EXPECT` and `CAPTURE` steps.
- **`@@on-error <stop|continue>`** aborts on a failed step (default `stop`) or logs it and keeps going.
- **`@@send-mode <text|hex>`** interprets following bare/`SEND` lines as text (default) or raw hex bytes; `HEX`/`EXPECT`/`WAIT` are unaffected.

### Parameters

Prompt for values before a run, with optional defaults:

```text
VOLT {{VOLT_VALUE}}            # asked for at run time
CURR {{CURR_VALUE=1.00}}       # pre-filled with 1.00
HEX  {{WAKE_BYTES=55 AA 01 0D}}
```

A value entered once is reused for every later occurrence in the same run. Parameters work in bare lines, `SEND`, `WAIT`, `HEX`, `EXPECT`, `CAPTURE`, `SET`, `LOG`, loop counts such as `LOOP {{COUNT=3}}`, and conditions such as `IF {{LIMIT}} > 12`. Runtime `$NAME` values are separate, exist only for one run, and are produced by `CAPTURE` or `SET`.

## CLI reference

Run `comport-zone` with no arguments (or `gui`) for the desktop app, or a subcommand for headless work. All commands share the GUI's `%LOCALAPPDATA%\ComPortZone\settings.json`.

| Command | Purpose |
| ------- | ------- |
| `ports list` / `ports info COM3` | List COM ports or inspect one. |
| `ports list --usbtmc` | List USBTMC instruments detected by VISA. |
| `send "*IDN?" --port COM3 --read-after 500` | Send text once, optionally wait for RX. |
| `hex 55 AA 01 0D --port COM3` | Send raw bytes. |
| `listen --port COM3 --timestamps --duration 10` | Stream RX as text or hex, with optional logging. |
| `run file.cpz --port COM3 --param NAME=VALUE` | Run a command file with parameters. |
| `run file.ttl --host 127.0.0.1 --tcp-port 5025` | Run a saved Tera Term macro on the selected endpoint. |
| `validate file.cpz` | Parse-check a command file. |
| `quick list` / `quick send LABEL --port COM3` | Manage and send saved commands. |
| `files list` / `files run LABEL --port COM3` | Manage and run saved command files. |
| `settings show --section app` | Inspect, set, export, or import settings. |
| `history list --limit 20` | List or clear command history. |
| `update check` | Compare the local build against the latest GitHub release. |
| `repl --port COM3` | Open an interactive serial REPL. |

Global options include `--json`, `--no-color`, `--quiet`, `--verbose`, and `--config PATH`. Serial commands accept shared connection flags (`--port`, `--baud`, `--data-bits`, `--parity`, `--stop-bits`, `--flow-control`, `--line-ending`, `--dtr`, `--rts`, `--auto-reconnect`). Exit codes are stable: `0` OK, `1` error, `2` usage, `10` port busy, `11` EXPECT failed, `12` missing parameter, `13` parse error, `14` port not found, `15` settings error, `130` interrupted.

`CAPTURE` timeouts also use exit code `11`. When you choose to continue after a response timeout, the CLI reports the combined EXPECT/CAPTURE failure count. A missing runtime variable in an `IF` always stops the run before either branch executes.

## Keyboard shortcuts

| Shortcut | Action | | Shortcut | Action |
| -------- | ------ |-| -------- | ------ |
| `Ctrl+T` | New tab | | `Enter` | Send the `TX>` draft |
| `Ctrl+Shift+T` | Duplicate tab | | `Shift+Enter` | New line in the draft |
| `Ctrl+W` | Close tab | | `Up` / `Down` | Navigate history |
| `Ctrl+Shift+P` | Command palette | | `Ctrl+Space` | Autocomplete |
| `Ctrl+B` | Toggle drawer | | `Ctrl+F` | Search terminal |
| `Ctrl+\` | Split tab right | | `Ctrl+K` | Clear terminal |
| `Ctrl+Enter` | Connect / disconnect | | `Ctrl+=` / `Ctrl+-` | Terminal font size |

## Configuration and data

ComPort Zone autosaves to `%LOCALAPPDATA%\ComPortZone\settings.json`, written atomically with a `settings.json.bak` fallback if the primary file is ever corrupt. Settings cover transport defaults, restored tabs and their state, the split-workspace layout, theme, terminal font, history, and drawer state.

- **App settings** import/export as a versioned JSON file via `File > App Settings Import / Export…`.
- **Quick Commands** and **Quick Files** are action libraries with their own CSV import/export (append or replace, with duplicate skipping) from the drawer or the `Tools` menu.

## Building a Windows executable

Bump the version, then build the installer and portable zip:

```powershell
.\update_version.bat -Bump patch
.\build_exe.bat
```

`build_exe.bat` runs PyInstaller in one-folder mode, embeds Windows version properties, and (with [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed) produces an installer. Output lands in `release\ComPort_Zone-X.Y.Z-win64\`, `…-win64.zip`, and `…-win64-setup.exe`. The installer is per-user and preserves your `settings.json` across upgrades.

The build downloads and verifies the pinned Tera Term archive. To supply a [local copy](docs/TERA_TERM.md#building-windows-packages), run `.\scripts\build_exe.ps1 -TtlRuntimeArchive .\teraterm-5.7.2-x64.zip`.

## Development

- Run the tests: `.\run_tests.bat` (or a focused module, e.g. `.\run_tests.bat tests.test_quick_actions`).
- Architecture and design notes live in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DESIGN.md`](docs/DESIGN.md), and [`docs/LLM_CHANGE_GUIDE.md`](docs/LLM_CHANGE_GUIDE.md).
- Release history is in [`CHANGELOG.md`](CHANGELOG.md) and [`RELEASE_NOTES.md`](RELEASE_NOTES.md).
- CI runs the Windows test suite on every push and pull request; tagged commits build and publish the release artifacts.

## Contributors

Many thanks to **[George Hanna (@georgehanna1993)](https://github.com/georgehanna1993)** for his generous code donation bringing loops, conditions, response capture, runtime variables, and script logging to ComPort Zone, and for helping make the new scripting workflows reliable. This contribution makes repeated bench checks and device automation much easier to share and run.

## Third-party notices

The bundled icon subset comes from [Tabler Icons](https://tabler.io/icons) under the MIT license. See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
