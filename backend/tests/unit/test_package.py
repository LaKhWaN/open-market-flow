from typer.testing import CliRunner

from omf import __version__
from omf.cli import app


def test_version_constant() -> None:
    assert __version__ == "0.1.0"


def test_cli_version_command() -> None:
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "0.1.0"
