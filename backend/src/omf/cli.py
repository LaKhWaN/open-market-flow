"""Command-line entry point: `uv run omf --help`."""

from pathlib import Path
from typing import Annotated

import typer

from omf import __version__
from omf.config.loader import ConfigError, load_config
from omf.market_calendar.calendar import TradingCalendar
from omf.methodology.generate import render_methodology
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
