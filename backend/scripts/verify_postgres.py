"""Mock workflow smoke check against configured PostgreSQL, rolled back in full."""
import io
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.database.session import engine, get_db
from app.main import app
from app.ml.image_generation import get_image_service
from app.ml.speech import get_speech_service


def verify() -> None:
    if engine.dialect.name != "postgresql":
        raise RuntimeError("This check expects PostgreSQL")
    settings = get_settings()
    old_root, old_mock = settings.storage_root, settings.mock_mode
    with TemporaryDirectory(prefix="voxsketch-postgres-check-") as folder, engine.connect() as connection:
        transaction = connection.begin()
        db = Session(bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
        settings.storage_root, settings.mock_mode = folder, True
        get_speech_service.cache_clear()
        get_image_service.cache_clear()
        app.dependency_overrides[get_db] = lambda: db
        try:
            with TestClient(app) as client:
                created = client.post("/api/sessions", json={})
                assert created.status_code == 201
                base = "/api/sessions/" + created.json()["id"]
                audio = io.BytesIO()
                with wave.open(audio, "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(b"\0\0" * 1600)
                recording = client.post(base + "/recordings", files={"file": ("voice.wav", audio.getvalue(), "audio/wav")})
                assert recording.status_code == 201
                transcript = client.post(base + "/recordings/" + recording.json()["id"] + "/transcribe")
                assert transcript.status_code == 200
                assert client.post(base + "/extract-attributes").status_code == 409
                assert client.post(base + "/transcripts/" + transcript.json()["id"] + "/confirm").status_code == 200
                assert client.post(base + "/extract-attributes").status_code == 200
                assert client.post(base + "/attributes/confirm").status_code == 200
                image = client.post(base + "/generate")
                assert image.status_code == 201
                assert image.json()["version_number"] == 1
                assert client.get("/api" + image.json()["image_url"]).content.startswith(b"\x89PNG")
                print("PostgreSQL mock workflow passed: upload, transcription, review gates, extraction, generation, image serving.")
        finally:
            db.close()
            transaction.rollback()
            app.dependency_overrides.pop(get_db, None)
            settings.storage_root, settings.mock_mode = old_root, old_mock
            get_speech_service.cache_clear()
            get_image_service.cache_clear()
    print("All smoke-test rows rolled back; temporary files removed.")


if __name__ == "__main__":
    verify()
