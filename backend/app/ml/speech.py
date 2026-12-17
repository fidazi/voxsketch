from functools import lru_cache
import logging
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Lock
from typing import Protocol
import wave

from app.core.audio_errors import AudioProcessingError
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class SpeechService(Protocol):
    def transcribe(self, audio_path: Path) -> str:
        ...


class MockSpeechService:
    def transcribe(self, audio_path: Path) -> str:
        if not audio_path.is_file():
            raise FileNotFoundError("Recording is unavailable")

        return (
            "The person was a young man with an oval face, short black hair, "
            "brown eyes, thick eyebrows, a broad nose and a short beard."
        )


class WhisperSpeechService:
    def __init__(self) -> None:
        self._model = None
        self._processor = None
        self._lock = Lock()

    def load_model(self) -> None:
        """Load once; diagnostics and transcription share the same loader."""
        with self._lock:
            self._load_model()

    def _load_model(self) -> None:
        if self._model is not None:
            return
        settings = get_settings()
        try:
            import torch
            from transformers import WhisperForConditionalGeneration, WhisperProcessor

            logger.info(
                "[Whisper] Backend=transformers model=%s device=%s precision=float32",
                settings.whisper_model, settings.whisper_device,
            )
            if settings.whisper_compute_type != "float32":
                logger.warning("[Whisper] Legacy WHISPER_COMPUTE_TYPE=%s ignored; using float32",
                               settings.whisper_compute_type)
            model_id = settings.whisper_model
            if model_id in {
                "tiny", "tiny.en", "base", "base.en", "small", "small.en",
                "medium", "medium.en", "large", "large-v2", "large-v3", "large-v3-turbo",
            }:
                model_id = f"openai/whisper-{model_id}"
            processor = WhisperProcessor.from_pretrained(model_id)
            model = WhisperForConditionalGeneration.from_pretrained(
                model_id, torch_dtype=torch.float32, use_safetensors=True,
            ).to(settings.whisper_device)
            model.eval()
            self._processor = processor
            self._model = model
        except Exception as error:
            logger.exception("[Whisper] Model load failed (%s): %s", type(error).__name__, error)
            raise AudioProcessingError(
                "WHISPER_MODEL_LOAD_FAILED",
                "Whisper could not be loaded. Check the model, device, and installation; see server logs for the underlying error.",
                status_code=503,
            ) from error

    @staticmethod
    def _read_wav(audio_path: Path):
        """Read our normalized PCM WAV without PyAV or a second FFmpeg call."""
        import numpy as np

        with wave.open(str(audio_path), "rb") as audio:
            if (audio.getnchannels(), audio.getframerate(), audio.getsampwidth()) != (1, 16000, 2):
                raise ValueError("Expected mono 16 kHz signed 16-bit PCM WAV")
            frames = audio.readframes(audio.getnframes())
        return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0

    def transcribe(self, audio_path: Path) -> str:
        settings = get_settings()

        if not audio_path.is_file():
            raise AudioProcessingError(
                "TEMP_FILE_ERROR",
                "Uploaded recording is no longer available.",
                status_code=503,
            )

        # Convert browser-recorded audio into a Whisper-friendly WAV file.
        normalized_path = self._normalize(audio_path)

        try:
            with self._lock:
                self._load_model()

                logger.info(
                    "[Whisper] Transcription started"
                )

                import torch

                options: dict[str, object] = {
                    "task": "transcribe",
                    "num_beams": 5,
                    "return_timestamps": True,
                }

                if settings.whisper_language:
                    options["language"] = settings.whisper_language

                inputs = self._processor(
                    self._read_wav(normalized_path), sampling_rate=16000,
                    return_tensors="pt", return_attention_mask=True,
                    truncation=False, padding="max_length",
                )
                # Timestamp generation enables Whisper's native long-form decoding;
                # do not silently truncate recordings at the 30-second window.
                with torch.inference_mode():
                    tokens = self._model.generate(
                        input_features=inputs.input_features.to(settings.whisper_device, dtype=torch.float32),
                        attention_mask=inputs.attention_mask.to(settings.whisper_device),
                        **options,
                    )
                text = self._processor.batch_decode(tokens, skip_special_tokens=True)[0].strip()

                logger.info(
                    "[Whisper] Transcription completed"
                )

                logger.info(
                    "[Whisper] Transcript length: %d",
                    len(text),
                )

                return text

        except AudioProcessingError:
            raise

        except Exception as error:
            logger.exception(
                "[Whisper] Transcription failed (%s): %s", type(error).__name__, error
            )

            raise AudioProcessingError(
                "WHISPER_TRANSCRIPTION_FAILED",
                (
                    "Whisper could not transcribe "
                    "the normalized recording."
                ),
                status_code=503,
            ) from error

        finally:
            normalized_path.unlink(missing_ok=True)

    @staticmethod
    def _normalize(audio_path: Path) -> Path:
        """
        Convert browser-recorded audio into
        mono 16 kHz PCM WAV for Whisper.
        """

        settings = get_settings()

        executable = shutil.which(
            settings.ffmpeg_binary
        )

        if not executable:
            logger.error(
                "[Audio] FFmpeg executable not found: %s",
                settings.ffmpeg_binary,
            )

            raise AudioProcessingError(
                "FFMPEG_NOT_FOUND",
                (
                    "FFmpeg is required to convert browser recordings. "
                    "Install FFmpeg and add it to PATH."
                ),
                status_code=503,
            )

        handle = tempfile.NamedTemporaryFile(
            prefix="voxsketch-",
            suffix=".wav",
            delete=False,
        )

        normalized_path = Path(handle.name)

        # Required on Windows so FFmpeg can access the file.
        handle.close()

        command = [
            executable,
            "-nostdin",
            "-y",
            "-i",
            str(audio_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(normalized_path),
        ]

        logger.info(
            "[Audio] Temporary path: %s",
            normalized_path,
        )

        logger.info(
            "[Audio] FFmpeg conversion started"
        )

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=settings.ffmpeg_timeout_seconds,
                check=False,
            )

        except OSError as error:
            normalized_path.unlink(
                missing_ok=True
            )

            logger.exception(
                "[Audio] FFmpeg could not be started"
            )

            raise AudioProcessingError(
                "FFMPEG_NOT_FOUND",
                (
                    "FFmpeg could not be started. "
                    "Check its installation and PATH."
                ),
                status_code=503,
            ) from error

        except subprocess.TimeoutExpired as error:
            normalized_path.unlink(
                missing_ok=True
            )

            logger.exception(
                "[Audio] FFmpeg conversion timed out"
            )

            raise AudioProcessingError(
                "FFMPEG_CONVERSION_FAILED",
                "Audio conversion timed out.",
                status_code=422,
            ) from error

        if (
            result.returncode != 0
            or not normalized_path.is_file()
            or normalized_path.stat().st_size < 44
        ):
            normalized_path.unlink(
                missing_ok=True
            )

            logger.error(
                "[Audio] FFmpeg conversion failed "
                "(exit %s): %s",
                result.returncode,
                result.stderr[-4000:],
            )

            raise AudioProcessingError(
                "FFMPEG_CONVERSION_FAILED",
                (
                    "Audio conversion failed. "
                    "The recording may be corrupt or unsupported."
                ),
                status_code=422,
            )

        logger.info(
            "[Audio] FFmpeg conversion completed"
        )

        logger.info(
            "[Audio] Normalized WAV size: %d",
            normalized_path.stat().st_size,
        )

        return normalized_path


@lru_cache
def get_speech_service() -> SpeechService:
    if get_settings().mock_mode:
        return MockSpeechService()

    return WhisperSpeechService()
