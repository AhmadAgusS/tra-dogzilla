"""Load the surveyed stops and plant descriptions."""

from collections.abc import Mapping
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from types import MappingProxyType


class PlantsDbError(ValueError):
    """Report invalid data with its field path."""


@dataclass(frozen=True)
class Pose2D:
    """Represent a stop in map coordinates."""

    x: float
    y: float
    yaw: float


@dataclass(frozen=True)
class Narration:
    """Hold the four educational fields."""

    scientific_name: str
    growing_requirements: str
    harvest_period: str
    benefits: str


@dataclass(frozen=True)
class Plant:
    """Describe a named destination."""

    key: str
    display_name: str
    pose: Pose2D
    aliases: tuple[str, ...]
    narration: Narration


@dataclass(frozen=True)
class TourStop:
    """Describe one waypoint on the guided route."""

    name: str
    pose: Pose2D
    narration: str


@dataclass(frozen=True)
class PlantsDb:
    """Keep validated map and route data together."""

    frame_id: str
    plants: Mapping[str, Plant]
    tour_route: tuple[TourStop, ...]


def normalize_key(text: str) -> str:
    """Normalize an intent key before lookup."""
    return re.sub(r'[\s-]+', '_', text.strip().lower())


def _object(value: object, path: str, required: tuple, optional: tuple = ()) -> dict:
    if not isinstance(value, dict):
        raise PlantsDbError(f'{path}: harus objek')
    for key in required:
        if key not in value:
            raise PlantsDbError(f'{path}.{key}: wajib diisi')
    for key in value:
        if key not in required + optional:
            raise PlantsDbError(f'{path}.{key}: field tidak dikenal')
    return value


def _text(value: object, path: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise PlantsDbError(f'{path}: harus teks' + ('' if allow_empty else ' tak kosong'))
    return value


def _list(value: object, path: str) -> list:
    if not isinstance(value, list):
        raise PlantsDbError(f'{path}: harus daftar')
    return value


def _pose(value: object, path: str) -> Pose2D:
    fields = ('x', 'y', 'yaw')
    data = _object(value, path, fields)
    numbers = []
    for key in fields:
        number = data[key]
        if type(number) not in (int, float):
            raise PlantsDbError(f'{path}.{key}: harus angka')
        try:
            finite = math.isfinite(number)
        except OverflowError:
            finite = False
        if not finite:
            raise PlantsDbError(f'{path}.{key}: harus angka hingga')
        numbers.append(float(number))
    return Pose2D(*numbers)


def _plant(key: str, value: object) -> Plant:
    path = f'plants.{key}'
    if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', key):
        raise PlantsDbError(f'{path}: kunci tanaman tidak valid')
    data = _object(value, path, ('display_name', 'pose', 'narration'), ('aliases',))
    fields = ('scientific_name', 'growing_requirements', 'harvest_period', 'benefits')
    script = _object(data['narration'], f'{path}.narration', fields)
    aliases = _list(data.get('aliases', []), f'{path}.aliases')
    return Plant(
        key, _text(data['display_name'], f'{path}.display_name'),
        _pose(data['pose'], f'{path}.pose'),
        tuple(_text(a, f'{path}.aliases[{i}]') for i, a in enumerate(aliases)),
        Narration(**{k: _text(script[k], f'{path}.narration.{k}') for k in fields}),
    )


def parse_plants_db(data: dict) -> PlantsDb:
    """Validate version one and construct immutable records."""
    _object(data, 'db', ('schema_version', 'frame_id', 'plants'), ('description', 'tour_route'))
    if type(data['schema_version']) is not int or data['schema_version'] != 1:
        raise PlantsDbError('schema_version: harus 1')
    frame = _text(data['frame_id'], 'frame_id')
    entries = data['plants']
    if not isinstance(entries, dict) or not entries:
        raise PlantsDbError('plants: harus objek tak kosong')
    plants = {key: _plant(key, value) for key, value in entries.items()}
    route = []
    for i, item in enumerate(_list(data.get('tour_route', []), 'tour_route')):
        path = f'tour_route[{i}]'
        stop = _object(item, path, ('name', 'pose', 'narration'))
        route.append(TourStop(
            _text(stop['name'], f'{path}.name'), _pose(stop['pose'], f'{path}.pose'),
            _text(stop['narration'], f'{path}.narration', allow_empty=True),
        ))
    return PlantsDb(frame, MappingProxyType(plants), tuple(route))


def load_plants_db(path: str | Path) -> PlantsDb:
    """Read UTF-8 JSON and identify read or parsing failures."""
    try:
        return parse_plants_db(json.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PlantsDbError(f'{path}: {exc}') from exc
