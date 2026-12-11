"""Audio capture and configurable online/offline speech recognition."""

from collections import deque
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
import wave


class AsrError(RuntimeError):
    """Describe recording or speech-recognition failures."""


def record_utterance(
    output_path: str | Path,
    *,
    mic_index: int = -1,
    sample_rate: int = 16000,
    frame_ms: int = 30,
    silence_frames: int = 30,
    start_timeout_s: float = 8.0,
    max_recording_s: float = 15.0,
    stop_event=None,
) -> bool:
    """Record one VAD-delimited utterance and save mono PCM WAV audio.

    An 8-second listen timeout avoids waiting forever for a wake-free
    turn-taking loop. Thirty 30-ms silence frames end a phrase after 900 ms.
    """
    try:
        import pyaudio
        import webrtcvad
    except ImportError as exc:
        raise AsrError('microphone needs the pyaudio and webrtcvad packages') from exc

    if sample_rate not in (8000, 16000, 32000, 48000):
        raise ValueError('sample_rate must be 8000, 16000, 32000, or 48000')
    if frame_ms not in (10, 20, 30):
        raise ValueError('frame_ms must be 10, 20, or 30')
    if silence_frames < 1:
        raise ValueError('silence_frames must be positive')
    if start_timeout_s <= 0 or max_recording_s <= 0:
        raise ValueError('recording timeouts must be positive')

    frame_bytes = int(sample_rate * frame_ms / 1000)
    vad = webrtcvad.Vad(2)
    audio = pyaudio.PyAudio()
    stream = None
    try:
        kwargs = {
            'format': pyaudio.paInt16,
            'channels': 1,
            'rate': sample_rate,
            'input': True,
            'frames_per_buffer': frame_bytes,
        }
        if mic_index >= 0:
            kwargs['input_device_index'] = mic_index
        stream = audio.open(**kwargs)
        pre_roll = deque(maxlen=max(1, 300 // frame_ms))
        frames = []
        speaking = False
        silent_count = 0
        total_frames = 0
        max_frames = int(max_recording_s * 1000 / frame_ms)
        wait_frames = int(start_timeout_s * 1000 / frame_ms)

        while total_frames < max_frames:
            if stop_event is not None and stop_event.is_set():
                return False
            if not speaking and total_frames >= wait_frames:
                return False
            try:
                frame = stream.read(frame_bytes, exception_on_overflow=False)
            except Exception as exc:
                raise AsrError(f'microphone read failed: {exc}') from exc
            total_frames += 1
            try:
                is_speech = vad.is_speech(frame, sample_rate)
            except (ValueError, TypeError) as exc:
                raise AsrError(f'invalid audio frame from microphone: {exc}') from exc

            if is_speech:
                if not speaking:
                    frames.extend(pre_roll)
                    speaking = True
                frames.append(frame)
                silent_count = 0
            elif speaking:
                frames.append(frame)
                silent_count += 1
                if silent_count >= silence_frames:
                    del frames[-silence_frames:]
                    break
            else:
                pre_roll.append(frame)

        if not frames:
            return False
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(audio.get_sample_size(pyaudio.paInt16))
            wav.setframerate(sample_rate)
            wav.writeframes(b''.join(frames))
        return True
    finally:
        if stream is not None:
            try:
                stream.stop_stream()
            finally:
                try:
                    stream.close()
                finally:
                    audio.terminate()
        else:
            audio.terminate()


class SpeechRecognizer:
    """Provide local faster-whisper and OpenAI-compatible online ASR."""

    def __init__(
        self,
        backend: str,
        *,
        language: str = 'id',
        local_model: str = 'small',
        online_url: str = '',
        online_model: str = 'whisper-1',
        api_key_env: str = 'OPENAI_API_KEY',
    ) -> None:
        if backend not in ('local', 'online'):
            raise ValueError("asr_backend must be 'local' or 'online'")
        self.backend = backend
        self.language = language or None
        self.local_model = local_model
        self.online_url = online_url
        self.online_model = online_model
        self.api_key = os.environ.get(api_key_env, '')
        self._model = None

    def transcribe(self, wav_path: str | Path) -> str:
        """Return a trimmed transcript, or raise ``AsrError``."""
        if self.backend == 'local':
            return self._transcribe_local(wav_path)
        return self._transcribe_online(wav_path)

    def _transcribe_local(self, wav_path: str | Path) -> str:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise AsrError(
                'local ASR needs faster-whisper; install it on the robot first'
            ) from exc
        if self._model is None:
            try:
                self._model = WhisperModel(self.local_model, device='cpu', compute_type='int8')
            except Exception as exc:
                raise AsrError(f'cannot load faster-whisper model: {exc}') from exc
        try:
            segments, _ = self._model.transcribe(
                str(wav_path), language=self.language, vad_filter=True,
            )
            return ' '.join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            raise AsrError(f'local ASR failed: {exc}') from exc

    def _transcribe_online(self, wav_path: str | Path) -> str:
        if not self.online_url:
            raise AsrError('online ASR requires online_asr_url configuration')
        boundary = 'robot-voice-asr-boundary'
        path = Path(wav_path)
        fields = {'model': self.online_model}
        if self.language:
            fields['language'] = self.language
        body = bytearray()
        for name, value in fields.items():
            body.extend(f'--{boundary}\r\n'.encode())
            body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
            body.extend(value.encode())
            body.extend(b'\r\n')
        body.extend(f'--{boundary}\r\n'.encode())
        body.extend(
            f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'.encode()
        )
        body.extend(b'Content-Type: audio/wav\r\n\r\n')
        body.extend(path.read_bytes())
        body.extend(f'\r\n--{boundary}--\r\n'.encode())
        headers = {'Content-Type': f'multipart/form-data; boundary={boundary}'}
        if self.api_key:
            headers['Authorization'] = f'Bearer {self.api_key}'
        request = urllib.request.Request(
            self.online_url, data=bytes(body), headers=headers, method='POST',
        )
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                result = json.loads(response.read().decode('utf-8'))
        except (
            urllib.error.URLError, TimeoutError, OSError, UnicodeError, json.JSONDecodeError,
        ) as exc:
            raise AsrError(f'online ASR request failed: {exc}') from exc
        text = result.get('text') if isinstance(result, dict) else None
        if not isinstance(text, str):
            raise AsrError('online ASR response did not include a text field')
        return text.strip()
