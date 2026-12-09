"""Run the ROS pep257 checks when available."""

import pytest

lint = pytest.importorskip('ament_pep257.main')


def test_pep257() -> None:
    """Check package sources."""
    assert lint.main(argv=[]) == 0
