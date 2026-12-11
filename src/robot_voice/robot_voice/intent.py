"""Resolve recognized speech to plant keys understood by the master node."""

import json
from pathlib import Path
import re
import unicodedata


def normalize_text(text: str) -> str:
    """Normalize speech for matching while keeping Indonesian characters."""
    normalized = unicodedata.normalize('NFKD', text.casefold())
    normalized = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ' '.join(re.findall(r'[\w]+', normalized, flags=re.UNICODE))


def load_aliases(path: str | Path) -> dict[str, tuple[str, ...]]:
    """Load plant keys and aliases from the shared plants database JSON."""
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    plants = data.get('plants')
    if not isinstance(plants, dict) or not plants:
        raise ValueError('plants database must contain a non-empty plants object')

    aliases = {}
    for key, plant in plants.items():
        if not isinstance(key, str) or not isinstance(plant, dict):
            raise ValueError('each plant must have a string key and object value')
        candidates = [key.replace('_', ' '), plant.get('display_name', '')]
        plant_aliases = plant.get('aliases', [])
        if not isinstance(plant_aliases, list) or any(
            not isinstance(alias, str) for alias in plant_aliases
        ):
            raise ValueError(f'plants.{key}.aliases must be a list of strings')
        candidates.extend(plant_aliases)
        normalized = tuple(dict.fromkeys(
            value for value in (normalize_text(item) for item in candidates)
            if value
        ))
        aliases[key] = normalized
    return aliases


def contains_wake_word(text: str, wake_words: tuple[str, ...]) -> bool:
    """Return whether recognized speech contains a configured wake phrase."""
    normalized = f' {normalize_text(text)} '
    return any(
        f' {phrase} ' in normalized
        for phrase in (normalize_text(word) for word in wake_words)
        if phrase
    )


def resolve_intent(
    text: str,
    aliases: dict[str, tuple[str, ...]],
    stop_keywords: tuple[str, ...] = ('berhenti', 'stop'),
) -> str | None:
    """Return a canonical plant key or ``berhenti`` for a stop request."""
    normalized = normalize_text(text)
    if not normalized:
        return None

    words = f' {normalized} '
    if any(f' {normalize_text(keyword)} ' in words for keyword in stop_keywords):
        return 'berhenti'

    matches = [
        (len(alias.split()), len(alias), key)
        for key, candidates in aliases.items()
        for alias in candidates
        if f' {alias} ' in words
    ]
    if not matches:
        return None
    return max(matches)[2]
