"""Command-line entry point: `uv run omf --help`."""

import asyncio
from datetime import date
from datetime import date as date_type
from pathlib import Path
from typing import Annotated

import typer

from omf import __version__
from omf.adapters.base import AdapterError
from omf.config.loader import ConfigError, env_warnings, load_config, load_env
from omf.market_calendar.calendar import TradingCalendar
from omf.methodology.generate import render_methodology
from omf.prepare import NotATradingDayError, run_prepare
from omf.recorder.layout import RecordingPaths
from omf.runtime.recompute import RecomputeError, verify_recording
from omf.timeutil import now_ist

app = typer.Typer(no_args_is_help=True, help="Open Market Flow command-line tools.")
config_app = typer.Typer(no_args_is_help=True, help="Configuration commands.")
app.add_typer(config_app, name="config")

ConfigDirOption = Annotated[
    Path | None,
    typer.Option("--config-dir", help="Directory holding scoring.yaml, app.yaml and calendar.yaml."),
]


@app.callback()
def main() -> None:
    """Open Market Flow command-line tools."""


@app.command()
def version() -> None:
    """Print the Open Market Flow version."""
    typer.echo(__version__)


@config_app.command("validate")
def config_validate(config_dir: ConfigDirOption = None) -> None:
    """Validate config files and print their hashes."""
    try:
        cfg = load_config(config_dir)
    except ConfigError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        f"OK config_dir={cfg.config_dir} scoring={cfg.scoring_hash} "
        f"app={cfg.app_hash} calendar={cfg.calendar_hash}"
    )
    calendar = TradingCalendar(cfg.calendar, cfg.app.session)
    for warning in calendar.warnings_for(now_ist().date()):
        typer.echo(f"WARNING: {warning}", err=True)
    for warning in env_warnings(load_env()):
        typer.echo(f"WARNING: {warning}", err=True)


OutputOption = Annotated[
    Path | None, typer.Option("--output", "-o", help="Write to this file instead of stdout.")
]
CheckOption = Annotated[
    bool, typer.Option("--check", help="Exit 1 if --output differs from the rendered text.")
]


@app.command()
def methodology(
    config_dir: ConfigDirOption = None, output: OutputOption = None, check: CheckOption = False
) -> None:
    """Render docs/methodology.md from the current config."""
    try:
        cfg = load_config(config_dir)
    except ConfigError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    text = render_methodology(cfg.scoring, cfg.app)
    if check:
        if output is None:
            raise typer.BadParameter("--check requires --output")
        current = output.read_text(encoding="utf-8") if output.is_file() else ""
        if current != text:
            typer.echo(
                f"{output} is out of date. Regenerate with: uv run omf methodology --output {output}",
                err=True,
            )
            raise typer.Exit(code=1)
        typer.echo(f"{output} is up to date")
        return
    if output is None:
        typer.echo(text, nl=False)
    else:
        output.write_text(text, encoding="utf-8")
        typer.echo(f"Wrote {output}")


@app.command()
def prepare(
    config_dir: ConfigDirOption = None,
    session_date: Annotated[
        str | None, typer.Option("--date", help="Session date YYYY-MM-DD (default: today, IST).")
    ] = None,
    refresh_history: Annotated[
        bool, typer.Option("--refresh-history", help="Re-download the whole daily-history window.")
    ] = False,
) -> None:
    """Pre-market job: F&O universe, daily history, ADR and day context for one session."""
    try:
        d = date.fromisoformat(session_date) if session_date else now_ist().date()
    except ValueError:
        raise typer.BadParameter("--date must be YYYY-MM-DD") from None
    try:
        env = load_env()
        for warning in env_warnings(env):
            typer.echo(f"WARNING: {warning}", err=True)
        cfg = load_config(config_dir, env)
        prepared, path = asyncio.run(run_prepare(cfg, env, d, refresh_history=refresh_history))
    except (ConfigError, NotATradingDayError, AdapterError) as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    no_adr = sum(1 for ctx in prepared.day_context.values() if ctx.adr is None)
    typer.echo(
        f"Prepared {d.isoformat()}: {len(prepared.universe)} stocks, {no_adr} without ADR, wrote {path}"
    )
    for warning in prepared.warnings:
        typer.echo(f"WARNING: {warning}", err=True)


@app.command("backfill-day")
def backfill_day_command(
    session_date: Annotated[
        str | None,
        typer.Argument(help="Session to rebuild, YYYY-MM-DD (default: the latest finished session)."),
    ] = None,
    config_dir: ConfigDirOption = None,
    force: Annotated[
        bool, typer.Option("--force", help="Rebuild a day that was already backfilled.")
    ] = False,
) -> None:
    """Rebuild a finished session from the broker's 1-minute history so it can be viewed and replayed."""
    from omf.runtime.backfill_day import BackfillDayError, run_backfill_day

    try:
        d = date.fromisoformat(session_date) if session_date else None
    except ValueError:
        raise typer.BadParameter("use YYYY-MM-DD") from None
    try:
        env = load_env()
        for warning in env_warnings(env):
            typer.echo(f"WARNING: {warning}", err=True)
        cfg = load_config(config_dir, env)
        result = asyncio.run(run_backfill_day(cfg, env, d, force=force))
    except (ConfigError, BackfillDayError, NotATradingDayError, AdapterError) as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(
        f"Backfilled {result.day_dir.name}: {result.minutes} minutes, {result.stocks} stocks -> {result.day_dir}"
    )
    for warning in result.warnings:
        typer.echo(f"WARNING: {warning}", err=True)
    typer.echo("Restart the app (docker compose restart backend) to show it as the closing board.")


@app.command("verify-recording")
def verify_recording_command(
    session_date: Annotated[str, typer.Argument(help="Recorded date, YYYY-MM-DD.")],
    config_dir: ConfigDirOption = None,
    recordings_dir: Annotated[
        Path | None, typer.Option("--recordings-dir", help="Override paths.recordings_dir from app.yaml.")
    ] = None,
) -> None:
    """Rebuild a recorded session from its ticks and check every snapshot is byte-identical."""
    try:
        d = date_type.fromisoformat(session_date)
    except ValueError as exc:
        raise typer.BadParameter("use YYYY-MM-DD") from exc
    if recordings_dir is None:
        cfg = load_config(config_dir)
        recordings_dir = cfg.resolve_path(cfg.app.paths.recordings_dir)
    day_dir = RecordingPaths.for_date(recordings_dir, d).day_dir
    if not day_dir.is_dir():
        typer.echo(f"No recording for {d.isoformat()} in {recordings_dir}", err=True)
        raise typer.Exit(code=1)
    try:
        result = verify_recording(day_dir)
    except RecomputeError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    if result.ok:
        typer.echo(f"OK: {result.recorded} minutes identical")
        return
    where = f"{result.first_mismatch:%H:%M}" if result.first_mismatch else "end of session"
    typer.echo(
        f"MISMATCH at {where} (recorded {result.recorded} minutes, recomputed {result.recomputed})", err=True
    )
    raise typer.Exit(code=1)


@app.command()
def serve(
    host: Annotated[
        str | None, typer.Option("--host", help="Bind address (default: server.host from app.yaml).")
    ] = None,
    port: Annotated[
        int | None, typer.Option("--port", help="Port (default: server.port from app.yaml).")
    ] = None,
    config_dir: ConfigDirOption = None,
    dev_cors: Annotated[bool, typer.Option("--dev-cors", help="Allow the Vite dev server origin.")] = False,
) -> None:
    """Run the Open Market Flow API (and the built frontend, if present)."""
    import uvicorn

    from omf.api.app import create_app
    from omf.api.security import BindRefused, check_bind

    env = load_env()
    for warning in env_warnings(env):
        typer.echo(f"WARNING: {warning}", err=True)
    try:
        cfg = load_config(config_dir, env=env)
    except ConfigError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=1) from exc
    server = cfg.app.server
    bind_host = host or server.host
    bind_port = port or server.port
    try:
        check_bind(bind_host, server)
    except BindRefused as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    application = create_app(cfg, env, dev_cors=dev_cors)
    uvicorn.run(
        application,
        host=bind_host,
        port=bind_port,
        log_level="info",
        proxy_headers=server.behind_proxy,
        forwarded_allow_ips="*" if server.behind_proxy else None,
        timeout_graceful_shutdown=5,
    )
