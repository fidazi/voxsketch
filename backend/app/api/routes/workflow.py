import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session as DbSession

from app.database.session import get_db
from app.core.config import get_settings
from app.models.entities import FacialAttribute, ImageVersion, Recording, Transcript
from app.schemas.workflow import AttributeRead, AttributeUpdate, ImageRead, RecordingRead, TranscriptRead, TranscriptUpdate
from app.services.storage import resolve_session_file
from app.services.workflow import Workflow

router = APIRouter(prefix="/sessions/{session_id}")


@router.get("/workflow")
def state(session_id: uuid.UUID, db: DbSession = Depends(get_db)):
    workflow = Workflow(db, session_id)
    recording = workflow.latest(Recording)
    transcript = workflow.latest(Transcript)
    if not recording or not transcript or transcript.recording_id != recording.id:
        transcript = None
    attributes = workflow.latest(FacialAttribute)
    image = workflow.latest(ImageVersion)
    return {
        "mock_mode": get_settings().mock_mode,
        "recording": RecordingRead.model_validate(recording) if recording else None,
        "transcript": TranscriptRead.model_validate(transcript) if transcript else None,
        "attributes": AttributeRead.model_validate(attributes) if attributes and attributes.transcript_id else None,
        "image": workflow.image_read(image) if image else None,
        "status": workflow.session.status,
    }


@router.post("/recordings", response_model=RecordingRead, status_code=201)
def upload(session_id: uuid.UUID, file: UploadFile = File(...), db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).upload(file)


@router.get("/recordings/{recording_id}/file")
def audio(session_id: uuid.UUID, recording_id: uuid.UUID, db: DbSession = Depends(get_db)):
    recording = Workflow(db, session_id).recording(recording_id)
    path = resolve_session_file(session_id, recording.audio_path)
    if not path.is_file():
        raise HTTPException(404, "Recording file not found")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@router.post("/recordings/{recording_id}/transcribe", response_model=TranscriptRead)
def transcribe(session_id: uuid.UUID, recording_id: uuid.UUID, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).transcribe(recording_id)


@router.put("/transcripts/{transcript_id}", response_model=TranscriptRead)
def edit_transcript(session_id: uuid.UUID, transcript_id: uuid.UUID, payload: TranscriptUpdate, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).edit_transcript(transcript_id, payload.corrected_text)


@router.post("/transcripts/{transcript_id}/confirm", response_model=TranscriptRead)
def confirm_transcript(session_id: uuid.UUID, transcript_id: uuid.UUID, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).edit_transcript(transcript_id, confirm=True)


@router.post("/extract-attributes", response_model=AttributeRead)
def extract(session_id: uuid.UUID, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).extract()


@router.get("/attributes", response_model=AttributeRead)
def attributes(session_id: uuid.UUID, db: DbSession = Depends(get_db)):
    workflow = Workflow(db, session_id)
    return workflow.latest(FacialAttribute)


@router.put("/attributes", response_model=AttributeRead)
def edit_attributes(session_id: uuid.UUID, payload: AttributeUpdate, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).update_attributes(payload)


@router.post("/attributes/confirm", response_model=AttributeRead)
def confirm_attributes(session_id: uuid.UUID, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).confirm_attributes()


@router.post("/generate", response_model=ImageRead, status_code=201)
def generate(session_id: uuid.UUID, db: DbSession = Depends(get_db)):
    return Workflow(db, session_id, mutate=True).generate()


@router.get("/images/{image_id}/file")
def image_file(session_id: uuid.UUID, image_id: uuid.UUID, db: DbSession = Depends(get_db)):
    Workflow(db, session_id)
    image = db.get(ImageVersion, image_id)
    if image is None or image.session_id != session_id:
        raise HTTPException(404, "Image not found in this session")
    path = resolve_session_file(session_id, image.image_path)
    if not path.is_file():
        raise HTTPException(404, "Image file not found")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
