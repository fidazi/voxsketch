from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Protocol

from app.core.config import get_settings


class SpeechService(Protocol):
    def transcribe(self, audio_path: Path) -> str: ...


class MockSpeechService:
    def transcribe(self, audio_path: Path) -> str:
        if not audio_path.is_file():
            raise FileNotFoundError("Recording is unavailable")
        return ("The person was a young man with an oval face, short black hair, "
                "brown eyes, thick eyebrows, a broad nose and a short beard.")


class WhisperSpeechService:
    def __init__(self) -> None:
        self._model = None
        self._lock = Lock()

    def transcribe(self, audio_path: Path) -> str:
        from faster_whisper import WhisperModel

        settings = get_settings()
        with self._lock:
            if self._model is None:
                self._model = WhisperModel(settings.whisper_model, device=settings.whisper_device,
                                           compute_type=settings.whisper_compute_type)
            segments, _ = self._model.transcribe(str(audio_path), vad_filter=True, beam_size=5)
            return " ".join(segment.text.strip() for segment in segments).strip()


@lru_cache
def get_speech_service() -> SpeechService:
    return MockSpeechService() if get_settings().mock_mode else WhisperSpeechService()
