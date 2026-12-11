"""Capture host microphone audio and forward recognized intents into Docker."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time
from threading import Event

from .asr import AsrError, SpeechRecognizer, record_utterance
from .intent import contains_wake_word, load_aliases, resolve_intent


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plants-db', type=Path, required=True)
    parser.add_argument('--image', required=True)
    parser.add_argument('--backend', choices=('local', 'online'), default='local')
    parser.add_argument('--model', default='tiny')
    parser.add_argument('--language', default='id')
    parser.add_argument('--online-url', default='')
    parser.add_argument('--online-model', default='whisper-1')
    parser.add_argument('--api-key-env', default='OPENAI_API_KEY')
    parser.add_argument('--mic-index', type=int, default=-1)
    parser.add_argument('--sample-rate', type=int, default=16000)
    parser.add_argument('--silence-frames', type=int, default=30)
    parser.add_argument('--start-timeout-s', type=float, default=8.0)
    parser.add_argument('--max-recording-s', type=float, default=15.0)
    parser.add_argument('--wake-words', nargs='+', default=[
        'hi dogzilla', 'hai dogzilla', 'hey dogzilla',
        'hi dog zilla', 'hai dog zilla', 'hey dog zilla',
    ])
    return parser.parse_args()


def _publish_target(image: str, target: str) -> None:
    message = json.dumps({'data': target}, ensure_ascii=False)
    subprocess.run([
        'docker', 'run', '--rm', '--network', 'host', '--ipc', 'host', image,
        'ros2', 'topic', 'pub', '--once', '/target_plant',
        'std_msgs/msg/String', message,
    ], check=True)


def main() -> None:
    """Listen on the host so Docker Desktop does not need microphone passthrough."""
    args = _arguments()
    aliases = load_aliases(args.plants_db)
    recognizer = SpeechRecognizer(
        args.backend,
        language=args.language,
        local_model=args.model,
        online_url=args.online_url,
        online_model=args.online_model,
        api_key_env=args.api_key_env,
    )
    stop_event = Event()
    print('Dogzilla voice aktif. Ucapkan "Hi Dogzilla" lalu nama tanaman. Ctrl+C untuk berhenti.')
    try:
        while True:
            try:
                with tempfile.TemporaryDirectory(prefix='dogzilla_voice_') as temp_dir:
                    wav_path = Path(temp_dir) / 'utterance.wav'
                    if not record_utterance(
                        wav_path,
                        mic_index=args.mic_index,
                        sample_rate=args.sample_rate,
                        silence_frames=args.silence_frames,
                        start_timeout_s=args.start_timeout_s,
                        max_recording_s=args.max_recording_s,
                        stop_event=stop_event,
                    ):
                        continue
                    transcript = recognizer.transcribe(wav_path)
                if not transcript:
                    continue
                print(f'Terdengar: {transcript}')
                if not contains_wake_word(transcript, tuple(args.wake_words)):
                    print('Wake phrase tidak ada; abaikan.')
                    continue
                target = resolve_intent(transcript, aliases)
                if target is None:
                    print('Nama tanaman tidak dikenali. Coba sebutkan nama tanaman di database.')
                    continue
                _publish_target(args.image, target)
                print(f'Permintaan terkirim: {target}')
            except AsrError as exc:
                print(f'Voice error: {exc}')
                time.sleep(2.0)
            except subprocess.CalledProcessError as exc:
                print(f'Gagal mengirim ke ROS dalam Docker (exit {exc.returncode}).')
    except KeyboardInterrupt:
        print('\nVoice listener berhenti.')
