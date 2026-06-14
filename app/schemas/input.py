from __future__ import annotations

from datetime import date, datetime
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


class Names(BaseModel):
    given: str = Field("", max_length=256)
    middle: Optional[str] = None
    family: str = Field(..., max_length=256)
    aliases: list[str] = Field(default_factory=list)


class NationalId(BaseModel):
    type: str = Field(..., pattern=r"^(PASSPORT|NATIONAL_ID|DRIVERS_LICENSE|RESIDENCE_PERMIT)$")
    value: str = Field(..., max_length=64)
    issuing_country: str = Field(..., min_length=2, max_length=2)


class Address(BaseModel):
    country: Optional[str] = Field(None, min_length=2, max_length=2)
    city: Optional[str] = Field(None, max_length=128)


class Subject(BaseModel):
    type: str = Field(..., pattern=r"^(INDIVIDUAL|ENTITY)$")
    full_name: str = Field(..., min_length=1, max_length=512)
    names: Optional[Names] = None
    date_of_birth: Optional[date] = None
    nationality: Optional[str] = Field(None, min_length=2, max_length=2)
    national_id: Optional[NationalId] = None
    address: Optional[Address] = None


class ScreeningConfig(BaseModel):
    lists: list[str] = Field(..., min_length=1)
    threshold_override: Optional[float] = Field(None, ge=0, le=100)
    include_phonetic: bool = True
    include_aliases: bool = True


class ScreenRequest(BaseModel):
    request_id: UUID = Field(default_factory=uuid4)
    client_ref: str = Field(..., max_length=128)
    submitted_at: datetime = Field(default_factory=datetime.utcnow)
    subject: Subject
    screening_config: ScreeningConfig

    @field_validator("submitted_at")
    @classmethod
    def ensure_utc(cls, v: datetime) -> datetime:
        return v.replace(tzinfo=None)
