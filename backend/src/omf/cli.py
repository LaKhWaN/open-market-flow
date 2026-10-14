"""Command-line entry point: `uv run omf --help`."""

import typer

from omf import __version__

app = typer.Typer(no_args_is_help=True, help="Open Market Flow command-line tools.")


@app.callback()
def main() -> None:
    """Open Market Flow command-line tools."""


@app.command()
def version() -> None:
    """Print the Open Market Flow version."""
    typer.echo(__version__)
