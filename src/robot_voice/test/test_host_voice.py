"""Test host voice bridge command-line configuration."""

from pathlib import Path

from robot_voice.host_voice import _arguments


def test_arguments_accept_run_ps1_bridge_options(monkeypatch) -> None:
    """Accept the plant database and Docker image passed by run.ps1."""
    monkeypatch.setattr(
        'sys.argv',
        ['host_voice', '--plants-db', 'plants.json', '--image', 'dogzilla:test'],
    )

    args = _arguments()

    assert args.plants_db == Path('plants.json')
    assert args.image == 'dogzilla:test'
