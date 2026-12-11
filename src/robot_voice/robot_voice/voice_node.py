"""Capture speech, recognize it, and publish canonical plant requests."""

from pathlib import Path
import tempfile
from threading import Event, Thread

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from .asr import AsrError, SpeechRecognizer, record_utterance
from .intent import contains_wake_word, load_aliases, resolve_intent


class VoiceNode(Node):
    """Continuously listen and publish plant keys on ``/target_plant``."""

    def __init__(self) -> None:
        """Load parameters and start the single background audio worker."""
        super().__init__('voice_node')
        param = self.declare_parameter
        plants_db_path = param('plants_db_path', '').value
        if not plants_db_path:
            raise ValueError('plants_db_path parameter is required')
        self._aliases = load_aliases(plants_db_path)
        self._stop_keywords = tuple(param('stop_keywords', ['berhenti', 'stop']).value)
        self._wake_words = tuple(param(
            'wake_words', [
                'hi dogzilla', 'hai dogzilla', 'hey dogzilla',
                'hi dog zilla', 'hai dog zilla', 'hey dog zilla',
            ],
        ).value)
        topic = param('target_topic', '/target_plant').value
        self._mic_index = int(param('mic_index', -1).value)
        self._sample_rate = int(param('sample_rate', 16000).value)
        self._frame_ms = int(param('frame_ms', 30).value)
        self._silence_frames = int(param('silence_frames', 30).value)
        self._start_timeout_s = float(param('start_timeout_s', 8.0).value)
        self._max_recording_s = float(param('max_recording_s', 15.0).value)
        backend = 'online' if bool(param('use_oline_asr', False).value) else 'local'
        backend = param('asr_backend', '').value or backend
        self._recognizer = SpeechRecognizer(
            backend,
            language=param('language', 'id').value,
            local_model=param('local_model', 'small').value,
            online_url=param('online_asr_url', '').value,
            online_model=param('online_asr_model', 'whisper-1').value,
            api_key_env=param('online_api_key_env', 'OPENAI_API_KEY').value,
        )
        self._publisher = self.create_publisher(String, topic, 10)
        self._stop = Event()
        self._worker = Thread(target=self._listen_loop, name='voice-listener', daemon=True)
        self._worker.start()
        self.get_logger().info(
            f'Voice node listening: backend={backend}, topic={topic}, mic_index={self._mic_index}'
        )

    def _listen_loop(self) -> None:
        while not self._stop.is_set():
            try:
                with tempfile.TemporaryDirectory(prefix='robot_voice_') as temp_dir:
                    audio_path = Path(temp_dir) / 'utterance.wav'
                    recorded = record_utterance(
                        audio_path,
                        mic_index=self._mic_index,
                        sample_rate=self._sample_rate,
                        frame_ms=self._frame_ms,
                        silence_frames=self._silence_frames,
                        start_timeout_s=self._start_timeout_s,
                        max_recording_s=self._max_recording_s,
                        stop_event=self._stop,
                    )
                    if not recorded:
                        continue
                    transcript = self._recognizer.transcribe(audio_path)
                if self._stop.is_set():
                    return
                if not transcript:
                    self.get_logger().warning('ASR returned an empty transcript')
                    continue
                self.get_logger().info(f'ASR: {transcript}')
                if not contains_wake_word(transcript, self._wake_words):
                    self.get_logger().info('Wake phrase tidak terdeteksi; ucapan diabaikan.')
                    continue
                target = resolve_intent(transcript, self._aliases, self._stop_keywords)
                if target is None:
                    self.get_logger().info('Ucapan tidak cocok dengan alias tanaman mana pun.')
                    continue
                message = String()
                message.data = target
                self._publisher.publish(message)
                self.get_logger().info(f'Published target request: {target}')
            except AsrError as exc:
                self.get_logger().error(str(exc))
                self._stop.wait(2.0)
            except Exception as exc:
                self.get_logger().error(f'Voice processing failed: {exc}')
                self._stop.wait(2.0)

    def destroy_node(self):
        """Stop microphone capture before destroying ROS resources."""
        self._stop.set()
        if self._worker.is_alive():
            self._worker.join(timeout=3.0)
        return super().destroy_node()


def main(args=None) -> None:
    """Run the voice node until ROS shutdown."""
    rclpy.init(args=args)
    node = None
    try:
        node = VoiceNode()
        rclpy.spin(node)
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
