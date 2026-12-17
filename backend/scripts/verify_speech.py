"""Run from backend: python -m scripts.verify_speech path/to/recording.webm."""
import argparse
import logging
from pathlib import Path

from app.core.config import get_settings
from app.ml.speech import WhisperSpeechService


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify real local Whisper plus FFmpeg")
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    print(f"Local Whisper: model={settings.whisper_model}, device={settings.whisper_device}")
    # Explicitly use the real adapter even if the UI is configured for mock mode.
    transcript = WhisperSpeechService().transcribe(args.audio.resolve())
    print(f"Transcript: {transcript}")
    if not transcript:
        raise SystemExit("No speech detected; try a clear spoken recording.")


if __name__ == "__main__":
    main()
