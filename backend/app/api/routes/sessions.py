import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.database.session import get_db
from app.models.entities import AuditLog, FacialAttribute, Session
from app.schemas.session import SessionCreate, SessionRead
from app.services.storage import initialize_session_storage

router = APIRouter()


@router.post("", response_model=SessionRead, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreate, db: DbSession = Depends(get_db)) -> Session:
    facial_session = Session(user_id=payload.user_id)
    db.add(facial_session)
    db.flush()
    db.add(FacialAttribute(session_id=facial_session.id, version_number=0, attributes_json={}))
    db.add(AuditLog(user_id=payload.user_id, session_id=facial_session.id, action="session.created", audit_metadata={}))
    try:
        initialize_session_storage(facial_session.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(facial_session)
    return facial_session


@router.get("", response_model=list[SessionRead])
def list_sessions(db: DbSession = Depends(get_db)) -> list[Session]:
    return list(db.scalars(select(Session).order_by(Session.created_at.desc())))


@router.get("/{session_id}", response_model=SessionRead)
def get_session(session_id: uuid.UUID, db: DbSession = Depends(get_db)) -> Session:
    facial_session = db.get(Session, session_id)
    if facial_session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return facial_session

