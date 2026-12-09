"""Run the ROS flake8 checks when available."""

import pytest

lint = pytest.importorskip('ament_flake8.main')


def test_flake8() -> None:
    """Check package sources."""
    assert lint.main(argv=[]) == 0
