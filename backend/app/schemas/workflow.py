"""Validated witness descriptions and safe public workflow representations."""
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

TextValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Color = Literal["black", "brown", "blonde", "gray", "white", "red", "other"]
Size = Literal["small", "medium", "large"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Hair(StrictModel):
    length: Literal["bald", "very_short", "short", "medium", "long"] | None = None
    style: TextValue | None = None
    color: Color | None = None
    texture: TextValue | None = None


class Eyes(StrictModel):
    size: Size | None = None
    shape: TextValue | None = None
    color: Literal["brown", "black", "blue", "green", "gray", "hazel", "other"] | None = None


class Eyebrows(StrictModel):
    thickness: Literal["thin", "medium", "thick"] | None = None
    shape: TextValue | None = None


class Nose(StrictModel):
    size: Size | None = None
    width: Literal["narrow", "medium", "broad"] | None = None
    shape: TextValue | None = None


class Lips(StrictModel):
    size: Literal["thin", "medium", "full"] | None = None
    shape: TextValue | None = None


class FacialHair(StrictModel):
    type: Literal["none", "beard", "short_beard", "mustache", "goatee", "stubble"] | None = None
    color: Color | None = None


class FacialAttributes(StrictModel):
    age_group: Literal["child", "teen", "young_adult", "middle_aged", "older_adult"] | None = None
    gender: Literal["male", "female", "nonbinary", "other"] | None = None
    face_shape: Literal["oval", "round", "square", "rectangular", "heart", "diamond"] | None = None
    skin_tone: Literal["very_light", "light", "medium", "olive", "brown", "dark", "very_dark"] | None = None
    hair: Hair = Field(default_factory=Hair)
    eyes: Eyes = Field(default_factory=Eyes)
    eyebrows: Eyebrows = Field(default_factory=Eyebrows)
    nose: Nose = Field(default_factory=Nose)
    lips: Lips = Field(default_factory=Lips)
    facial_hair: FacialHair = Field(default_factory=FacialHair)
    accessories: list[TextValue] = Field(default_factory=list, max_length=20)
    visible_marks: list[TextValue] = Field(default_factory=list, max_length=20)
    free_text_notes: list[TextValue] = Field(default_factory=list, max_length=20)


class TranscriptUpdate(StrictModel):
    corrected_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


class RecordingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    session_id: uuid.UUID
    recording_type: str
    created_at: datetime


class TranscriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    session_id: uuid.UUID
    created_at: datetime
    recording_id: uuid.UUID | None
    raw_text: str
    corrected_text: str | None
    transcript_type: str
    confirmed: bool


class AttributeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    session_id: uuid.UUID
    transcript_id: uuid.UUID | None
    version_number: int
    attributes_json: FacialAttributes
    confirmed: bool
    conflicts: list[str]
    warnings: list[str]


class AttributeUpdate(StrictModel):
    attributes: FacialAttributes
    resolve_conflicts: bool = False


class ImageRead(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    version_number: int
    prompt: str
    negative_prompt: str
    seed: int
    image_url: str
    generation_metadata: dict
    transcript: TranscriptRead | None
    attributes: FacialAttributes | None
