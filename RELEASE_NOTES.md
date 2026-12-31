# ComPort Zone v1.1.0 Release Notes

Release date: 2026-12-31

Run Tera Term macros directly on your ComPort Zone terminal. Both Windows downloads include the macro runtime, so you can work offline without a separate Tera Term installation.

## Try a macro

1. Connect a serial, TCP or UDP terminal. Open a trusted `.ttl` file or choose **+ → New Command File** and switch **Language** to **TTL**.
2. Press **Ctrl+Space** for suggestions. The editor highlights syntax and reports errors as you type. Search **Help → TTL Language Reference** for examples and details on supported, partially supported and unsupported commands.
3. Check the selected terminal and click **Run**. You can run a draft without saving. Watch the terminal for transmitted commands, replies and the exit status.

## Line endings and automation

By default, `sendln` and a final CR in text follow the terminal’s line ending. On a CRLF session, a macro now sends the same terminator as a manual query. Select **Use script line endings** for exact bytes. Explicit LF, CRLF and `sendbinary` are preserved either way.

Use Quick Files, `comport-zone run`, `files run` or REPL `/run` to repeat a check. Add `--ttl-raw-eol` to preserve script bytes for one run. See the [macro guide](https://github.com/shuky-shukrun/ComPort-Zone/blob/v1.1.0/docs/TERA_TERM.md) for examples and limitations.

## Workspace fix

Joining split panes now cancels pending updates to the closed pane's tab buttons.

## Downloads and upgrading

Choose the [Windows installer](https://github.com/shuky-shukrun/ComPort-Zone/releases/download/v1.1.0/ComPort_Zone-1.1.0-win64-setup.exe) or extract the entire [portable ZIP](https://github.com/shuky-shukrun/ComPort-Zone/releases/download/v1.1.0/ComPort_Zone-1.1.0-win64.zip). Existing CPZ scripts, settings and saved commands carry over. USBTMC still uses CPZ scripts and requires NI-VISA.

Run only trusted macros. They can access files and launch programs with your Windows permissions.

## Validation

All 1,675 tests passed. They cover native macro execution, simulated serial devices, TCP and UDP loopback, and the bundled runtime. The [illustrated manual](https://github.com/shuky-shukrun/ComPort-Zone/blob/v1.1.0/docs/USER_MANUAL.md) and narrated walkthrough include a Tera Term example you can try without hardware. Jump to **06:50** in the video to follow along.

# ComPort Zone v1.0.0 Release Notes

Release date: 2026-12-27

🎉 **ComPort Zone 1.0.0 is officially here!** From the first command sent over a COM port to a whole bench of instruments running repeatable checks, we have come a long way together. Thank you to everyone who tested real hardware, reported bugs, shared ideas, and contributed code.

## Highlights

- **Connect a USB instrument.** Choose **USBTMC** in Connection Settings, click **Find USBTMC instruments**, and select your device by serial number. If it supports SCPI, send `*IDN?` to check the model before running a script.
- **Bring your existing workflow to USB.** Use saved commands, command files, and Control Panels. SCPI queries read a complete reply. Enable **Read after every write** if your instrument also answers ordinary commands.
- **See when a device goes away.** If an idle instrument disappears from Windows or VISA discovery, the tab normally shows **Closed** within about a second. The check sends no commands. If the device keeps its USB interface visible when switching modes, the change may only become apparent on the next transfer.
- **Follow along at your own pace.** The updated illustrated [user manual](https://github.com/shuky-shukrun/ComPort-Zone/blob/v1.0.0/docs/USER_MANUAL.md) and narrated walkthrough cover USB discovery, an identity query, and switching to a TCP session. The 14-minute video includes English captions, chapters, and a transcript. Jump to **00:36** for USBTMC or **01:31** to follow along with the local TCP demo.

## Downloads and setup

Choose the [Windows installer](https://github.com/shuky-shukrun/ComPort-Zone/releases/download/v1.0.0/ComPort_Zone-1.0.0-win64-setup.exe) or the [portable ZIP](https://github.com/shuky-shukrun/ComPort-Zone/releases/download/v1.0.0/ComPort_Zone-1.0.0-win64.zip). Both include Python and PyVISA.

For USBTMC, install [NI-VISA](https://www.ni.com/en/support/downloads/drivers/download.ni-visa.html) separately. Check that the instrument appears in NI MAX or run `comport-zone ports list --usbtmc`. Serial, TCP, and UDP connections work without NI-VISA.

## Upgrading

Existing settings, Quick Commands, Quick Files, Control Panels, and scripts carry over. If you might roll back, export your settings before saving a USBTMC default or tab. Older versions cannot open settings that include those connections.

## Validation

All 1,599 automated tests passed. They cover USB discovery, command and reply handling, disconnects while idle, and saved connections. The walkthrough uses a simulated USB instrument and a local TCP and UDP demo so you can explore the examples without a bench setup.

---

# ComPort Zone v0.9.0 Release Notes

Release date: 2026-11-02

Add operator checkpoints and numeric variable actions to your device scripts, and keep long device responses responsive even after a large terminal history has been saved and restored.

**Many thanks to George Hanna ([@georgehanna1993](https://github.com/georgehanna1993)) for contributing the new scripting update: operator checkpoints and numeric runtime-variable actions. These additions extend the command-file scripting capabilities he generously contributed in v0.8.0.**

## Highlights

- **Pause a script for a bench check.** `PAUSE [message]` displays an operator checkpoint before the next step. In the desktop app, press Return, Enter, or Space, or click **Continue**; you can also stop the script from the checkpoint. Interactive CLI runs wait for Enter. Messages can include parameters and runtime variables.
- **Step numeric values through a sequence.** `NAME:INCREMENT [amount]` and `NAME:DECREMENT [amount]` update an existing numeric runtime variable without sending anything to the device. The amount defaults to `1` and can use parameters or runtime variables, making sweeps and counters easier to write.
- **Use the same script in the desktop app and CLI.** The editor highlights, completes, and validates the new commands. The [command-file guide](https://github.com/shuky-shukrun/ComPort-Zone/blob/v0.9.0/docs/COMMAND_FILES.md) and [bundled scripting example](https://github.com/shuky-shukrun/ComPort-Zone/blob/v0.9.0/src/ComPort_Zone/assets/example-scripting.cpz) include the new syntax.
- **Read long replies without growing delays.** Text and Hex receive rendering stays responsive as terminal scrollback grows, including history restored after restarting the app. Your command draft and caret stay in place while output arrives; events, timestamps, ordering, and session logs keep their original detail.

## Fixed

- Unicode output, including emoji, no longer shifts the command draft or causes prompt text to appear in saved terminal history.

## Upgrading

Settings, Quick Commands, Quick Files, saved Control Panels, and existing command-file scripts are preserved; no migration or clearing of terminal history is needed. All scripting capabilities from v0.8.0 remain available. Scripts using `PAUSE` or numeric variable actions require v0.9.0 or later. With `--non-interactive`, reaching `PAUSE` stops the run with interrupted exit code `130` instead of waiting for input. To send a literal device command that matches a scripting keyword, prefix it with `SEND`.

## Downloads

Choose `ComPort_Zone-0.9.0-win64-setup.exe` for installation, or `ComPort_Zone-0.9.0-win64.zip` for portable use. Both run on Windows without installing Python.

## Validation

All 1,542 automated tests passed. Regression checks cover operator checkpoints, numeric variable actions, restored terminal history, Text and Hex rendering, Unicode output, multiline drafts and caret positions at the scrollback limit, and preservation of event ordering and logging. Windows packaging checks that the bundled Qt libraries load before creating the installer.

---

# ComPort Zone v0.8.1 Release Notes

Release date: 2026-10-18

This patch restores visible numeric setpoint controls in Control Panels and improves Windows application startup.

**Many thanks to George Hanna ([@georgehanna1993](https://github.com/georgehanna1993)) for his generous code donation of the command-file scripting features introduced in v0.8.0 and his work on their reliability. These capabilities remain part of v0.8.1 and bring more capable device automation to the whole ComPort Zone community!**

## Fixed

- **Numeric setpoints are visible again.** Control Panel setpoint fields no longer appear empty or shift their numbers out of view when using Qt 6.12. The fix applies across all themes and keeps the input usable as the window is resized and the panel is armed or updated by readbacks.
- **More reliable Windows startup.** Windows packages avoid a conflicting dependency that could cause a `QtCore` DLL-load error at launch. Builds now check that the packaged Qt libraries load before creating the installer.

## Upgrading

Settings, Quick Commands, Quick Files, saved Control Panels, and command-file scripts are preserved; no migration is needed. All command-file scripting improvements from v0.8.0 remain available.

## Downloads

Choose `ComPort_Zone-0.8.1-win64-setup.exe` for installation, or `ComPort_Zone-0.8.1-win64.zip` for portable use. Both run on Windows without installing Python.

## Validation

All 1,516 automated tests passed in Windows CI on Python 3.12 with Qt 6.12. The numeric setpoint regression check covers all seven themes and window resizing. The packaged Qt dependency check rejects the earlier incompatible package and passes the rebuilt package.

---

# ComPort Zone v0.8.0 Release Notes

Release date: 2026-10-18

Turn repeated bench checks into scripts that repeat commands, read device replies, and decide what to do next, in the desktop app or the CLI.

**Many thanks to George Hanna ([@georgehanna1993](https://github.com/georgehanna1993)) for his generous code donation of the new scripting features and his work on their reliability. Your contribution brings much more capable device automation to the whole ComPort Zone community!**

## Highlights

- **Repeat a sequence or wait for a device state.** Use nested `LOOP` blocks, `LOOP FOREVER`, and `BREAK` instead of copying commands over and over.
- **Make decisions from replies.** `CAPTURE` extracts a value from received text; `IF` / `ELSE` compares numbers or text and runs the matching branch.
- **Reuse values and explain progress.** `SET` and `$NAME` variables hold values for one run. `LOG` adds readable progress messages, with distinct `MSG` styling in the desktop terminal and support in CLI logs.
- **Learn with a working example.** The new [command-file guide](https://github.com/shuky-shukrun/ComPort-Zone/blob/v0.8.0/docs/COMMAND_FILES.md) explains every command and includes a [scripting example](https://github.com/shuky-shukrun/ComPort-Zone/blob/v0.8.0/src/ComPort_Zone/assets/example-scripting.cpz) you can try against a local TCP echo server without COM hardware. Fresh installations include it in the Files drawer.

## Reliable runs

Pause and Stop apply to loops and script-only steps as well as device traffic. After a disconnect, reconnect and choose Resume to continue. An `IF` using an undefined variable stops before either branch runs. CLI response timeouts remain visible and are counted even when you choose to continue.

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels are preserved; no migration is needed. Existing `SEND`, `WAIT`, `HEX`, `EXPECT`, parameters, and `@@` settings remain available. New scripting commands require v0.8.0 or later. If a bare device command begins with `LOOP`, `IF`, `SET`, `LOG`, or another scripting keyword, prefix it with `SEND` so it is sent to the device. On an existing installation, open the bundled `ComPort_Zone/assets/example-scripting.cpz` file manually or download it from the example link above.

## Downloads

Choose `ComPort_Zone-0.8.0-win64-setup.exe` for installation, or `ComPort_Zone-0.8.0-win64.zip` for portable use. Both run on Windows without installing Python.

## Validation

All 1,515 automated tests passed. The bundled example was also checked through the real CLI against the local TCP echo server, including both reply branches, and the update popup was checked for the contributor credit.

---

# ComPort Zone v0.7.0 Release Notes

Release date: 2026-08-13

ComPort Zone v0.7.0 adds a UDP transport alongside serial and TCP, shows what's actually in an update before you install it, and can download and launch that update for you.

## Highlights

- **UDP transport, in the app and the CLI** — connect a terminal tab to a UDP device from Connection Settings, or via the CLI's new `--udp-host`/`--udp-port`/`--udp-timeout` flags. A reply is treated as one whole datagram, so devices that answer without a CR/LF terminator work with no configuration. There's no auto-reconnect (there's no link to lose) and sending to a port with no listener doesn't tear the session down. `resources/udp_echo_server.py` ships as a local target to test against.
- **Update dialog shows real release notes** — when a new version is available, the dialog now displays what's actually in it (accumulated across every skipped version if you're behind), pulled from GitHub Releases with unsafe HTML stripped before display.
- **One-click download and install** — the update dialog's "Download and Install" button now streams the installer and launches it, instead of only linking to the release page.
- **Choose your install folder** — the installer's destination-directory page is enabled, so you're no longer locked to the default per-user location.
- The raw TCP connection type is now labelled "TCP" instead of "LAN" throughout the app, now that UDP sits alongside it as a second LAN transport.

## Compatibility

- Settings schema is now version 9. Only a settings file that actually uses a UDP endpoint declares the new floor — serial- and TCP-only files stay readable by older builds. A file that does use UDP will be refused by builds older than this one.
- The TCP relabeling is cosmetic only: the persisted transport kind is still `lan`, so existing settings files load untouched.

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.6.1 Release Notes

Release date: 2026-08-12

This is a hotfix release. v0.6.0's burst RX-read coalescing (merging consecutive small reads into a single render pass to speed up long messages) caused problems in practice and has been reverted; RX events render one at a time again, matching v0.5.2 and earlier behavior. Everything else from v0.6.0 — `@@settings` command-file directives and the CLI's raw TCP endpoint support — is unaffected.

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.6.0 Release Notes

Release date: 2026-08-11

ComPort Zone v0.6.0 adds persistent `@@settings` directives to command files, brings the CLI up to parity with the GUI for raw TCP endpoints, and makes large device messages render instantly.

## Highlights

- **`@@settings` directives in command files** — `@@wait`, `@@expect-timeout`, `@@on-error`, and `@@send-mode` set execution properties that persist from that line to the end of the run, with editor highlighting, completion, and validation.
- **CLI: raw TCP endpoints** — `send`, `hex`, `listen`, `run`, `repl`, quick send, and `files run` now accept `--host`/`--tcp-port`/`--tcp-timeout` alongside the existing serial `--port`, matching what the GUI already supports.
- **Large messages render instantly** — a burst of small reads from the port used to trigger a render pass per read; they're now coalesced into one, over 1000x faster in the worst case.
- Fixes a startup hang when a restored command-file tab pointed at a deleted file, and the Control Panel binding chip now shows the terminal's name instead of just its port.

## Command Files

- **`@@` settings directives** — `@@wait <ms>` delays before every following command; `@@expect-timeout <ms>` sets the timeout for following `EXPECT` steps; `@@on-error stop|continue` controls whether a failed step aborts the run or just logs a warning; `@@send-mode text|hex` switches following bare/`SEND` lines between text and raw hex. Each setting persists until changed again or the run ends, and applies in both the GUI runner and the CLI. Unknown or malformed `@@` lines are caught by the editor's lint and by `comport-zone files validate`. See `example-settings.cpz` for a worked example.

## CLI

- **Raw TCP endpoints** — every connect-using command now takes `--host`/`--tcp-port`/`--tcp-timeout` as an alternative to `--port`, and the REPL gains matching `/set` shortcuts and `/show endpoint`. JSON `rx`/`status` output records which transport was used. See [`docs/CLI_REFERENCE.md`](docs/CLI_REFERENCE.md) and the bundled `resources/tcp_echo_server.py` for a local target to try it against.

## Performance

- **Burst RX reads coalesce into one render pass** — a long device message that arrives as many small reads no longer re-renders the terminal per read; consecutive reads from the same source are merged before rendering, so a message that used to take ~2.3 seconds to appear now renders in ~1.5 ms. Ordering across sources (TX echoes, status lines, control-panel traffic) is unchanged.

## Fixed

- **App stuck on the logo at launch when a restored command file was deleted** — a command-file tab pointing at a file that was deleted, moved, or on an unmounted drive used to raise an invisible modal dialog during startup, hanging the app on the splash screen. The tab now restores with an empty buffer and reports the problem in its status line instead.
- **Control Panel binding chip shows the terminal's name** — a bound panel's chip now reads `Polling My Tab (COM10)` instead of just `COM10`, matching the bind menu, and updates immediately when the terminal is renamed.

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.5.2 Release Notes

Release date: 2026-06-23

ComPort Zone v0.5.2 rounds out the Control Panel with group tile editing and readability polish, adds Explorer file integration, and improves connection reliability and the update check.

## Highlights

- **Multi-tile editing** on the Control Panel: marquee- or Ctrl-click a group of tiles, then move, resize, copy/cut/paste, duplicate, or delete them together — with full keyboard shortcuts.
- **Open `.cpz` command files from Explorer** (they open in your running instance, not a second copy), and drag files onto the workspace or the Files list.
- Control Panel tiles now **scale their readings, LED lamps, and labels to the tile size**, so values stay glanceable and never clip.
- More reliable shared connections, and an update check that no longer hits GitHub's rate limit.

## Control Panel

- **Group editing** — select multiple tiles by Ctrl-click or by dragging a marquee box, then drag the group as one block, apply a size to all of them, or copy / cut / paste / duplicate / delete the selection. Keyboard shortcuts work when the grid is focused: Ctrl+C/X/V, Delete, Ctrl+A, Ctrl+D, and Esc.
- **Sort & reorder the library** — the Control Panels rail and the Favorites list gain a sort button (Custom order / Name) and drag-to-reorder, matching the Files panel.
- **Readable tiles at any size** — value readings auto-fit (big and bold in a large tile, shrunk to fit a long identity string), and LED lamps and status-bit labels scale with the tile instead of staying tiny.
- **Resume during a command-file run** — when a command file runs on the panel's connection, polling pauses and a banner offers one-click **Resume polling** for that run.

## Files

- **Explorer integration** — double-click a `.cpz` command file and it opens as a tab in your running ComPort Zone (re-opening a file focuses its existing tab). Drag command files onto the tab area to open them, or onto the Files list to save them as Quick Files.

## Fixed

- **Crash when splitting a pane that holds a live Control Panel** — moving a panel between split panes (Split Right/Down, drag, or Join) could crash while the widget was briefly reparented; updates are now suppressed for the duration of the move.
- **Update check no longer fails with "rate limit exceeded"** — it reads the releases feed instead of the rate-limited API, so checks work every time, and a failed check shows a clear message instead of a raw HTTP error.
- **More reliable shared connections** — when the terminal, a running command file, and Control Panel polling share one connection, every reply now goes to the requester that asked for it (the I/O layer was reworked to prevent misrouted replies under concurrency).

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.5.1 Release Notes

Release date: 2026-06-10

ComPort Zone v0.5.1 is a hot-fix for a launch crash in the packaged (installer) build of v0.5.0.

## Fixed

- **Crash on launch in the packaged build** — v0.5.0 installed from the Windows installer could fail to start with `RuntimeError: sys.stderr is None`. The UI-freeze watchdog enabled `faulthandler` against `sys.stderr`, which a windowed (no-console) build doesn't have, so it raised before the window appeared. The watchdog now writes to its own dump file and can never block startup. (Running from source has a console, so this only affected the packaged app.)

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.5.0 Release Notes

Release date: 2026-06-10

ComPort Zone v0.5.0 introduces the **Control Panel** — a live operator console for your bench. Alongside the terminal and the command-file editor, you can now build a grid of tiles that poll your device in the background and let you drive it: monitor values and status, push setpoints and toggles behind a master-arm safety gate, chart trends, log to CSV, and get alerted when something goes out of range.

## Highlights

- **Control Panel** — a new workspace tab type: a grid of polling and control tiles bound to a connection.
- Monitor with value, LED, bits/register, and computed tiles; drive with button, toggle, setpoint, and enum tiles — all behind a **Master Arm** safety gate.
- In-tile sparklines and a full chart page for numeric tiles; FAIL/ERROR alerts with a bell, badge, taskbar flash, and optional sound; optional CSV value logging.
- Arrange tiles on a drag-and-drop grid, keep named panels in a library, star favorites, import/export as JSON; a favorited **Example Control Panel** is seeded on first run.

## The Control Panel

Open one from **File ▸ New Control Panel**, **Tools ▸ Control Panels…** (Ctrl+Shift+D), the command palette, the tab strip, or the drawer's Control Panels page. A panel binds to an open terminal tab and shares its connection — with per-entry overrides, one panel can drive multiple devices at once. Poll traffic stays out of the terminal transcript, and polling pauses and resumes automatically as the connection drops and returns.

- **Monitoring tiles** — *value* (parsed reading with color rules → OK/WARN/FAIL/stale/error), *LED* (GO/NO-GO with a caption override), *bits / register* (labelled status & fault bits), and *derived* (computed from other tiles, e.g. `{Volts} * {Amps}`).
- **Control tiles** — *button*/*toggle* sends, a numeric *setpoint* with a `{value}` command template, and *enum* dropdowns. Writing tiles mirror a live readback and warn when the device's value differs from what was commanded.
- **Master Arm** — panels boot disarmed; writing tiles won't send until you Arm the panel, Esc disarms instantly, and unbinding or disconnecting force-disarms. A panel can auto-arm on connect, or stay in a monitor-only View-only mode.
- **Trends, alerts, logging** — in-tile sparklines and a chart page (span presets + hover crosshair); bell/badge/taskbar/sound alerts on FAIL/ERROR; optional CSV logging of every value and control send.
- **Layout & library** — long-press to edit, drag to move and resize, configurable grid, copy/paste tiles across panels, duplicate panels, static text & divider tiles, live-save, favorites, JSON import/export, and workspace restore.

## Fixed

- **Crash (access violation) on launch or when connecting** — the automatic update check no longer uses Qt's OpenSSL network path (a version mismatch could fault natively, often surfacing as crashes during unrelated repaints right after a connect); it now runs on a background thread through Python's own `urllib`/SSL stack.
- Hardened serial-port close against a shutdown hang, plus a UI-freeze watchdog.

## Upgrading

Settings, Quick Commands, Quick Files, and saved Control Panels under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required. Older builds stay forward-compatible with settings files that don't use Control Panel tiles.

---

# ComPort Zone v0.4.2 Release Notes

Release date: 2026-06-10

ComPort Zone v0.4.2 polishes the desktop workbench: a reorganized menu bar, live theme and font previews, line-wise editing, smarter auto-reconnect, clearer disconnected-state cues, and a batch of editor and UI fixes — including the Line spacing preference now applying to the command-file editor.

## Highlights

- The top menu bar is reorganized into seven task-focused menus.
- Hover a theme in the Theme menu to preview it live across the whole app before choosing.
- Cut, copy, and paste whole lines in the terminal and editor with nothing selected (Ctrl+X / Ctrl+C / Ctrl+V).
- Auto-reconnect retries on a steady interval and shows a single calm prompt spinner instead of dot-spam.
- Edit or remove any Saved Command, File, or Favorite inline (pencil / ✕) or from a right-click menu.

## What's New

- **Task-focused menus** — the menu bar is grouped into seven menus so common actions are quicker to reach.
- **Live theme preview** — hovering a theme in the Theme menu applies it instantly across the app; move away to revert, click to keep.
- **Line-wise clipboard** — with nothing selected, Ctrl+X / Ctrl+C / Ctrl+V operate on the current line in both the terminal and the command-file editor.
- **Inline side-bar actions** — every Saved Commands, Files, and Favorites row gains inline edit (pencil) and remove (✕) glyphs, plus a right-click menu with send/run, favorite toggle, edit, and remove.
- **Split downward** — dragging a tab toward the bottom of a pane now splits the workspace down; dragging to the side still splits right.

## Changed

- Auto-reconnect is interval-driven and shows a single prompt spinner instead of a stream of dots.
- Disconnected state is clearer: the editor Run button is disabled when no terminal is connected, and a disconnected port's prompt, tab name, and input are dimmed.
- Adding a quick file opens the file explorer first, then a pre-filled editor dialog.
- Favorites controls spell out their scope (✕ deletes everywhere; the star only drops from Favorites), and edits or removals reflect across Saved and Favorites immediately.

## Fixed

- The **Line spacing** preference now applies to the command-file editor, not just the terminal — the editor re-renders at the configured spacing, with the line-number gutter staying aligned.
- Undo and redo work correctly in the terminal and command-file editor.
- The Preferences live font preview is restored, the spin-box steppers work again, and combo-box dropdown rows show their highlight.
- Editing a favorited command or file no longer unfavorites it.

## Upgrading

Settings, Quick Commands, and Quick Files under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

---

# ComPort Zone v0.4.1 Release Notes

Release date: 2026-06-07

ComPort Zone v0.4.1 is a hot-fix release that restores send responsiveness for users with large Quick Command libraries.

## Highlights

- Sending a command is fast again regardless of how many Quick Commands are saved.

## Fixed

- Pressing Enter to send a command rebuilt the entire side bar — every saved-command, favorites, and file row — on each send, even though only the history list changes. With hundreds of saved commands that full rebuild dominated send latency (a regression introduced after v0.3.2). Sending now refreshes only the history list, so send time no longer scales with the size of your Quick Command library.

## Upgrading

Settings, Quick Commands, and Quick Files under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.4.0 Release Notes

Release date: 2026-06-07

ComPort Zone v0.4.0 is a major redesign of the desktop app into a modern, VS Code-style workbench. The window chrome is now a single unified title row, the left drawer has become an activity bar with four curated views (Favorites, Saved Commands, Files, and History), the terminal and command-file editor have been reworked, and split panes are now properly resizable. The release also ships a rewritten README with new screenshots and GIFs.

## Highlights

- A unified, VS Code-style title row (menu, command search, and window controls) on a frameless custom title bar, with a design-token system and theme-aware icons.
- Favorites: star individual Quick Commands and Quick Files, surfaced in a dedicated drawer view alongside Saved Commands, Files, and History.
- A structured terminal with a tab-name prompt leader, inline autocomplete ghost text, a timestamp toggle, and configurable line spacing.
- A redesigned command-file editor with a shared find/replace overlay, a richer completion popup, and inline saved-command descriptions.
- Resizable split panes with per-pane minimum widths, plus fixes for several split-screen bugs.
- A rewritten README with fresh screenshots and GIFs captured from the new UI.

## What's New

### Modern UI shell

- Merged the menu bar, command search, and window controls into a single VS Code-style title row on a frameless custom title bar.
- Added a design-token system and theme-aware Tabler icons, with polish across the app.

### Favorites and the activity-bar drawer

- Reworked Quick Access into a Favorites model: star individual commands and files.
- The drawer now offers four curated views — Favorites, Saved Commands (grouped, text or hex), Files, and History (re-send, star, or promote to a saved command) — in a collapsible, resizable, scrollable layout.
- Seeded default example commands and command files for first run.

### Terminal and editor

- Added a tab-name terminal prompt leader and inline autocomplete ghost text.
- Unified editor and terminal autocomplete so Tab accepts a completion and Enter never does.
- Added a shared find/replace overlay, a redesigned completion popup with descriptions, and inline display of the current line's saved-command description.
- Added a terminal timestamp toggle and configurable line spacing, and improved line wrapping.

### Split workspace

- Made split panes resizable with a per-pane minimum-width cap.
- Fixed new tabs landing in the wrong pane, the tab context menu targeting the wrong tab, and the split status line and active-tab indicator.

### Responsive chrome and docs

- Crowded tab strips collapse into a `⋯` overflow menu, and command bars collapse to a single primary button when the window is very narrow.
- The embedded editor's Run button no longer clips in a narrow pane, and the active tab's terminal or editor is focused on launch.
- Rewrote the README around the features users care about, with new screenshots and GIFs.

## Upgrading

Settings, Quick Commands, and Quick Files under `%LOCALAPPDATA%\ComPortZone` are preserved across the upgrade; no action is required.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.3.2 Release Notes

Release date: 2026-05-26

ComPort Zone v0.3.2 focuses on command-file control during live terminal work and split-workspace polish. Terminal tabs now expose Run, Pause, Resume, Stop, and file-run status controls directly in the command bar. If a serial port or LAN endpoint disconnects during a command-file run, the run pauses and waits for an explicit Resume after reconnection, so long bring-up scripts do not silently continue at the wrong moment.

## Highlights

- Terminal tabs now include command-file Run, Pause, Resume, Stop, and status controls.
- Disconnects pause active command-file runs; reconnecting no longer resumes the file automatically.
- The app now rejects a second command-file run while one is already active in the same terminal.
- Split workspaces show clearer active-pane and active-tab styling, plus a drop preview while moving tabs.
- Quick Commands and Quick Files now dispatch according to the active tab: insert/open in command-file editors and send/run in terminal tabs.
- Shared font controls now live in the status bar, while terminal connection controls stay with the active terminal surface.

## What's New

### Command-File Run Control

- Added per-terminal controls to run a command file from the bottom command bar.
- Added Pause, Resume, Stop, and file-run state feedback for command-file execution.
- Kept command-file pause/resume separate from RX-output pause/resume so users can pause a script without confusing it with paused terminal display output.
- When a connection drops during `WAIT` or `EXPECT`, the command-file run pauses and preserves its remaining wait or timeout until the user resumes.
- Reconnect now reports that the run is waiting for Resume instead of continuing automatically.

### Split Workspace Polish

- Added active-pane and active-tab visual styling so the current terminal or editor is easier to identify in split layouts.
- Added a drag-and-drop preview while moving a tab into another pane or splitting right.
- Reduced duplicated drawer chrome by keeping the shared quick drawer on one split pane.
- Quick drawer primary actions now follow the active tab type: Quick Commands insert into editors and send from terminals; Quick Files open in editors and run from terminals.

## Validation

The release added or expanded regression coverage for:

- Command-file pause, resume, stop, connection-loss pause behavior, busy-run rejection, and status snapshots.
- `WAIT` and `EXPECT` timing while a command-file run is paused.
- Terminal command-bar controls, reconnect behavior, and quick drawer dispatch from terminal and editor tabs.
- Split-workspace active pane styling, drop preview behavior, drawer visibility, and active-tab chrome.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.3.1 Release Notes

Release date: 2026-05-25

ComPort Zone v0.3.1 adds a practical headless automation surface and a split workspace for heavier bring-up sessions. The desktop app can now keep terminal and command-file tabs side by side or stacked, while the new `comport-zone` CLI covers serial sends, listening, command-file runs, quick libraries, settings, history, update checks, and an interactive REPL. This release also moves more behavior into GUI-free core modules and adds a release skill for future version updates.

## Highlights

- Workspace tabs can be split right or down, dragged between panes, joined back into one pane, and restored from saved layout state.
- The new `comport-zone` CLI supports version, ports, send, hex, listen, run, validate, quick, files, settings, history, update, and repl commands.
- CLI commands share GUI settings, support JSON output where useful, and expose stable exit codes for scripts and CI jobs.
- Core serial, settings, command-file, quick-action, and version-check behavior now has a PySide-free path for CLI reuse.
- A repo-local `comport-zone-version-update` skill documents the release workflow, annotated tag requirements, and GitHub Release verification.

## What's New

### Split Workspace

- Added a two-pane workspace that can split the active terminal or command-file tab to the right or down.
- Added tab movement between panes, including drag-based movement, and a Join Tabs action to merge split panes back together.
- Persisted pane orientation, active pane, pane contents, and splitter sizes in app settings schema v4.
- Kept flat terminal/editor tab fallbacks so workspace restore remains resilient.

### Command-Line Workflows

- Added CLI dispatch through `comport-zone` and `python -m ComPort_Zone`; no arguments still launch the GUI.
- Added serial commands for port listing, port inspection, one-shot text sends, hex sends, RX listening, and interactive REPL sessions.
- Added command-file validation and execution from the CLI, including parameters, EXPECT handling, logging, and non-interactive mode.
- Added Quick Command and Quick File management from the CLI, including list/send/run/add/edit/remove/import/export flows.
- Added app-settings show/get/set/export/import, command-history list/clear, and GitHub update-check commands.
- Added global `--json`, `--no-color`, `--quiet`, `--verbose`, and `--config` options plus shared serial connection flags.

### Release Automation And Documentation

- Added the `comport-zone-version-update` skill to keep version bumps, release notes, annotated tags, pushes, and GitHub Release body verification consistent.
- Updated README documentation for the CLI reference, release tagging process, split workspace feature, and settings schema v4.

## Validation

The release added or expanded regression coverage for:

- CLI dispatch, global options, output formatting, exit codes, config resolution, send/hex/listen/run/validate, quick/files/settings/history/update commands, and REPL dispatcher behavior.
- Split workspace pane creation, split right/down behavior, tab movement, drag activation, join behavior, empty-pane cleanup, and restored layout configuration.
- GUI-free core imports, atomic locked settings I/O, command-file runner behavior, library lookup, storage concurrency, transport seams, and edge cases across the CLI stack.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.3.0 Release Notes

Release date: 2026-05-13

ComPort Zone v0.3.0 expands the terminal beyond local COM ports with raw TCP LAN connections. Serial and LAN sessions now share the same terminal workspace, command-file targets, status/footer behavior, settings capture/restore, and transport adapter layer. This release also fixes terminal autocomplete handling so Enter sends the draft while Tab accepts a highlighted completion.

## Highlights

- Terminal tabs can now connect to raw TCP LAN endpoints by host and port.
- Connection Settings now switches between Serial and LAN profiles, including LAN host, port, line ending, timeout, and auto-reconnect fields.
- Terminal sends, Quick Commands, command-file runs, logging, pause buffering, receive display modes, and auto-reconnect now run through a shared transport adapter contract.
- App settings and restored workspace tabs now persist generic transport profiles, with schema v3 required when LAN data is present.
- Restored LAN tabs can reconnect to saved endpoints on launch, and duplicated tabs/command-file run targets preserve LAN endpoint details.
- Pressing Enter with the autocomplete popup visible now sends the current draft; Tab and Shift+Tab still accept the highlighted completion.

## What's New

### LAN Connections

- Added a raw TCP LAN client with host/port connect, text and hex send paths, RX raw-byte preservation, remote-close detection, and reconnect status events.
- Added LAN connection profiles with host, port, line ending, timeout, and auto-reconnect settings.
- Connection Settings now includes a Serial/LAN selector and a dedicated LAN settings page.
- LAN tabs use endpoint-aware titles, status text, tooltips, and Set Endpoint/Connect actions.
- LAN endpoints are entered manually; Refresh Ports now reports that LAN endpoint discovery is not available.

### Shared Transport Workflow

- Serial and LAN adapters now expose the same connect, disconnect, send, event, and subscription contract.
- The terminal controller, batch runner, quick command execution, event draining, logging, and pause buffering now use the shared transport adapter.
- Command-file target menus can target connected LAN tabs, and target labels no longer assume COM ports.
- Command palette tab entries and workspace status text now use connection endpoints instead of serial-only port text.

### Settings And Restore

- Settings schema now supports generic `transport.kind` and `transport.profile` payloads for both defaults and restored terminal tabs.
- Serial-only payloads remain minimum-compatible with schema v2; LAN payloads mark schema v3 as the minimum compatible version.
- Workspace capture, restore, app-settings import/export, and duplicated terminal tabs preserve LAN profiles.
- Restored connected LAN tabs auto-connect to saved hosts and ports because there is no LAN endpoint discovery step.

### Terminal Input

- Enter no longer accepts a visible autocomplete suggestion in the integrated terminal prompt; it hides the popup and submits the draft.
- Tab and Shift+Tab continue to accept the visible completion without sending the command.

## Validation

The release added or expanded regression coverage for:

- LAN connect/send/disconnect, RX raw-byte preservation, remote-close handling, failed-connect reconnect loops, and reconnect cancellation.
- Serial and LAN transport adapter contracts, including profile kind validation and event subscriptions.
- LAN settings serialization, schema v3 compatibility rules, restored LAN terminal tabs, workspace capture/restore, and app-settings import/export.
- LAN connection dialog fields, restored LAN auto-connect, duplicated LAN tabs, command-file LAN targets, command palette endpoint text, and workspace status labels.
- Integrated terminal autocomplete behavior for Enter versus Tab/Shift+Tab.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.7 Release Notes

Release date: 2026-05-11

ComPort Zone v0.2.7 reorganizes the Windows release package around a faster one-folder PyInstaller bundle and an Inno Setup installer. It also adds settings compatibility metadata so local settings can survive compatible upgrades and downgrades more predictably.

## Highlights

- Windows releases now use a PyInstaller one-folder bundle plus an installer for faster startup and cleaner upgrades/downgrades.
- The release workflow now produces both a portable zip and an Inno Setup installer.
- Installs are per-user under `%LOCALAPPDATA%\ComPortZone`, with the frozen app isolated in the `app` folder.
- Upgrades and downgrades replace the installed app bundle while preserving `settings.json`, `settings.json.bak`, the uninstaller, and user data.
- Settings now declare minimum-compatible schema metadata so compatible future payloads can load safely and incompatible ones fall back to backups/defaults.

## What's New

### Windows Packaging

- PyInstaller now builds a one-folder app bundle instead of a one-file executable.
- The build script can create a portable zip and an Inno Setup installer; use `-SkipInstaller` to build only the portable zip.
- The installer creates Start Menu and desktop shortcuts for the per-user install.
- The installed app internals live under `%LOCALAPPDATA%\ComPortZone\app`.
- The portable publish folder keeps the PyInstaller bundle under `app`.

### Settings Compatibility

- App settings JSON now includes `minimum_compatible_schema_version`.
- Compatible upgrades and downgrades keep local settings, Quick Commands, and Quick Files because they live outside the installed app bundle.
- Older builds treat payloads with a newer minimum-compatible schema as unsupported and try `settings.json.bak` before falling back to defaults.

### Documentation And Release Workflow

- README build/release instructions now describe the one-folder zip, installer output, install layout, and `-SkipInstaller`.
- Architecture and design docs now describe minimum-compatible schema checks.
- The GitHub release workflow uploads both release artifacts.

## Validation

The release added or expanded coverage for:

- Settings compatibility metadata, compatible future-schema loading, and incompatible future-schema backup fallback.
- Release packaging script and workflow changes for portable zip and installer output.
- Documentation updates for the installer layout, portable bundle layout, and settings compatibility behavior.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.6 Release Notes

Release date: 2026-05-11

ComPort Zone v0.2.6 adds built-in update discovery and tightens several workspace polish issues from the v0.2.5 terminal-input release. It helps users find newer GitHub releases from inside the app while improving tab layout, active-tab status behavior, and terminal color stability.

## Highlights

- New Help menu actions can check GitHub for the latest ComPort Zone release.
- Update checks can run automatically on launch and are persisted in app settings.
- The About dialog now includes a clickable project repository link.
- The new-tab button no longer overlaps tab close buttons after long titles or renames.
- Background tab connection events no longer replace the active tab's shared status bar.
- Terminal transcript colors are preserved when terminal font/theme formatting is reapplied.

## What's New

### Update Checks

- Added `Help > Check for Updates`.
- Added `Help > Check for Updates on Launch`, a checkable setting that persists with app settings.
- Added a command-palette entry for checking updates.
- Added a version-check service that reads GitHub's latest release metadata, normalizes `v`-prefixed tags, and compares dotted versions.
- Added an update dialog that shows whether a newer release is available, links to the release page, and lets users keep or change the startup-check preference.
- Automatic startup checks are quiet when no update is available or when the check fails; manual checks show a status message or warning.

### Help And Documentation

- The About dialog now shows the current version and a clickable repository URL.
- README documentation now includes UI preview screenshots and GIFs for the terminal workspace, command editor, quick drawer, and workspace tabs.
- Developer/assistant guidance was refreshed through `AGENTS.md`, Copilot instructions, and the Continue rules.

### Workspace Polish

- The custom new-tab button now reserves tab-bar space and repositions after tab insertion, removal, resize, icon changes, and title changes.
- Right-clicking the new-tab button opens the empty-tab context menu with New Tab and New Command File actions.
- Disconnected tabs now show the correct Closed/Connect status when the selected port is valid.
- Background restored tabs and background serial events no longer overwrite the active tab's footer or connection status controls.
- Terminal transcript colors for TX, RX, and errors survive terminal font setting changes and formatting refreshes.

## Validation

The release added or expanded regression coverage for:

- Version comparison, GitHub release payload parsing, update-result construction, update dialogs, Help menu entries, command-palette entries, startup checks, manual checks, and persisted update preferences.
- About dialog repository links.
- New-tab button positioning, context menu forwarding, and close-button spacing after long tab titles.
- Active-tab-only connection/status behavior for restored and background tabs.
- Terminal transcript color preservation after terminal font settings are reapplied.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.5 Release Notes

Release date: 2026-05-06

ComPort Zone v0.2.5 rolls up the terminal polish, settings hardening, and release-infrastructure work completed since the v0.2.3 release notes. The main user-facing change is a more terminal-native input experience, with follow-up fixes around restore, text/hex conversion, and packaging reliability.

## Highlights

- Terminal input now lives directly in the terminal surface behind a `TX> ` prompt, while previously committed output stays protected from normal typing.
- Restored connected tabs skip auto-connect cleanly when their saved COM port is not currently detected.
- Settings saves are more resilient: writes use a temporary file and the previous valid settings payload is kept as `settings.json.bak`.
- Terminal selection conversion and replacement actions now work correctly with the integrated terminal input.
- GitHub Actions now runs Windows CI and can build tagged Windows release artifacts.

## What's New

### Integrated Terminal Input

- Replaced the separate command-entry line with an integrated terminal draft prompt.
- Pressing Enter sends the current draft; Shift+Enter inserts a new line into the draft.
- Committed terminal transcript text is locked during normal editing, while the active draft remains editable.
- Sent commands are committed back into the transcript as TX output and the active draft clears after send.
- Autocomplete, command history, paste, copy, cut, Home, and selection behavior now operate inside the integrated terminal prompt.
- Terminal font zoom through Ctrl+mouse wheel now works from the terminal surface.

### Startup And Settings Resilience

- Restored tabs preserve terminal transcript text, command draft, and send mode with the integrated input model.
- Auto-connect for restored tabs now checks whether the saved port is present before connecting.
- Missing restored ports are reported in the terminal/status area instead of leaving the UI stuck during startup.
- Local settings saves now write atomically through a temporary file.
- The last valid settings file is retained as a `.bak` backup, and startup can fall back to it if the primary file is corrupt or has an invalid schema.

### Terminal Selection Tools

- Show Selection as Hex and Show Hex Selection as Text continue to work from the terminal context menu.
- Replace Selection with Hex and Replace Hex Selection with Text now update committed transcript selections without corrupting the active prompt or draft.
- Autocomplete insertions now keep the expected terminal draft coloring.

### Release Infrastructure

- Added a Windows CI workflow that installs the app, runs the unit suite, and checks installed dependencies.
- Added a release workflow that validates version tags, runs tests, builds the PyInstaller Windows zip, uploads the artifact, and publishes a GitHub Release for matching tags.
- Setup and build scripts use local temp/cache folders more consistently and avoid fragile pip/build-isolation paths in CI and local Windows builds.
- Added a `-NoPipUpgrade` setup option for CI environments that should use the provisioned pip version.

## Validation

The release added or expanded regression coverage for:

- Integrated terminal input editing, protected transcript behavior, multiline drafts, autocomplete coloring, and menu-driven text/hex replacement.
- App-session behavior for integrated sends, TX echo handling, font zoom, restored tabs, missing restored ports, and terminal selection conversion.
- Settings backup/fallback behavior and atomic save cleanup.
- CI/release workflow script paths and setup/build command options.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.3 Release Notes

Release date: 2026-05-05

ComPort Zone v0.2.3 is a focused polish and bug-fix release on top of the v0.2.2 modularization work.

## Highlights

- Terminal output right-click menus now include Clear Terminal, Line Wrap, and Show Timestamps.
- The left drawer behaves consistently across terminal tabs and embedded command-file editor tabs.
- RX hex display now streams byte chunks as one readable sequence instead of inserting an unwanted break after the first chunk.

## What's New

### Terminal Context Menu

- Added Clear Terminal to the terminal output context menu.
- Added checkable Line Wrap and Show Timestamps actions to the same context menu.
- Context-menu toggles stay synchronized with the matching main menu actions and persisted app settings.

### Shared Drawer State

- The drawer's collapsed/expanded state, selected Quick Commands or Quick Files page, and resized width are shared across terminal tabs and command-file editor tabs.
- Drawer state is persisted in app settings, including the selected drawer page.
- Command-file editor tabs use the same drawer sizing rules as terminal tabs when embedded in the workspace.

### Hex Receive Rendering

- RX hex output now keeps streamed chunks on the same line with a space between chunks.
- Text receive rendering and progress-dot rendering keep their existing streaming behavior.

## Validation

The release added regression coverage for:

- Terminal context-menu controls and setting synchronization.
- Shared drawer page and width propagation across tabs.
- Streamed RX hex byte spacing in the terminal view and controller.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.2 Release Notes

Release date: 2026-05-05

ComPort Zone v0.2.2 is a modularization and developer-workflow release. It keeps the existing user workflows intact while moving more of the application out of large UI classes and into focused modules with tests.

## Highlights

- `app.py` is now a thin startup module; `MainWindow` lives in `ui/main_window.py`.
- Terminal tab UI, terminal behavior, and terminal rendering/search are split into separate modules.
- Menus, tab context menus, command-palette workspace entries, workspace state/settings coordination, dialogs, and quick-action workflows now have focused owners.
- Developer documentation now describes the architecture, design, and small-change recipes.
- Setup, launch, and test scripts make fresh clones and day-to-day verification simpler.

## Architecture And Developer Workflow

- Added `docs/ARCHITECTURE.md`, `docs/DESIGN.md`, and `docs/LLM_CHANGE_GUIDE.md`.
- Added `.continue/rules/CONTINUE.md` with repository guidance for AI-assisted changes.
- Added `setup_dev.bat`, `launch_app.bat`, `run_tests.bat`, and PowerShell scripts under `scripts/`.
- Removed committed `.egg-info` metadata from source control.

## Modularization

- Moved `MainWindow` to `ui/main_window.py` while preserving compatibility re-exports from `ComPort_Zone.app`.
- Moved `TerminalSessionWidget` to `ui/terminal_tab.py`.
- Added `terminal_session_controller.py` for terminal send/run/event decisions.
- Added `terminal_view.py` for QTextEdit rendering and terminal search highlighting.
- Added or expanded focused owners for command registry, menu construction, tab context menus, tab workspace behavior, workspace status presentation, workspace state, workspace settings, app settings, quick-action workflows, dialogs, and command-file run-target coordination.

## User-Facing Polish

- Editor font controls now sit beside the editor Send controls.
- Command editor gutter, current-line, and search highlight colors now follow the active theme.
- Auto-reconnect feedback is less noisy and renders repeated attempts as compact progress.
- Running a command file reports success/failure to the UI so focus only shifts to a terminal after a run actually starts.
- The terminal search close button is icon-only and no longer shows an extra `X` label.

## Validation

The release added focused tests for extracted modules and kept app-session regression coverage around the main workflows.

Run the full suite with:

```powershell
.\run_tests.bat
```

---

# ComPort Zone v0.2.1 Release Notes

Release date: 2026-04-29

ComPort Zone v0.2.1 is a behavior-compatible modular redesign release. It keeps the PySide6 Windows-first serial workflow intact while moving important pieces out of the large UI classes and into focused, reusable modules.

## Highlights

- Terminal tabs and command-file editor tabs now share the same quick-action sidebar component.
- The editor sidebar matches the terminal sidebar layout: users view either quick commands or quick files, with the same filter, sort, group, and action controls.
- Mode-specific sidebar actions remain clear: terminal quick commands send to serial, editor quick commands insert into the file, terminal quick files run, and editor quick files open.
- Command-file quick command suggestions now come from the active quick-command filter/group state.
- Command editor behavior is split into focused modules for validation/completion, file I/O, run target selection, search/replace, and syntax highlighting.
- A transport abstraction foundation is now in place while serial remains the only concrete transport.

## What's New

### Shared Quick Actions

- Added a shared quick-actions sidebar used by both terminal and command-file editor tabs.
- Preserved quick command and quick file CSV formats.
- Preserved append/replace import behavior and duplicate handling.
- Preserved sorting, filtering, grouping, manual reorder, and drag reorder behavior.
- Normalized quick-action row sizing so terminal and editor sidebars feel consistent.

### Command-File Editor

- Moved command-file validation, autocomplete source collection, and known-command handling into `command_editor_core.py`.
- Moved command-file load/save/default-path behavior into `command_file_service.py`.
- Moved command-file execution target modeling into `command_run_targets.py`.
- Moved editor find/replace behavior into `command_search.py`.
- Moved syntax highlighting into `command_editor_highlighting.py`.
- Removed the explicit Validate toolbar button; validation and unknown-command warnings now run in the background when enabled.
- Cleaned up Find mode so replace-only controls are hidden unless Replace mode is active.

### Architecture

- Added `transports.py` with transport protocol types, endpoint/profile/event data, and a `SerialTransportAdapter` around the current serial client.
- Replaced the flat app-settings JSON with `schema_version` 2 nested sections for transport, app preferences, history, action libraries, and restored workspace state.
- Moved settings payload validation and conversion into `SettingsService`; raw storage now only reads and writes JSON payloads.
- Continued extracting UI helpers and settings coordination out of the main application module.

## Compatibility

- Older flat app-settings JSON files are not migrated. If `%LOCALAPPDATA%\ComPortZone\settings.json` uses the old schema, the app starts with defaults and writes the new schema on save.
- Existing quick-command CSV files remain compatible.
- Existing quick-file CSV files remain compatible.
- Existing command-file syntax remains compatible, including `SEND`, `WAIT`, `HEX`, `EXPECT`, comments, and runtime parameters.
- PySide6 and the current Windows packaging flow remain unchanged.

## Validation

- The unit test suite was expanded during the redesign work and passes with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -q
```

Current coverage includes quick actions, shared sidebar behavior, command editor services, command search/replace, syntax highlighting, transport contracts, settings transfer behavior, batch parsing, and serial core behavior.

## Notes For This Release

- This release is intentionally not a visual redesign. The main user-visible change is sidebar alignment between terminal and editor tabs.
- Serial communication remains the only implemented transport. The new transport layer is preparation for future communication types.
- The largest remaining design work is to keep slimming the main window/session code into focused controllers and tab modules.

---

# ComPort Zone v0.1.0 Release Notes

Release date: 2026-04-26

ComPort Zone v0.1.0 is the first public release candidate of the Windows-first serial terminal for device bring-up, debugging, and repeated engineering command workflows.

## Highlights

- Terminal-first Windows desktop UI inspired by Windows Terminal and VS Code dark styling.
- Multi-tab serial sessions, each with its own serial settings, terminal output, command input, logging state, and command-file execution.
- Quick-send commands and quick command-file shortcuts in a foldable left sidebar.
- Text and hex/raw-byte send and receive workflows.
- Command-file automation with `SEND`, `WAIT`, `HEX`, bare commands, `//` comments, and runtime parameters.
- Import/export support for settings, quick commands, and quick files.
- One-click Windows `.exe` build flow with app icon and version metadata.

## Feature Overview

### Serial Terminal

- Configure COM port, baud rate, data bits, parity, stop bits, flow control, DTR, RTS, line ending, timeout, and auto-reconnect.
- Connect, disconnect, refresh ports, and receive clear connection-state feedback.
- Auto-open serial settings for new blank tabs so selecting a port is the first action.
- Bottom status area shows connection, port, baud, line ending, and logging state.
- Double-click connection info to open serial settings.

### Tabs And Sessions

- Create, close, rename, duplicate, and switch terminal tabs.
- Restore tabs between launches.
- Tab titles can follow the selected COM port, and tab styling indicates connection state.
- Right-click tab context menu for common tab actions.

### Terminal Output

- Large terminal-first output surface with compact chrome.
- RX, TX, status, error, and log coloring.
- Optional timestamps.
- Search in the active terminal tab with match highlighting.
- Copy, select all, clear terminal, pause/resume output, and line wrap controls.
- Text receive and hex/raw-byte receive display modes.
- Select terminal text and convert between text and hex.

### Command Input

- Send normal text commands.
- Send hex/raw bytes.
- Select line ending: none, CR, LF, or CRLF.
- Use Up/Down command history.
- Use `Ctrl+Space` autocomplete from command history and quick commands.
- Paste and send repeated engineering commands quickly from the command bar.

### Quick Commands

- Save, edit, delete, send, reorder, and group quick commands.
- Add optional descriptions shown on hover.
- Compact quick-command rows for dense workflows.
- Sort by title or group.
- Show/hide commands by group.
- Right-click context menu for quick-command management.
- Import/export quick commands using CSV.
- During import, append to existing commands or replace them, with duplicate skipping.

### Quick Files

- Save command-file paths in a dedicated left-sidebar entry.
- Run saved command files by double-clicking or pressing send.
- Sort quick files.
- Right-click a quick file to run, edit, delete, import/export, or reveal in Windows Explorer.
- Import/export quick files using CSV.
- During import, append to existing files or replace them, with duplicate skipping.

### Command Files

Command files can be run from the app menu or saved as quick files.

Supported syntax:

```text
# Comment
// C-style comment
SEND version
WAIT 1000
HEX 55 AA 01 0D
reset
VOLT {{VOLT_VALUE}}
CURR {{CURR_VALUE=1.00}}
```

- `SEND <text>` sends text with the active line ending.
- `WAIT <milliseconds>` pauses before the next step.
- `HEX <bytes>` sends raw bytes without appending a line ending.
- Bare lines are treated as text commands.
- `//` comments ignore everything after `//` until the next line.
- `{{PARAM}}` opens as an empty value in the pre-run parameter window.
- `{{PARAM=default}}` opens prefilled and can be overridden.
- Empty parameter values are requested later when execution reaches the line.
- Reused parameter names keep the first value entered during that run.

### Settings And Persistence

- Autosaves app settings under `%LOCALAPPDATA%\ComPortZone\settings.json`.
- Export/import the complete app setup as a JSON settings bundle.
- Settings bundles include serial defaults, restored tabs, quick commands, quick files, command history, theme, terminal font, line wrap, scrollback, RX display mode, timestamps, drawer state, last paths, and window size.
- This replaces the earlier named-profile management concept.

### Appearance

- App name: ComPort Zone.
- Custom app icon in the window and Windows taskbar.
- VS Code style dark theme by default.
- Tabler Icons based icon set.
- Foldable and resizable left drawer.
- Terminal font family and size settings.
- Bottom-right app version display.

### Keyboard Shortcuts

- `Ctrl+T`: New tab.
- `Ctrl+Shift+T`: Duplicate tab.
- `Ctrl+W`: Close tab.
- `Ctrl+Shift+P`: Command palette.
- `Ctrl+B`: Toggle left drawer.
- `Ctrl+Enter`: Connect or disconnect.
- `Ctrl+F`: Search active terminal.
- `Ctrl+K`: Clear terminal.
- `Ctrl+Space`: Autocomplete command input.
- `Up` / `Down`: Command history.
- `Ctrl+=` / `Ctrl+-`: Increase or decrease terminal font size.

### Packaging

- Build script: `build_exe.bat`.
- Version script: `update_version.bat`.
- PyInstaller one-file Windows executable.
- Versioned output name: `ComPort Zone v0.1.0.exe`.
- Publish folder and zip package are generated under `release\`.

## Notes For This Release

- This is a Windows-first release focused on serial communication with physical devices.
- No formal `0.0.2` release package exists; it was a development-only version.
- Because the app is still early, settings formats may continue to evolve before a stable `1.0.0`.
