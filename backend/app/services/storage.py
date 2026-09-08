import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import get_settings


def initialize_session_storage(session_id: uuid.UUID) -> Path:
    root = get_settings().storage_path / "sessions" / str(session_id)
    for folder in ("audio", "images", "sketches", "masks"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    return root


def resolve_session_file(session_id: uuid.UUID, relative_path: str) -> Path:
    root = get_settings().storage_path
    expected = (root / "sessions" / str(session_id)).resolve()
    if Path(relative_path).is_absolute() or ".." in Path(relative_path).parts:
        raise HTTPException(404, "File not found")
    path = (root / relative_path).resolve()
    if not path.is_relative_to(expected):
        raise HTTPException(404, "File not found")
    return path


def save_bytes(session_id: uuid.UUID, folder: str, extension: str, content: bytes) -> str:
    if folder not in {"audio", "images"} or extension not in {"webm", "wav", "ogg", "mp4", "m4a", "png"}:
        raise ValueError("Unsupported storage target")
    initialize_session_storage(session_id)
    relative = f"sessions/{session_id}/{folder}/{uuid.uuid4()}.{extension}"
    path = resolve_session_file(session_id, relative)
    # Do not remove a pre-existing file if exclusive creation rejects a collision.
    with path.open("xb") as output:
        try:
            output.write(content)
        except OSError:
            output.close()
            path.unlink(missing_ok=True)
            raise
    return relative


def save_recording(session_id: uuid.UUID, upload: UploadFile) -> str:
    formats = {
        "audio/webm": {"webm"}, "video/webm": {"webm"},
        "audio/wav": {"wav"}, "audio/x-wav": {"wav"}, "audio/wave": {"wav"},
        "audio/ogg": {"ogg"}, "application/ogg": {"ogg"},
        "audio/mp4": {"mp4", "m4a"}, "video/mp4": {"mp4", "m4a"}, "audio/x-m4a": {"m4a"},
    }
    mime = (upload.content_type or "").split(";")[0].lower()
    extension = Path(upload.filename or "").suffix.lstrip(".").lower()
    if extension not in formats.get(mime, set()):
        raise HTTPException(415, "Upload a WebM, WAV, Ogg, MP4 or M4A audio recording with a matching MIME type")
    content = upload.file.read(get_settings().max_audio_bytes + 1)
    if not content:
        raise HTTPException(422, "Recording is empty")
    if len(content) > get_settings().max_audio_bytes:
        raise HTTPException(413, "Recording exceeds the upload size limit (default 25 MB)")
    signatures = {
        "webm": content.startswith(b"\x1a\x45\xdf\xa3"),
        "wav": content.startswith(b"RIFF") and content[8:12] == b"WAVE",
        "ogg": content.startswith(b"OggS"),
        "mp4": content[4:8] == b"ftyp", "m4a": content[4:8] == b"ftyp",
    }
    if not signatures[extension] or len(content) < 16:
        raise HTTPException(415, "File contents do not match a supported audio container")
    return save_bytes(session_id, "audio", extension, content)
