from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class Alias(BaseModel):
    alias_id: str
    full: str
    script: str = "LATIN"
    quality: str = "STRONG"


class NameEntry(BaseModel):
    full: str
    given: Optional[str] = None
    patronymic: Optional[str] = None
    family: Optional[str] = None
    script: str = "LATIN"


class NamesBlock(BaseModel):
    primary: NameEntry
    aliases: list[Alias] = Field(default_factory=list)


class PhoneticKeys(BaseModel):
    primary: list[str] = Field(default_factory=list)
    aliases: list[list[str]] = Field(default_factory=list)


class ReferenceEntry(BaseModel):
    list_id: str
    list_version: str
    entry_id: str
    entry_type: str
    names: NamesBlock
    date_of_birth: Optional[date] = None
    nationality: list[str] = Field(default_factory=list)
    programs: list[str] = Field(default_factory=list)
    designation_date: Optional[date] = None
    normalized_tokens: list[str] = Field(default_factory=list)
    phonetic_keys: PhoneticKeys = Field(default_factory=PhoneticKeys)
    last_updated: Optional[datetime] = None
    is_active: bool = True
