"""`comport-zone run <file>` — execute a command file."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, TextIO

import click

from ...command_file_service import is_ttl
from ...core.batch import (
    BatchParameterOccurrence,
    BatchTemplateStep,
    find_batch_parameters,
    parse_batch_template,
)
from ...port_channel import SerialEvent
from ...ttl import MacroError, check_macro, run_macro, runtime_executable
from ..command_file_runner import (
    FAILURE_EXPECT,
    FAILURE_INTERRUPTED,
    FAILURE_PARAM,
    FAILURE_PARSE,
    FAILURE_SEND,
    RunOutcome,
    run_command_file,
)
from ..config_resolver import load_app_settings
from ..endpoint_session import EndpointOpenError, open_cli_endpoint, require_cli_endpoint
from ..exit_codes import ExitCode
from ..options import endpoint_flags
from ..output import CliOutput
from ..transports import make_transport


_FAILURE_TO_EXIT: dict[str, ExitCode] = {
    FAILURE_PARSE: ExitCode.PARSE_ERROR,
    FAILURE_PARAM: ExitCode.MISSING_PARAM,
    FAILURE_EXPECT: ExitCode.EXPECT_FAILED,
    FAILURE_SEND: ExitCode.GENERIC_ERROR,
    FAILURE_INTERRUPTED: ExitCode.INTERRUPTED,
}

ttl_raw_eol_option = click.option(
    "--ttl-raw-eol",
    is_flag=True,
    help="Keep script line endings for .ttl macros. By default sendln and final text CR use the session line ending.",
)


def _parse_param_flag(raw: str) -> tuple[str, str]:
    """Parse a single ``KEY=VALUE`` flag into a pair."""
    if "=" not in raw:
        raise click.BadParameter(
            f"--param {raw!r}: expected KEY=VALUE.",
            param_hint="--param",
        )
    key, _, value = raw.partition("=")
    key = key.strip()
    if not key:
        raise click.BadParameter(
            f"--param {raw!r}: empty key.",
            param_hint="--param",
        )
    return key, value


def _gather_param_values(
    occurrences: list[BatchParameterOccurrence],
    flag_values: dict[str, str],
    *,
    interactive: bool,
    output: CliOutput,
) -> dict[str, str] | None:
    """Resolve every required parameter to a concrete value.

    Returns ``None`` when a required parameter is missing under
    ``--non-interactive`` — the caller emits a MISSING_PARAM exit.
    """
    values: dict[str, str] = dict(flag_values)
    missing: list[BatchParameterOccurrence] = []
    for occurrence in occurrences:
        if occurrence.name in values:
            continue
        if occurrence.default is not None:
            values.setdefault(occurrence.name, occurrence.default)
            continue
        missing.append(occurrence)

    if not missing:
        return values

    if not interactive:
        first = missing[0]
        output.error(
            f"Required parameter {first.name!r} on line {first.line_number} "
            "was not supplied. Use --param NAME=VALUE.",
            code=ExitCode.MISSING_PARAM,
        )
        return None

    for occurrence in missing:
        if occurrence.name in values:
            continue
        prompt = f"Parameter {occurrence.name} (line {occurrence.line_number}): "
        try:
            values[occurrence.name] = input(prompt)
        except EOFError:
            output.error(
                f"stdin closed before {occurrence.name!r} was supplied.",
                code=ExitCode.MISSING_PARAM,
            )
            return None
    return values


def _emit_outcome_failure(output: CliOutput, outcome: RunOutcome) -> ExitCode:
    code = _FAILURE_TO_EXIT.get(outcome.failure_kind or "", ExitCode.GENERIC_ERROR)
    output.error(outcome.failure_message or "Command file run failed.", code=code)
    return code


def _format_event_for_log(kind: str, fields: dict[str, Any]) -> str | None:
    """Plain-text rendering used for the --log file (and only the log)."""
    if kind == "tx":
        return f"TX> {fields.get('display', '')}"
    if kind == "rx":
        return fields.get("data", "")
    if kind == "expect":
        tag = "matched" if fields.get("matched") else "no-match"
        return f"[expect:{tag}] {fields.get('pattern', '')!r} after {fields.get('after_ms')} ms"
    if kind == "capture":
        tag = "matched" if fields.get("matched") else "no-match"
        return (
            f"[capture:{tag}] {fields.get('name', '')}={fields.get('value', '')!r} "
            f"after {fields.get('after_ms')} ms"
        )
    if kind == "script":
        return str(fields.get("message", ""))
    if kind == "status":
        return fields.get("message", "")
    if kind == "error":
        return f"Error: {fields.get('message', '')}"
    return None


def _prepare_batch(
    ctx: click.Context,
    file_path: Path,
    param_specs: tuple[str, ...],
    non_interactive: bool,
) -> tuple[list[BatchTemplateStep], dict[str, str]] | None:
    output: CliOutput = ctx.obj["output"]

    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        output.error(f"Could not read {file_path}: {exc}", code=ExitCode.GENERIC_ERROR)
        ctx.exit(int(ExitCode.GENERIC_ERROR))
        return

    template: list[BatchTemplateStep] = parse_batch_template(text)
    if not template:
        output.status(f"{file_path}: no runnable commands.")
        return

    occurrences = find_batch_parameters(text)
    flag_values: dict[str, str] = {}
    for raw in param_specs:
        key, value = _parse_param_flag(raw)
        flag_values[key] = value

    parameter_values = _gather_param_values(
        occurrences,
        flag_values,
        interactive=not non_interactive,
        output=output,
    )
    if parameter_values is None:
        ctx.exit(int(ExitCode.MISSING_PARAM))
        return
    return template, parameter_values


def execute_run(
    ctx: click.Context,
    *,
    file_path: Path,
    param_specs: tuple[str, ...],
    non_interactive: bool,
    log_path: Path | None,
    stop_on_expect_fail: bool,
    expect_timeout_ms: int,
    endpoint_flag_values: dict[str, Any],
    ttl_raw_eol: bool = False,
) -> None:
    """Shared endpoint, output and cleanup for run and files run."""
    output: CliOutput = ctx.obj["output"]
    ttl = is_ttl(file_path)
    if ttl:
        if param_specs:
            raise click.UsageError("--param is for CPZ command files only.")
    else:
        if ttl_raw_eol:
            raise click.UsageError("--ttl-raw-eol is for .ttl macros only.")
        prepared = _prepare_batch(ctx, file_path, param_specs, non_interactive)
        if prepared is None:
            return
        template, parameter_values = prepared

    settings = load_app_settings(ctx.obj.get("config_path"))
    endpoint = require_cli_endpoint(ctx, settings, endpoint_flag_values)
    if ttl:
        try:
            check_macro(file_path, endpoint.profile)
            runtime_executable()
        except (MacroError, OSError) as exc:
            output.error(str(exc), code=ExitCode.GENERIC_ERROR)
            ctx.exit(int(ExitCode.GENERIC_ERROR))

    transport = make_transport(endpoint.kind)
    try:
        open_cli_endpoint(
            transport,
            endpoint,
            wait_seconds=endpoint_flag_values["wait_seconds"],
        )
    except EndpointOpenError as exc:
        output.error(str(exc), code=exc.exit_code)
        ctx.exit(int(exc.exit_code))
        return

    log_handle: TextIO | None = None

    def on_event(kind: str, fields: dict[str, Any]) -> None:
        if kind == "tx":
            output.event("tx", **fields)
        elif kind == "rx":
            output.event("rx", display=fields.get("data", ""), **fields)
        elif kind == "expect" and not fields.get("matched"):
            output.event("expect", **fields)
        elif kind == "capture" and not fields.get("matched"):
            output.event("capture", **fields)
        elif kind == "script":
            output.event("script", **fields)
        elif kind == "status":
            output.status(fields.get("message", ""))
        elif kind == "error":
            output.error(fields.get("message", ""))
        if log_handle is not None:
            rendered = _format_event_for_log(kind, fields)
            if rendered:
                log_handle.write(rendered + "\n")
                log_handle.flush()

    def pause_prompt(message: str, line_number: int) -> bool:
        if non_interactive:
            return False
        detail = f" — {message}" if message else ""
        prompt = f"PAUSE line {line_number}{detail}. Press Enter to continue..."
        try:
            if output.json_mode:
                output.event("prompt", message=prompt, line_number=line_number)
                input()
            else:
                input(prompt)
        except EOFError:
            return False
        return True

    def on_macro_event(event: SerialEvent) -> None:
        if event.kind == "tx":
            on_event("tx", {"display": event.message})
        elif event.kind == "rx":
            on_event("rx", {"data": event.message, "hex": event.raw.hex(" ")})
        elif event.kind in ("status", "error"):
            on_event(event.kind, {"message": event.message})

    try:
        if log_path is not None:
            log_handle = open(log_path, "a", encoding="utf-8")
        if ttl:
            output.status(f"Running Tera Term macro {file_path.name} against {endpoint.connection_summary}.")
            try:
                status = run_macro(
                    file_path, transport, endpoint.profile,
                    on_event=on_macro_event, non_interactive=non_interactive, raw_eol=ttl_raw_eol,
                )
            except KeyboardInterrupt:
                on_event("error", {"message": "Tera Term macro interrupted."})
                ctx.exit(int(ExitCode.INTERRUPTED))
            except (RuntimeError, OSError, ValueError) as exc:
                on_event("error", {"message": f"Tera Term macro failed: {exc}"})
                ctx.exit(int(ExitCode.GENERIC_ERROR))
            if status:
                on_event("error", {"message": f"Tera Term macro exited with code {status}."})
                ctx.exit(status if 0 < status < 256 else int(ExitCode.GENERIC_ERROR))
            on_event("status", {"message": "Tera Term macro finished."})
            return
        output.status(
            f"Running {file_path.name} against {endpoint.connection_summary} "
            f"({len(template)} step(s))."
        )
        outcome = run_command_file(
            transport,
            template,
            parameter_values,
            on_event=on_event,
            pause_prompt=pause_prompt,
            stop_on_expect_fail=stop_on_expect_fail,
            expect_timeout_ms=expect_timeout_ms,
        )
    finally:
        if log_handle is not None:
            log_handle.close()
        transport.disconnect()
        output.status("Disconnected.")

    if outcome.success:
        output.status(
            f"Run complete: {outcome.steps_run} step(s), "
            f"{outcome.expect_failures} response failure(s) (EXPECT/CAPTURE)."
        )
        return

    code = _emit_outcome_failure(output, outcome)
    ctx.exit(int(code))


@click.command("run")
@click.argument(
    "file_path",
    type=click.Path(exists=True, dir_okay=False, readable=True, path_type=Path),
    metavar="FILE",
)
@click.option(
    "--param",
    "param_specs",
    multiple=True,
    metavar="KEY=VALUE",
    help="Supply a value for a {{PARAM}} placeholder. Repeatable.",
)
@click.option(
    "--non-interactive",
    "non_interactive",
    is_flag=True,
    help="Never prompt; missing required params exit with code 12.",
)
@click.option(
    "--log",
    "log_path",
    type=click.Path(dir_okay=False, writable=True, path_type=Path),
    help="Append rendered run events, including LOG messages, to this file.",
)
@click.option(
    "--stop-on-expect-fail/--continue-on-expect-fail",
    "stop_on_expect_fail",
    default=True,
    show_default=True,
    help="Whether the run aborts on the first failed EXPECT or CAPTURE.",
)
@click.option(
    "--expect-timeout",
    "expect_timeout_ms",
    type=int,
    default=1000,
    show_default=True,
    metavar="MS",
    help="Default timeout applied to every EXPECT and CAPTURE step.",
)
@ttl_raw_eol_option
@endpoint_flags
@click.pass_context
def run_command(
    ctx: click.Context,
    file_path: Path,
    param_specs: tuple[str, ...],
    non_interactive: bool,
    log_path: Path | None,
    stop_on_expect_fail: bool,
    expect_timeout_ms: int,
    ttl_raw_eol: bool,
    **endpoint_flag_values: Any,
) -> None:
    """Execute a CPZ command file or saved Tera Term (.ttl) macro."""
    execute_run(
        ctx,
        file_path=file_path,
        param_specs=param_specs,
        non_interactive=non_interactive,
        log_path=log_path,
        stop_on_expect_fail=stop_on_expect_fail,
        expect_timeout_ms=expect_timeout_ms,
        ttl_raw_eol=ttl_raw_eol,
        endpoint_flag_values=endpoint_flag_values,
    )
