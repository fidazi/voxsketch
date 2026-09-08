import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.entities import SessionStatus


class SessionCreate(BaseModel):
    user_id: uuid.UUID | None = None


class SessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID | None
    status: SessionStatus
    created_at: datetime
    updated_at: datetime
    approved_version_id: uuid.UUID | None

