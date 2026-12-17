"""Session-scoped workflow and persistence; routes contain no ML implementation."""
import secrets
import uuid
import logging

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.ml.image_generation import get_image_service
from app.ml.speech import get_speech_service
from app.core.audio_errors import AudioProcessingError
from app.core.config import get_settings
from app.ml.attribute_analysis import AttributeAnalysisError
from app.models.entities import AuditLog, FacialAttribute, ImageVersion, Recording, Session, SessionStatus, Transcript
from app.schemas.workflow import AttributeUpdate, FacialAttributes, ImageRead, TranscriptRead
from app.services.attributes import AttributeExtractionService, attribute_conflicts, has_attributes
from app.services.prompts import PromptBuilder
from app.services.storage import resolve_session_file, save_bytes, save_recording

logger = logging.getLogger(__name__)


class Workflow:
    def __init__(self, db: DbSession, session_id: uuid.UUID, *, mutate: bool = False):
        self.db = db
        query = select(Session).where(Session.id == session_id)
        self.session = db.scalar(query.with_for_update() if mutate else query)
        if self.session is None:
            raise HTTPException(404, "Session not found")
        if mutate and self.session.status == SessionStatus.GENERATING:
            raise HTTPException(409, "Generation is in progress. Wait before changing this session.")

    def latest(self, model):
        order = model.version_number.desc() if model in (FacialAttribute, ImageVersion) else model.created_at.desc()
        return self.db.scalar(select(model).where(model.session_id == self.session.id).order_by(order, model.id.desc()).limit(1))

    def audit(self, action: str, **metadata) -> None:
        self.db.add(AuditLog(session_id=self.session.id, user_id=self.session.user_id, action=action, audit_metadata=metadata))

    def invalidate_attributes(self) -> None:
        previous = self.latest(FacialAttribute)
        # Add a new empty state; keep prior reviewed states for result provenance.
        self.db.add(FacialAttribute(session_id=self.session.id, version_number=previous.version_number + 1,
                                    attributes_json={}, confirmed=False, conflicts=[], warnings=[]))

    def recording(self, recording_id: uuid.UUID) -> Recording:
        row = self.db.get(Recording, recording_id)
        if row is None or row.session_id != self.session.id:
            raise HTTPException(404, "Recording not found in this session")
        return row

    def upload(self, file: UploadFile) -> Recording:
        path = save_recording(self.session.id, file)
        row = Recording(session_id=self.session.id, audio_path=path, recording_type="initial_description")
        self.db.add(row)
        self.session.status = SessionStatus.TRANSCRIBING
        self.invalidate_attributes()
        self.audit("recording.uploaded")
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            resolve_session_file(self.session.id, path).unlink(missing_ok=True)
            raise
        return row

    def transcribe(self, recording_id: uuid.UUID) -> Transcript:
        recording = self.recording(recording_id)
        if recording != self.latest(Recording):
            raise HTTPException(409, "Transcribe the latest recording in this session")
        existing = self.db.scalar(select(Transcript).where(Transcript.recording_id == recording.id))
        if existing:
            return existing
        try:
            audio_path = resolve_session_file(self.session.id, recording.audio_path)
            logger.info("[Audio] Transcription source path: %s", audio_path)
            if not audio_path.is_file() or audio_path.stat().st_size < get_settings().min_audio_bytes:
                raise AudioProcessingError("EMPTY_AUDIO", "The saved recording is empty or too short to transcribe.")
            text = get_speech_service().transcribe(audio_path).strip()
        except AudioProcessingError:
            raise
        except HTTPException:
            # Preserve an intentional file/session error instead of relabeling it
            # as a Whisper failure.
            raise
        except OSError as error:
            logger.exception("[Audio] Saved recording could not be read")
            raise AudioProcessingError("TEMP_FILE_ERROR", "The saved recording could not be read. Record again and retry.", status_code=503) from error
        except Exception as error:
            logger.exception("[Whisper] Unexpected transcription failure")
            raise AudioProcessingError("WHISPER_TRANSCRIPTION_FAILED", "Whisper encountered an unexpected transcription error. Check the server logs for the technical details.", status_code=503) from error
        if not text:
            raise AudioProcessingError("NO_SPEECH_DETECTED", "No speech was detected. Record a clear spoken description and try again.")
        row = Transcript(session_id=self.session.id, recording_id=recording.id, raw_text=text,
                         transcript_type="initial_description", confirmed=False)
        self.db.add(row)
        self.session.status = SessionStatus.TRANSCRIBING
        self.audit("transcript.created", recording_id=str(recording.id))
        self.db.commit()
        return row

    def current_transcript(self, *, confirmed: bool = False) -> Transcript:
        row = self.latest(Transcript)
        recording = self.latest(Recording)
        if row is None or recording is None or row.recording_id != recording.id:
            raise HTTPException(409, "Transcribe the latest recording first")
        if confirmed and not row.confirmed:
            raise HTTPException(409, "Confirm the transcript before continuing")
        return row

    def edit_transcript(self, transcript_id: uuid.UUID, text: str | None = None, *, confirm: bool = False) -> Transcript:
        row = self.db.get(Transcript, transcript_id)
        if row is None or row.session_id != self.session.id:
            raise HTTPException(404, "Transcript not found in this session")
        if row != self.current_transcript():
            raise HTTPException(409, "Only the current transcript can be reviewed")
        if text is not None and text != (row.corrected_text or row.raw_text):
            row.corrected_text = text
            row.confirmed = False
            self.invalidate_attributes()
            self.session.status = SessionStatus.TRANSCRIBING
        if confirm:
            if not (row.corrected_text or row.raw_text).strip():
                raise HTTPException(422, "Transcript cannot be empty")
            row.confirmed = True
        self.audit("transcript.confirmed" if confirm else "transcript.updated", transcript_id=str(row.id))
        self.db.commit()
        return row

    def extract(self) -> FacialAttribute:
        transcript = self.current_transcript(confirmed=True)
        try:
            result = AttributeExtractionService().extract(transcript.corrected_text or transcript.raw_text, confirmed=transcript.confirmed)
        except AttributeAnalysisError as error:
            raise HTTPException(503, "Facial attribute analysis is unavailable. Check the local model and settings, then retry.") from error
        previous = self.latest(FacialAttribute)
        row = FacialAttribute(session_id=self.session.id, transcript_id=transcript.id,
                              version_number=previous.version_number + 1, attributes_json=result.attributes.model_dump(),
                              conflicts=result.conflicts, warnings=result.warnings, confirmed=False)
        self.db.add(row)
        self.session.status = SessionStatus.ATTRIBUTES_REVIEW
        self.audit("attributes.extracted", transcript_id=str(transcript.id))
        self.db.commit()
        return row

    def current_attributes(self, *, confirmed: bool = False) -> FacialAttribute:
        transcript = self.current_transcript(confirmed=True)
        row = self.latest(FacialAttribute)
        if row is None or row.transcript_id != transcript.id:
            raise HTTPException(409, "Extract attributes from the current confirmed transcript first")
        if confirmed and not row.confirmed:
            raise HTTPException(409, "Confirm the facial attributes before generation")
        return row

    def update_attributes(self, payload: AttributeUpdate) -> FacialAttribute:
        previous = self.current_attributes()
        conflicts = attribute_conflicts(payload.attributes)
        if not payload.resolve_conflicts:
            conflicts = list(dict.fromkeys(previous.conflicts + conflicts))
        row = FacialAttribute(session_id=self.session.id, transcript_id=previous.transcript_id,
                              version_number=previous.version_number + 1, attributes_json=payload.attributes.model_dump(),
                              confirmed=False, conflicts=conflicts, warnings=previous.warnings)
        self.db.add(row)
        self.session.status = SessionStatus.ATTRIBUTES_REVIEW
        self.audit("attributes.updated", conflicts_reviewed=payload.resolve_conflicts)
        self.db.commit()
        return row

    def confirm_attributes(self) -> FacialAttribute:
        row = self.current_attributes()
        attributes = FacialAttributes.model_validate(row.attributes_json)
        if row.conflicts or attribute_conflicts(attributes):
            raise HTTPException(409, "Resolve the conflicting descriptions and save attributes before confirming")
        if not has_attributes(attributes):
            raise HTTPException(422, "No facial attributes found. Enter at least one described feature.")
        row.confirmed = True
        self.audit("attributes.confirmed", attribute_id=str(row.id))
        self.db.commit()
        return row

    def image_read(self, image: ImageVersion) -> ImageRead:
        metadata = dict(image.generation_metadata)
        transcript = metadata.pop("transcript_snapshot", None)
        attributes = metadata.pop("attributes_snapshot", None)
        return ImageRead(id=image.id, session_id=image.session_id, version_number=image.version_number,
                         prompt=image.prompt, negative_prompt=image.negative_prompt, seed=image.seed,
                         image_url=f"/sessions/{image.session_id}/images/{image.id}/file",
                         generation_metadata=metadata, transcript=transcript, attributes=attributes)

    def generate(self) -> ImageRead:
        transcript = self.current_transcript(confirmed=True)
        row = self.current_attributes(confirmed=True)
        if self.latest(ImageVersion):
            raise HTTPException(409, "This session already has its initial image. Open the result or create a new session.")
        attributes = FacialAttributes.model_validate(row.attributes_json)
        prompts = PromptBuilder().build(attributes, confirmed=row.confirmed)
        seed = secrets.randbelow(2**31)
        self.session.status = SessionStatus.GENERATING
        self.audit("generation.started", seed=seed)
        self.db.commit()  # Makes the operation visible and blocks competing mutations.
        path = None
        try:
            result = get_image_service().generate(prompts.prompt, prompts.negative_prompt, seed)
            path = save_bytes(self.session.id, "images", "png", result.content)
            image = ImageVersion(session_id=self.session.id, version_number=1, image_path=path,
                                 prompt=prompts.prompt, negative_prompt=prompts.negative_prompt, seed=seed,
                                 attribute_id=row.id, generation_metadata={**result.metadata,
                                     "transcript_snapshot": TranscriptRead.model_validate(transcript).model_dump(mode="json"),
                                     "attributes_snapshot": attributes.model_dump()})
            self.db.add(image)
            # Reuse the existing enum; refining means initial generation is complete in this phase.
            self.session.status = SessionStatus.REFINING
            self.audit("image.generated", version_number=1, seed=seed)
            self.db.commit()
            return self.image_read(image)
        except Exception as error:
            self.db.rollback()
            if path:
                resolve_session_file(self.session.id, path).unlink(missing_ok=True)
            self.session.status = SessionStatus.ATTRIBUTES_REVIEW
            self.audit("generation.failed")
            self.db.commit()
            raise HTTPException(503, "Image generation failed. Check model availability, device settings and storage, then retry.") from error
