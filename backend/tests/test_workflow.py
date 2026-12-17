import io
import uuid
import wave

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models.entities import AuditLog, FacialAttribute, ImageVersion, Recording, Session, SessionStatus
from app.services.storage import resolve_session_file


def wav_bytes():
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 1600)
    return output.getvalue()


def new_session(client):
    response = client.post("/api/sessions", json={})
    assert response.status_code == 201
    return f'/api/sessions/{response.json()["id"]}'


def transcribed(client):
    base = new_session(client)
    recording = client.post(f"{base}/recordings", files={"file": ("voice.wav", wav_bytes(), "audio/wav")})
    assert recording.status_code == 201, recording.text
    assert "audio_path" not in recording.json()
    transcript = client.post(f'{base}/recordings/{recording.json()["id"]}/transcribe')
    assert transcript.status_code == 200, transcript.text
    return base, recording.json(), transcript.json()


def extracted(client):
    base, recording, transcript = transcribed(client)
    assert client.post(f'{base}/transcripts/{transcript["id"]}/confirm').status_code == 200
    attributes = client.post(f"{base}/extract-attributes")
    assert attributes.status_code == 200, attributes.text
    return base, recording, transcript, attributes.json()


def test_complete_mock_workflow(client):
    base, recording, transcript = transcribed(client)
    assert transcript["confirmed"] is False
    assert client.post(f"{base}/extract-attributes").status_code == 409
    tid = transcript["id"]
    text = "A young man with an oval face, short black hair, brown eyes, thick eyebrows, a broad nose and thin lips."
    edited = client.put(f"{base}/transcripts/{tid}", json={"corrected_text": text})
    assert edited.json()["corrected_text"] == text
    assert client.post(f"{base}/transcripts/{tid}/confirm").json()["confirmed"] is True
    response = client.post(f"{base}/extract-attributes")
    assert response.status_code == 200, response.text
    attributes = response.json()["attributes_json"]
    assert attributes["hair"]["color"] == "black"
    assert attributes["skin_tone"] is None
    assert attributes["lips"]["size"] == "thin"
    assert client.post(f"{base}/generate").status_code == 409
    saved = client.put(f"{base}/attributes", json={"attributes": attributes})
    assert saved.status_code == 200
    assert client.post(f"{base}/attributes/confirm").json()["confirmed"] is True
    generated = client.post(f"{base}/generate")
    assert generated.status_code == 201, generated.text
    image = generated.json()
    assert image["version_number"] == 1 and 0 <= image["seed"] < 2**31
    assert image["transcript"]["corrected_text"] == text
    assert image["attributes"] == attributes
    assert "image_path" not in image
    file = client.get("/api" + image["image_url"])
    assert file.status_code == 200 and file.content.startswith(b"\x89PNG")
    assert file.headers["content-type"] == "image/png"
    assert client.get(base).json()["status"] == "refining"
    assert client.post(f"{base}/generate").status_code == 409
    with SessionLocal() as db:
        stored = db.get(ImageVersion, uuid.UUID(image["id"]))
        assert resolve_session_file(stored.session_id, stored.image_path).is_file()
        assert stored.attribute_id is not None
        assert db.scalar(select(AuditLog).where(AuditLog.action == "image.generated")) is not None
    # Later transcript review never changes what the stored result says it used.
    client.put(f"{base}/transcripts/{tid}", json={"corrected_text": "An older woman with gray hair."})
    state = client.get(f"{base}/workflow").json()
    assert state["image"]["transcript"]["corrected_text"] == text
    assert state["attributes"] is None
    assert state["transcript"]["confirmed"] is False


@pytest.mark.parametrize("name,mime,content,expected", [
    ("voice.txt", "text/plain", b"hello", 415), ("voice.wav", "audio/wav", b"", 422),
    ("voice.wav", "audio/wav", b"not really audio", 415), ("voice.wav", "audio/webm", b"123", 415),
])
def test_reject_invalid_upload(client, name, mime, content, expected):
    base = new_session(client)
    assert client.post(f"{base}/recordings", files={"file": (name, content, mime)}).status_code == expected


def test_size_missing_file_and_missing_session(client, monkeypatch):
    base = new_session(client)
    monkeypatch.setattr(get_settings(), "max_audio_bytes", 20)
    assert client.post(f"{base}/recordings", files={"file": ("voice.wav", wav_bytes(), "audio/wav")}).status_code == 413
    assert client.post(f"{base}/recordings").status_code == 422
    assert client.post(f"/api/sessions/{uuid.uuid4()}/recordings", files={"file": ("voice.wav", wav_bytes(), "audio/wav")}).status_code == 404


def test_session_isolation(client):
    base, recording, transcript, attributes = extracted(client)
    other = new_session(client)
    rid, tid = recording["id"], transcript["id"]
    assert client.post(f"{other}/recordings/{rid}/transcribe").status_code == 404
    assert client.get(f"{other}/recordings/{rid}/file").status_code == 404
    assert client.put(f"{other}/transcripts/{tid}", json={"corrected_text": "A man"}).status_code == 404
    assert client.post(f"{other}/transcripts/{tid}/confirm").status_code == 404
    client.post(f"{base}/attributes/confirm")
    image = client.post(f"{base}/generate").json()
    assert client.get(f'{other}/images/{image["id"]}/file').status_code == 404
    assert client.get(f"{other}/attributes").json()["version_number"] == 0


def test_invalid_attributes_and_empty_transcript(client):
    base, _, transcript, attributes = extracted(client)
    assert client.put(f'{base}/transcripts/{transcript["id"]}', json={"corrected_text": "  "}).status_code == 422
    data = attributes["attributes_json"]
    data["hair"]["color"] = "rainbow"
    assert client.put(f"{base}/attributes", json={"attributes": data}).status_code == 422
    assert client.put(f"{base}/attributes", json={"attributes": {"invented": "field"}}).status_code == 422


def test_conflicts_require_explicit_resolution(client):
    base, _, transcript = transcribed(client)
    client.put(f'{base}/transcripts/{transcript["id"]}', json={"corrected_text": "He was bald with long hair."})
    client.post(f'{base}/transcripts/{transcript["id"]}/confirm')
    result = client.post(f"{base}/extract-attributes").json()
    assert result["conflicts"]
    assert result["attributes_json"]["hair"]["length"] is None
    assert client.post(f"{base}/attributes/confirm").status_code == 409
    data = result["attributes_json"]
    data["hair"]["length"] = "bald"
    client.put(f"{base}/attributes", json={"attributes": data, "resolve_conflicts": True})
    assert client.post(f"{base}/attributes/confirm").status_code == 200


def test_new_recording_invalidates_review(client):
    base, recording, _, _ = extracted(client)
    client.post(f"{base}/attributes/confirm")
    client.post(f"{base}/recordings", files={"file": ("new.wav", wav_bytes(), "audio/wav")})
    assert client.post(f"{base}/generate").status_code == 409
    assert client.post(f'{base}/recordings/{recording["id"]}/transcribe').status_code == 409
    assert client.get(f"{base}/workflow").json()["transcript"] is None


def test_attribute_edit_invalidates_confirmation(client):
    base, _, _, attributes = extracted(client)
    client.post(f"{base}/attributes/confirm")
    client.put(f"{base}/attributes", json={"attributes": attributes["attributes_json"]})
    assert client.post(f"{base}/generate").status_code == 409


def test_generation_failure_allows_retry(client, monkeypatch):
    from app.services import workflow
    base, _, _, _ = extracted(client)
    client.post(f"{base}/attributes/confirm")
    class BrokenImage:
        def generate(self, *args):
            raise RuntimeError("private internal error")
    with monkeypatch.context() as patch:
        patch.setattr(workflow, "get_image_service", lambda: BrokenImage())
        response = client.post(f"{base}/generate")
        assert response.status_code == 503
        assert "private" not in response.text
        assert client.get(base).json()["status"] == "attributes_review"
    assert client.post(f"{base}/generate").status_code == 201


def test_speech_failure_and_no_speech(client, monkeypatch):
    from app.services import workflow
    base = new_session(client)
    recording = client.post(f"{base}/recordings", files={"file": ("voice.wav", wav_bytes(), "audio/wav")}).json()
    class Speech:
        def transcribe(self, path):
            return ""
    monkeypatch.setattr(workflow, "get_speech_service", lambda: Speech())
    no_speech = client.post(f'{base}/recordings/{recording["id"]}/transcribe')
    assert no_speech.status_code == 422
    assert no_speech.json()["error"] == "NO_SPEECH_DETECTED"
    def fail(self, path):
        raise RuntimeError("model not installed")
    monkeypatch.setattr(Speech, "transcribe", fail)
    failed = client.post(f'{base}/recordings/{recording["id"]}/transcribe')
    assert failed.status_code == 503
    assert failed.json()["error"] == "WHISPER_TRANSCRIPTION_FAILED"


def test_path_traversal_rejected(client):
    from fastapi import HTTPException
    session = uuid.uuid4()
    for path in ["../.env", "C:/Windows/system.ini", f"sessions/{uuid.uuid4()}/images/test.png"]:
        with pytest.raises(HTTPException):
            resolve_session_file(session, path)


def test_empty_attributes_cannot_confirm(client):
    base, _, _, _ = extracted(client)
    client.put(f"{base}/attributes", json={"attributes": {}})
    assert client.post(f"{base}/attributes/confirm").status_code == 422


def test_generation_blocks_mutation(client):
    base, _, _, attributes = extracted(client)
    with SessionLocal() as db:
        session = db.get(Session, uuid.UUID(base.rsplit("/", 1)[1]))
        session.status = SessionStatus.GENERATING
        db.commit()
    assert client.put(f"{base}/attributes", json={"attributes": attributes["attributes_json"]}).status_code == 409


def test_foundation_preserved(client):
    base = new_session(client)
    sid = uuid.UUID(base.rsplit("/", 1)[1])
    with SessionLocal() as db:
        row = db.scalar(select(FacialAttribute).where(FacialAttribute.session_id == sid))
        assert row.version_number == 0 and row.attributes_json == {}
        assert (get_settings().storage_path / "sessions" / str(sid) / "audio").is_dir()


def test_exclusive_storage_never_removes_existing_file(client, monkeypatch):
    from app.services import storage
    session = uuid.uuid4()
    filename = uuid.uuid4()
    monkeypatch.setattr(storage.uuid, "uuid4", lambda: filename)
    path = storage.save_bytes(session, "images", "png", b"original")
    with pytest.raises(FileExistsError):
        storage.save_bytes(session, "images", "png", b"replacement")
    assert storage.resolve_session_file(session, path).read_bytes() == b"original"


def test_ai_endpoint_uses_corrected_text_and_failure_preserves_state(client, monkeypatch):
    from types import SimpleNamespace
    from app.ml.attribute_analysis import parse_attributes_response
    import app.services.attributes as service

    base, _, transcript = transcribed(client)
    tid = transcript["id"]
    text = "He had black hair."
    client.put(f"{base}/transcripts/{tid}", json={"corrected_text": text})
    monkeypatch.setattr(get_settings(), "attribute_extractor", "ai")
    def analyze(value):
        assert value == text
        return parse_attributes_response('{"hair":{"color":"black"}}')
    monkeypatch.setattr(service, "get_attribute_analyzer", lambda: SimpleNamespace(analyze=analyze))
    assert client.post(f"{base}/extract-attributes").status_code == 409
    client.post(f"{base}/transcripts/{tid}/confirm")
    response = client.post(f"{base}/extract-attributes")
    assert response.status_code == 200
    assert response.json()["attributes_json"]["hair"]["color"] == "black"
    assert response.json()["confirmed"] is False
    assert client.post(f"{base}/generate").status_code == 409
    before = client.get(f"{base}/workflow").json()
    def invalid(value):
        return parse_attributes_response('{"hair":{"color":"black"}')
    monkeypatch.setattr(service, "get_attribute_analyzer", lambda: SimpleNamespace(analyze=invalid))
    assert client.post(f"{base}/extract-attributes").status_code == 503
    assert client.get(f"{base}/workflow").json() == before
