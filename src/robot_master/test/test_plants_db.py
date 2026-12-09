"""Validate the shipped example and field-level diagnostics."""

import json
from pathlib import Path

import pytest
from robot_master.plants_db import load_plants_db, normalize_key, parse_plants_db, PlantsDbError

EXAMPLE = Path(__file__).resolve().parents[2] / 'robot_bringup/config/plants_db.example.json'


def test_example() -> None:
    """Load the shared two-stop example."""
    db = load_plants_db(EXAMPLE)
    assert db.frame_id == 'map'
    assert set(db.plants) == {'cabai_rawit', 'tomat'}
    assert db.plants['cabai_rawit'].aliases == ('cabai rawit', 'cabe rawit', 'cabe')
    assert [stop.name for stop in db.tour_route] == ['titik_awal', 'titik_tengah']


@pytest.mark.parametrize('path,value', [
    ('plants.tomat.pose.x', 'one'),
    ('plants.tomat.pose.y', True),
    ('plants.tomat.pose.yaw', float('nan')),
    ('plants.tomat.pose.z', 1),
    ('plants.tomat.color', 'red'),
    ('plants.tomat.narration.color', 'red'),
    ('plants.BAD', {}),
    ('schema_version', 2),
    ('schema_version', True),
    ('frame_id', ' '),
    ('plants', {}),
])
def test_invalid(path: str, value: object) -> None:
    """Identify the offending key even when nested."""
    data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    parent = data
    *parts, key = path.split('.')
    for part in parts:
        parent = parent[part]
    parent[key] = value
    with pytest.raises(PlantsDbError) as error:
        parse_plants_db(data)
    assert path in str(error.value)


def test_missing_field() -> None:
    """Identify a missing required field."""
    data = json.loads(EXAMPLE.read_text(encoding='utf-8'))
    del data['plants']['tomat']['display_name']
    with pytest.raises(PlantsDbError, match=r'plants\.tomat\.display_name'):
        parse_plants_db(data)


@pytest.mark.parametrize('text', [' Cabai  Rawit ', 'cabai-rawit', 'CABAI -- rawit'])
def test_normalize(text: str) -> None:
    """Accept common word separators."""
    assert normalize_key(text) == 'cabai_rawit'
