from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ScoreBreakdown(BaseModel):
    jaro_winkler: float
    levenshtein: float
    phonetic: float
    phonetic_keys_matched: list[str]
    best_permutation_pair: Optional[list[str]] = None
    bonuses: list[dict] = Field(default_factory=list)
    list_threshold_adjustment: float = 0.0


class ReferenceSummary(BaseModel):
    entry_type: str
    programs: list[str] = Field(default_factory=list)
    designation_date: Optional[str] = None
    nationality: list[str] = Field(default_factory=list)


class MatchResult(BaseModel):
    match_id: str
    entry_id: str
    list_id: str
    list_version: str
    matched_name: str
    matched_alias: Optional[str] = None
    final_score: float
    effective_score: float
    tier: str
    score_breakdown: ScoreBreakdown
    reference_summary: ReferenceSummary


class ScreenResponse(BaseModel):
    request_id: UUID
    client_ref: str
    screened_at: datetime
    engine_version: str
    algorithm_config_hash: str
    processing_ms: int
    overall_disposition: str
    matches: list[MatchResult] = Field(default_factory=list)
    lists_screened: list[str] = Field(default_factory=list)
    lists_with_version: dict[str, str] = Field(default_factory=dict)
    audit_id: UUID


class ErrorResponse(BaseModel):
    error_code: str
    message: str
    request_id: Optional[str] = None


class ListMetadata(BaseModel):
    list_id: str
    list_version: str
    entry_count: int
    ingested_at: datetime
