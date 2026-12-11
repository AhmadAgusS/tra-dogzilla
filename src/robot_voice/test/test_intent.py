"""Test speech intent normalization and matching without ROS dependencies."""

import json

from robot_voice.intent import load_aliases, normalize_text, resolve_intent


def test_normalize_text_removes_punctuation_and_accents() -> None:
    """Normalize Indonesian text before comparing intent aliases."""
    assert normalize_text('  TANAM, cabé rawit! ') == 'tanam cabe rawit'


def test_load_aliases_and_match_longest_alias(tmp_path) -> None:
    """Load aliases from the production plant DB shape and prefer specificity."""
    path = tmp_path / 'plants.json'
    path.write_text(json.dumps({
        'plants': {
            'cabai': {
                'display_name': 'cabai',
                'aliases': ['cabai'],
            },
            'cabai_rawit': {
                'display_name': 'cabai rawit',
                'aliases': ['cabe rawit'],
            },
        },
    }), encoding='utf-8')

    aliases = load_aliases(path)

    assert resolve_intent('antar saya ke cabe rawit', aliases) == 'cabai_rawit'


def test_unknown_empty_and_stop_intents() -> None:
    """Ignore unmatched phrases and map stop words to the master stop key."""
    aliases = {'tomat': ('tomat',)}

    assert resolve_intent('tolong carikan tanaman lain', aliases) is None
    assert resolve_intent('   ', aliases) is None
    assert resolve_intent('berhenti sekarang', aliases) == 'berhenti'
    assert resolve_intent('stop', aliases) == 'berhenti'
