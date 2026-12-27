# ComPort Zone Design

## Purpose

This document is the detailed design reference for ComPort Zone. It is meant for developers and small LLM agents that need enough context to make minor changes safely without rediscovering the whole codebase.

Use this document together with:

- `docs/ARCHITECTURE.md` for current refactor status and roadmap.
- `docs/LLM_CHANGE_GUIDE.md` for small, task-focused change recipes.
- `tests/` for executable examples of expected behavior.

Keep this document current when ownership, flows, settings shape, or extension points change.

## Product Summary

ComPort Zone is a PySide6 desktop app for working with serial COM-port devices, raw TCP endpoints, UDP endpoints, and USBTMC instruments. The app supports:

- Multiple terminal tabs.
- Serial, TCP, UDP, and USBTMC connection settings.
- Integrated `TX> ` terminal prompt with text and hex send modes.
- Timestamped terminal output, search, copy, conversion helpers, and logging.
- Command-file editing, validation, syntax highlighting, autocomplete, find/replace, and execution.
- Batch command files with send/wait/response steps, LOOP/BREAK and IF control
  flow, CAPTURE/SET runtime variables, numeric increment/decrement actions,
  operator PAUSE checkpoints, LOG messages, and parameter templates.
- Quick commands and quick files, shared between terminal and editor views.
- Shared drawer collapsed state, selected page, and width across terminal and embedded editor tabs.
- Import/export of quick actions through CSV.
- App settings import/export through JSON.
- Restored workspace tabs across app launches.
- Manual and default-on launch-time GitHub release checks, showing the release notes of every version being skipped, with clickable release-page links.

Serial, raw TCP, UDP, and USBTMC share the transport adapter interface.

## Current High-Level Shape

```mermaid
flowchart TD
    User["User"] --> App["app.py\nQApplication, splash, compatibility exports"]
    App --> Main["ui/main_window.py\nMainWindow shell"]
    Main --> Workspace["ui/tab_workspace.py\nTab lifecycle"]
    Main --> Menus["ui/main_window_menus.py\nTop menus and QAction helpers"]
    Main --> ContextMenus["ui/tab_context_menus.py\nTab context menus"]
    Main --> Status["ui/workspace_status.py\nFooter and tab status"]
    Main --> SettingsCtl["workspace_settings_controller.py\nSave and imported settings apply"]
    Main --> AppSettingsCtl["app_settings_controller.py\nSettings import/export workflow"]
    Main --> QuickCtl["quick_action_controller.py\nQuick action workflows"]

    Workspace --> TerminalTab["ui/terminal_tab.py\nTerminal tab widget"]
    Workspace --> Editor["command_editor.py\nCommand-file editor"]

    TerminalTab --> TerminalCtl["terminal_session_controller.py\nTerminal behavior"]
    TerminalTab --> TerminalView["terminal_view.py\nQTextEdit rendering/search"]
    TerminalTab --> TerminalInput["widgets.py\nIntegratedTerminalEdit"]
    TerminalCtl --> Transport["transports.py\nTransportAdapter"]
    Transport --> Serial["serial_core.py\nSerialClient"]
    Transport --> Lan["lan_core.py\nLanClient"]
    Transport --> Udp["udp_core.py\nUdpClient"]
    Transport --> USB["usbtmc_core.py\nUsbTmcClient"]

    Editor --> EditorCore["command_editor_core.py\nEditor state helpers"]
    Editor --> Highlight["command_editor_highlighting.py\nSyntax highlighting"]
    Editor --> Search["command_search.py\nFind/replace state"]
    Editor --> CmdSvc["command_file_service.py\nFile and validation support"]

    QuickCtl --> QuickDomain["quick_actions.py\nQuickActionLibrary"]
    AppSettingsCtl --> SettingsSvc["settings_service.py\nSettings schema/payload"]
    SettingsCtl --> WorkspaceState["workspace_state.py\nTab capture/restore"]
    SettingsSvc --> Storage["storage.py\nJSON file I/O"]
    SettingsSvc --> Models["models.py\nDataclasses/settings model"]
```

## Dependency Rules

Dependencies should usually point down this stack:

```mermaid
flowchart TD
    Shell["Startup and MainWindow shell"] --> UI["UI widgets and presenters"]
    UI --> Controllers["Controllers"]
    Controllers --> Domain["Domain services"]
    Controllers --> Transports["Transport adapters"]
    Domain --> Models["Models"]
    Controllers --> Models
    Transports --> Models
    Settings["Settings and storage"] --> Models
```

Rules:

- `app.py` should stay small: startup, splash, QApplication setup, and compatibility re-exports.
- `ui/main_window.py` may coordinate top-level wiring, but feature workflows should move to controllers/presenters.
- Qt widgets should not own pure domain behavior when a service can own it.
- Domain modules should not import Qt widgets.
- Controllers may coordinate Qt-facing callbacks, but should avoid direct QTextEdit/QListWidget manipulation where a view/presenter can do it.
- Existing compatibility imports from `ComPort_Zone.app` should be preserved unless intentionally removed.

## Module Ownership Map

| Area | Primary Module(s) | Responsibility |
| --- | --- | --- |
| Startup | `app.py`, `__main__.py` | Create QApplication, splash screen, `MainWindow`, compatibility exports. |
| Main shell | `ui/main_window.py` | Assemble app services, tabs, status bar, top-level commands, compatibility delegates. |
| Top menus/actions | `ui/main_window_menus.py`, `command_registry.py` | Build menus and `QAction`s from command specs. |
| Tab context menus | `ui/tab_context_menus.py` | Build terminal/editor/empty tab right-click menus. |
| Workspace tabs | `ui/tab_workspace.py` | Add, close, duplicate, activate, and enumerate typed tabs. |
| Workspace status | `ui/workspace_status.py` | Tab icons/colors/tooltips and footer connection action state. |
| Terminal tab UI | `ui/terminal_tab.py` | Terminal screen layout, command bar, sidebar integration, user-facing dialogs. |
| Terminal behavior | `terminal_session_controller.py` | Send/run/log/event decisions, pause buffering, batch runner coordination. |
| Terminal rendering | `terminal_view.py` | QTextEdit insertion, rendered event plans, terminal search highlighting. |
| Terminal input widget | `widgets.py` | `IntegratedTerminalEdit` prompt/draft editing, protected transcript behavior, autocomplete navigation, and font-wheel forwarding. |
| Transport abstraction | `transports.py` | `TransportAdapter`, transport events, serial/TCP/UDP/USBTMC adapters. |
| Serial implementation | `serial_core.py` | Serial port list/connect/read/write/reconnect behavior. |
| Raw TCP implementation | `lan_core.py` | Raw TCP client connect/read/write/reconnect behavior. Module keeps its `lan` name because the persisted transport kind does. |
| USBTMC implementation | `usbtmc_core.py` | PyVISA IVI backend, USB INSTR discovery, and one worker for writes and solicited reads. |
| UDP implementation | `udp_core.py` | Connectionless datagram client; whole-datagram framing, no reconnect. |
| Command editor UI | `command_editor.py` | Command-file editor tab/dialog UI and editor-specific wiring. |
| Command editor internals | `command_editor_core.py`, `command_editor_highlighting.py`, `command_search.py` | Editor state, highlighting, find/replace. |
| Command files | `batch.py`, `command_file_service.py`, `command_run_targets.py`, `ui/command_file_targets.py` | Parse/run command files and coordinate run targets. |
| Quick action domain | `quick_actions.py` | Quick command/file CSV, filtering, sorting, reorder, lookup, duplicate rules. |
| Quick action workflows | `quick_action_controller.py` | Add/edit/delete/import/export/reorder UI workflow around `QuickActionLibrary`. |
| Quick action UI | `quick_actions_panel.py`, `quick_actions_sidebar.py` | Shared sidebar/panel used by terminal and editor. |
| ControlPanel domain | `control_panel_models.py`, `control_panel_parse.py`, `control_panel_engine.py`, `control_panel_catalog.py` | Qt-free control_panel configs + grid math, response parsing and color rules, poll scheduler + per-session dispatcher, named-control_panel library and JSON transfer. |
| ControlPanel UI | `ui/control_panel_tab.py`, `ui/control_panel_tiles.py`, `ui/control_panel_grid.py`, `ui/control_panel_targets.py`, `ui/dialogs/control_panel_entry.py`, `ui/dialogs/control_panel_manager.py` | ControlPanel workspace tab (tick loop, binding chip, empty states), value/LED tiles, drag grid with spans, binding coordinator with refcounted dispatchers, entry editor + library manager dialogs. |
| Settings | `settings_service.py`, `storage.py`, `workspace_state.py`, `workspace_settings_controller.py` | App settings schema, JSON I/O, workspace capture/restore, save/apply coordination. |
| App settings UI | `app_settings_controller.py`, `ui/dialogs/app_settings_transfer.py` | App settings import/export dialogs and busy workflow. |
| Version checks | `version_check.py`, `ui/dialogs/version_update.py`, `ui/main_window.py` | GitHub release comparison, asynchronous releases-feed requests, release-notes sanitizing/accumulation, and the update-available dialog. |
| Dialogs | `ui/dialogs/*` | Focused modal dialogs. |
| Shared UI utilities | `icons.py`, `themes.py`, `widgets.py`, `ui/fonts.py` | Icons, theme palette, custom widgets, font helpers. |
| Tests | `tests/` | Focused module tests plus app-session regression tests. |

## Runtime Composition

At runtime `MainWindow` constructs long-lived services once, then tabs and dialogs use them through callbacks.

```mermaid
classDiagram
    class MainWindow {
        settings
        command_registry
        quick_actions
        history_catalog
        tab_workspace
        workspace_status
        command_file_runs
        menu_builder
        tab_context_menus
    }

    class TerminalSessionWidget {
        profile
        controller
        terminal_view
        command_input
        serial_client
        batch_runner
    }

    class TerminalSessionController {
        transport
        history_store
        logger
        batch_runner
        send_payload()
        run_script_text()
        handle_event()
        render_plan()
    }

    class CommandFileEditorDialog {
        editor
        sources
        quick_action_callbacks
        run_targets
    }

    class QuickActionLibrary {
        quick_commands
        quick_files
        visible_commands()
        visible_files()
        import/export/reorder helpers
    }

    MainWindow --> TerminalSessionWidget
    MainWindow --> CommandFileEditorDialog
    MainWindow --> QuickActionLibrary
    TerminalSessionWidget --> TerminalSessionController
    TerminalSessionWidget --> TerminalView
```

## Core Data Model

The app keeps most persisted state in `models.AppSettings`. The settings service owns the JSON payload shape and schema version. Storage only reads/writes JSON files.

Important model groups:

- `AppSettings`: top-level persisted settings, quick actions, command history, restored tabs, UI preferences, app schema version.
- App-level drawer preferences on `AppSettings`: collapsed state, drawer width, and selected Quick Commands/Quick Files page.
- `TerminalSessionState`: persisted terminal tab state, including title, transport kind/profile, serial profile, terminal text, command draft, send mode, connect-on-launch flag.
- `CommandFileTabState`: persisted command-file editor state, including path, unsaved text, dirty state, send target preference.
- `SerialProfile`: serial connection fields such as port, baudrate, line ending, parity, stop bits, DTR/RTS.
- `LanProfile`: raw TCP endpoint fields such as host, port, line ending, timeout, and auto-reconnect.
- `QuickCommand`: saved command snippet with label, command text, send mode, group, optional line-ending override.
- `QuickFile`: saved command-file path with label/group metadata.
- `CommandRunTarget`: transient run target shown by editor menus.
- `TransportEvent`, `EndpointInfo`, `TransportProfile`: transport abstraction concepts.

Settings are captured from live runtime tabs through `workspace_state.py`, not by having storage inspect widgets directly.

## Flow: Startup And Restore

```mermaid
sequenceDiagram
    actor User
    participant App as app.py
    participant Main as ui/main_window.py
    participant Store as storage.SettingsStore
    participant Settings as settings_service.SettingsService
    participant Workspace as workspace_state.WorkspaceStateService
    participant Tabs as ui/tab_workspace.TabWorkspaceController

    User->>App: Launch app
    App->>App: Create QApplication and splash
    App->>Main: Construct MainWindow
    Main->>Store: Create store from default_config_path()
    Main->>Settings: load()
    Settings->>Store: read primary/backup JSON candidates
    Settings-->>Main: AppSettings
    Main->>Main: Build UI, menus, status presenters
    Main->>Workspace: restore_from_settings(settings, host)
    Workspace->>Tabs: Add terminal/editor tabs through host callbacks
    Tabs-->>Main: Live tab widgets
    Main->>App: show()
    App->>User: Main window
```

Notes:

- `app.py` re-exports `MainWindow` for compatibility.
- Tests may monkeypatch `ComPort_Zone.app.default_config_path`; `MainWindow.config_path_supplier` preserves this seam.
- Normal app startup defers the first-run connection prompt and launch update check until after the startup splash has closed.
- When that first-run connection prompt is shown, the launch update check is scheduled only after the prompt returns.
- Restore should not prompt serial settings for restored tabs unless explicitly requested.
- Restored connected tabs should skip auto-connect and report status when the saved COM port is not currently detected.

## Flow: Terminal Send

```mermaid
sequenceDiagram
    actor User
    participant Tab as ui/terminal_tab.TerminalSessionWidget
    participant Ctrl as terminal_session_controller.TerminalSessionController
    participant Transport as transports.SerialTransportAdapter
    participant Serial as serial_core.SerialClient
    participant Host as ui/main_window.MainWindow

    User->>Tab: Type after TX> prompt and press Enter
    Tab->>Tab: Read IntegratedTerminalEdit draft and selected send mode
    Tab->>Ctrl: send_payload(raw, mode)
    Ctrl->>Ctrl: Parse text/hex mode
    Ctrl->>Transport: send_text() or send_bytes()
    Transport->>Serial: write to serial port
    Ctrl-->>Tab: success/error
    Tab->>Tab: Commit TX echo into transcript
    Tab->>Host: record_command(command)
    Tab->>Tab: Clear draft after event loop settles
```

Rules:

- `IntegratedTerminalEdit` owns prompt/draft editing rules and protects committed transcript text from normal editing.
- UI reads current widgets, commits TX transcript text, and shows message boxes.
- Controller owns send parsing and transport call decisions.
- Transport adapter hides `SerialClient` details from higher layers.
- Command history lives in settings through `HistoryStore` and `MainWindow.record_command()`.

## Flow: RX Event Rendering

```mermaid
sequenceDiagram
    participant Serial as serial_core.SerialClient
    participant Queue as Serial event queue
    participant Tab as ui/terminal_tab.TerminalSessionWidget
    participant Ctrl as terminal_session_controller.TerminalSessionController
    participant View as terminal_view.TerminalView
    participant Main as ui/main_window.MainWindow

    Serial->>Queue: enqueue SerialEvent
    Tab->>Queue: drain events on QTimer
    Tab->>Ctrl: handle_event(event)
    Ctrl-->>Tab: decision
    alt paused
        Tab->>Tab: update pause label count
    else renderable event
        Tab->>Ctrl: render_plan(event, receive_display_mode)
        Ctrl-->>Tab: TerminalRenderPlan
        Tab->>View: render_plan(plan, theme colors, timestamps/search)
        View->>View: QTextEdit insertion and search refresh
    end
    Tab->>Main: update status/footer when needed
```

Rules:

- `TerminalSessionController` decides what should happen.
- `TerminalView` applies rendered text to `QTextEdit`.
- `TerminalSessionWidget` coordinates timers and UI labels.
- RX insertion checks the committed boundary through a `QTextCursor` and inserts
  before the existing prompt/draft; Qt moves the caret and boundary cursors as
  text arrives and old scrollback is trimmed. Never extract the full document
  to check an offset or line boundary: scrollback is persisted in
  `TerminalSessionState.terminal_text`, so that per-chunk cost grows during use
  and survives restarts. Full transcript extraction is reserved for explicit
  snapshots such as workspace saves; Qt cursor offsets must not index Python
  strings because Qt uses UTF-16 positions.
- Each event-drain tick handles a snapshot of the queued events. `TerminalView`
  batches Qt layout, scrolling, and search highlighting across that burst (also
  on pause/resume and transcript replay). Events are never merged: the controller,
  session logger, source filtering, and stored transcript retain their original
  order, timestamps, and payloads.

## Flow: Command-File Run

```mermaid
sequenceDiagram
    actor User
    participant Source as Editor / Quick File / File Dialog / Terminal Run
    participant Main as ui/main_window.MainWindow
    participant Targets as ui/command_file_targets.CommandFileRunCoordinator
    participant Tab as ui/terminal_tab.TerminalSessionWidget
    participant Ctrl as terminal_session_controller.TerminalSessionController
    participant Batch as batch.py
    participant Dialog as ui/dialogs/command_file_parameters.py

    User->>Source: Run command file
    Source->>Main: run request or editor callback
    Main->>Targets: choose/dispatch target terminal
    Targets->>Tab: run_script_text(text, source_label, source_path)
    Tab->>Ctrl: run_script_text(...)
    Ctrl->>Batch: parse template or plain script
    alt parameterized script
        Ctrl->>Tab: collect_parameter_values(occurrences)
        Tab->>Dialog: CommandFileParametersDialog
        Dialog-->>Tab: values, ignored_defaults
    end
    Ctrl->>Batch: start runner/template runner
    Ctrl-->>Tab: started/status result
    User->>Tab: Pause / Resume / Stop from terminal command bar
    Tab->>Ctrl: pause_script() / resume_script() / stop_script()
    Tab->>Main: status and save settings
```

Rules:

- Command parsing/running belongs to `batch.py` and controller code.
- Desktop and CLI runners share parser, validation, jump-map, condition, and
  runtime-variable helpers. BREAK targets the innermost LOOP; SET and CAPTURE
  write per-run variables, while `NAME:INCREMENT` / `NAME:DECREMENT` mutate
  existing numeric variables consumed by later text-bearing steps. `PAUSE`
  blocks without touching the transport until the desktop checkpoint dialog
  accepts Return/Enter/Space (or Continue), or the CLI's Enter prompt continues
  execution.
- LOG emits a dedicated script-message event. The terminal presents it as an
  italic, theme-colored MSG row; it does not reuse SYS status presentation.
  Successful internal directives stay silent, while batch lifecycle/errors and
  ordinary TX/RX traffic keep their established presentation.
- A terminal may have only one active command-file run. Starting another run while one is active is rejected.
- Any disconnect pauses the active command-file run. Reconnect does not resume automatically; the user must click Resume after the endpoint is connected.
- Command-file pause/resume is separate from RX-output pause/resume, which only buffers displayed RX events.
- Parameter review dialog is UI-owned in `ui/dialogs/command_file_parameters.py`.
- Connected terminal target menus are coordinated by `ui/command_file_targets.py`.

## Flow: Quick Actions

```mermaid
flowchart TD
    Settings["AppSettings quick_commands/quick_files"] --> Library["QuickActionLibrary"]
    Library --> Controller["QuickActionController"]
    Controller --> TerminalPanel["QuickActionsPanel in terminal mode"]
    Controller --> EditorPanel["QuickActionsPanel in editor mode"]
    TerminalPanel --> TerminalCallbacks["send command / run file"]
    EditorPanel --> EditorCallbacks["insert command / open file"]
    Controller --> CSV["CSV import/export"]
    Controller --> SettingsSave["MainWindow.save_settings()"]
```

Quick-action rules:

- `quick_actions.py` owns CSV, merge, duplicate, sorting, filtering, group visibility, lookup, and reorder rules.
- `quick_action_controller.py` owns dialogs and mutation workflow.
- `quick_actions_panel.py` and `quick_actions_sidebar.py` render shared UI for terminal and editor modes.
- Terminal and editor sidebars should look the same; only mode-specific primary actions differ.
- Drawer collapsed state, selected Quick Commands/Quick Files page, and drawer width are app-level settings applied across terminal tabs and embedded command-file editor tabs.
- App settings JSON import/export excludes quick actions. Quick actions use CSV import/export.

## Flow: ControlPanel Polling

```mermaid
flowchart TD
    Tab["ControlPanelTabWidget (GUI tick, 100 ms)"] --> Scheduler["ControlPanelPollScheduler (pure: due times, pause reasons)"]
    Scheduler -->|"collect_due()"| Tab
    Tab -->|"PollRequest"| Dispatcher["SessionPollDispatcher (1 thread per bound session, FIFO)"]
    Coordinator["ControlPanelRunCoordinator (refcounted dispatchers, session health)"] --> Dispatcher
    Dispatcher -->|"send_text / send_bytes"| Transport["TransportAdapter of the bound terminal"]
    Transport -->|"subscribe_events() queue"| Dispatcher
    Dispatcher -->|"PollResult"| Results["tab result queue"]
    Results --> Tab
    Tab --> Tiles["Value / LED tiles (tileState QSS property)"]
```

Pause reasons form a set — polling runs only when it is empty:

| Reason | Set / cleared by |
| --- | --- |
| `unbound` | Binding/unbinding a terminal session (tab closed → unbind). |
| `connection` | Per-tick health check on the bound session's `is_connected`; auto-clears on reconnect. |
| `batch` | Per-tick `script_snapshot().is_running` — a command-file run on the same session suspends polling. |
| `user` | The tab's pause toggle; the only reason that persists across restarts. |

ControlPanel rules:

- A control_panel never owns a connection (it binds to an open terminal tab, even a disconnected one) and never sends from the GUI thread — all TX goes through the session's dispatcher, which serializes transactions FIFO across every control_panel bound to that session.
- Poll traffic stays out of the bound terminal's transcript: control_panel TX events carry `source="control_panel"`, and the dispatcher's `PollTrafficJournal` (attached to the terminal by the coordinator on bind) marks the wall-clock windows whose RX the terminal skips rendering. The session log and subscriber queues see everything unchanged.
- One transaction: drain stale RX → send → accumulate the post-send RX window (tail-capped at 4 KB) → first parse-rule match wins, or the entry's timeout reports a stale tile. Fixed-delay rescheduling: the next poll is `interval` after completion, so slow devices degrade the rate instead of building a backlog.
- Writing-tile readbacks use the same dispatcher transaction path. `source="entry"` follows another tile's poll definition; `source="command"` uses the writing tile's direct readback command and parse/rules. Readbacks pull once on connect, and setpoint connect-time readbacks seed the editable command value without sending. Same-session post-write readbacks are attached to the write request so they run before the next queued control_panel transaction.
- Configs are a settings library (`AppSettings.control_panels`, schema v5 with feature floors) and live-save on every mutation; opening an already-open control_panel focuses the existing tab.
- Restore recreates control_panel tabs with the workspace and rebinds only on a unique endpoint match; otherwise the tab stays visibly unbound with a one-click bind menu.
- Requirements contract: `docs/control-panel-requirements.md`.

## Flow: Settings Save, Import, Export

```mermaid
sequenceDiagram
    participant Main as ui/main_window.MainWindow
    participant WorkspaceCtl as workspace_settings_controller.py
    participant WorkspaceState as workspace_state.py
    participant SettingsSvc as settings_service.py
    participant Store as storage.py
    participant AppCtl as app_settings_controller.py

    Main->>WorkspaceCtl: save_settings()
    WorkspaceCtl->>WorkspaceState: capture live tabs
    WorkspaceState-->>WorkspaceCtl: restored_tabs payload
    WorkspaceCtl->>SettingsSvc: save(settings)
    SettingsSvc->>Store: write JSON through temp file and refresh backup

    AppCtl->>SettingsSvc: load/export JSON for app settings
    SettingsSvc-->>AppCtl: AppSettings payload
    AppCtl->>WorkspaceCtl: apply_imported_settings(settings)
    WorkspaceCtl->>Main: clear/rebuild runtime via callbacks
```

Rules:

- `SettingsService` owns schema and payload rules.
- `SettingsStore` owns file I/O only: temporary-file writes, atomic replacement, backup creation, and primary/backup payload candidates.
- `SettingsService.load()` tries each valid payload candidate before returning default settings. Future payloads are readable only when their `minimum_compatible_schema_version` is not newer than the running app's supported schema.
- `WorkspaceStateService` owns tab capture/restore.
- `WorkspaceSettingsController` coordinates live apply/save through callbacks.
- `AppSettingsController` owns file-picker/dialog/busy UI for JSON settings transfer.

## Flow: Commands, Menus, Palette, Context Menus

```mermaid
flowchart TD
    Registry["command_registry.py\nCommandSpec list"] --> Menus["ui/main_window_menus.py\nTop menu QActions"]
    Registry --> Palette["ui/dialogs/command_palette.py\nStatic palette entries"]
    WorkspaceEntries["ui/command_palette_entries.py\nDynamic tab switch entries"] --> Palette
    Registry --> Context["ui/tab_context_menus.py\nShared context-menu commands"]
    Menus --> Host["MainWindow callbacks"]
    Palette --> Host
    Context --> Host
```

Rules:

- Add shared commands in `command_registry.py`.
- Top menu wiring should stay in `ui/main_window_menus.py`.
- Dynamic tab-switch palette entries should stay in `ui/command_palette_entries.py`.
- Tab context menu composition should stay in `ui/tab_context_menus.py`.
- Selection-specific callbacks may remain local to the menu builder or host callbacks.

## Transport Design

```mermaid
classDiagram
    class TransportAdapter {
        connect(profile)
        disconnect()
        send_text(text)
        send_bytes(data)
        list_endpoints()
        subscribe_events()
        unsubscribe_events()
        is_connected
        is_reconnecting
    }

    class SerialTransportAdapter {
        serial_client
    }

    class LanTransportAdapter {
        lan_client
    }

    class SerialClient {
        connect(profile)
        disconnect()
        send_text(text)
        send_bytes(data)
        events
    }

    class LanClient {
        connect(profile)
        disconnect()
        send_text(text)
        send_bytes(data)
        events
    }

    TransportAdapter <|.. SerialTransportAdapter
    TransportAdapter <|.. LanTransportAdapter
    SerialTransportAdapter --> SerialClient
    LanTransportAdapter --> LanClient
```

Transport rules:

- UI should talk to `TerminalSessionController`, not directly to future transports.
- New transport work should add adapter(s) behind the `TransportAdapter` protocol.
- Keep transport-specific UI text inside connection/status surfaces.
- Future non-serial settings should extend transport profiles rather than forcing every terminal UI path to know the transport type.

## Dialog Design

Dialogs in `ui/dialogs/*` should be focused and reusable:

- `connection.py`: serial, TCP, UDP, and USBTMC connection settings dialog.
- `quick_actions.py`: quick command/file edit and import option dialogs.
- `app_settings_transfer.py`: app settings import/export choice.
- `command_palette.py`: command palette.
- `terminal_font.py`: terminal font settings.
- `command_file_parameters.py`: command-file parameter review and prompt bridge.

Dialog rules:

- Dialogs may use Qt widgets freely.
- Dialogs should expose simple result methods, for example `profile()`, `quick_command()`, `options()`, or `values()`.
- Feature services should not import dialogs unless they are explicitly UI workflow controllers.

## Testing Strategy

Standard full suite:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -q
```

Typical focused tests:

| Change Area | Tests |
| --- | --- |
| App startup/main window/session behavior | `tests.test_app_sessions` |
| Top menus/actions | `tests.test_main_window_menus`, command registry tests, related app-session tests |
| Tab context menus | `tests.test_tab_context_menus` |
| Quick action domain | `tests.test_quick_actions` |
| Quick action UI/sidebar/controller | `tests.test_quick_actions_panel`, `tests.test_quick_actions_sidebar`, `tests.test_quick_action_controller` |
| Terminal controller/rendering/input | `tests.test_terminal_session_controller`, `tests.test_terminal_view`, `tests.test_integrated_terminal_input` |
| Command editor | `tests.test_command_editor`, `tests.test_command_editor_core`, `tests.test_command_editor_highlighting`, `tests.test_command_search` |
| Command-file target coordination | `tests.test_command_file_targets`, `tests.test_command_run_targets` |
| Settings/workspace | `tests.test_models_and_storage`, `tests.test_workspace_state`, `tests.test_workspace_settings_controller` |
| Transports/serial | `tests.test_transports`, `tests.test_serial_core` |
| Dialogs | `tests.test_dialogs` |

After docs-only changes, at least run:

```powershell
git diff --check
```

After code changes, run focused tests first, then the full suite.

## Current Refactor State

Done foundations:

- `app.py` is thin startup plus compatibility exports.
- `MainWindow` moved to `ui/main_window.py`.
- Top menu/action wiring moved to `ui/main_window_menus.py`.
- Tab context menus moved to `ui/tab_context_menus.py`.
- Terminal tab moved to `ui/terminal_tab.py`.
- Terminal behavior and rendering split into `terminal_session_controller.py` and `terminal_view.py`.
- Integrated terminal input lives in `widgets.IntegratedTerminalEdit`, with `ui/terminal_tab.py` coordinating send/history/autocomplete around it.
- Quick action domain, controller, and shared panel/sidebar are extracted.
- Command editor core, search, highlighting, command-file services, and run-target coordination are extracted.
- Settings service, workspace state, workspace settings controller, app settings controller are extracted.
- Settings storage now saves atomically, can fall back to `settings.json.bak`, and declares minimum-compatible schema metadata for upgrade/downgrade safety.
- Transport abstraction foundation exists with serial, raw TCP, UDP, and USBTMC adapters.
- Shared drawer collapsed state, selected page, and resized width are synchronized across terminal and embedded command-file editor tabs.

Remaining design work:

- Continue shrinking `ui/main_window.py` into top-level orchestration.
- Decide whether `command_editor.py` should become `ui/command_file_tab.py` or stay as the editor module.
- Continue slimming `ui/terminal_tab.py` by extracting focused presenters/controllers where useful.
- Add future transports only after the UI/controller boundaries stay stable.

