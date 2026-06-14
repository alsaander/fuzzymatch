from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.auth import verify_auth
from app.api.middleware import compute_config_hash
from app.config import settings
from app.db.dev_store import dev_store
from app.db.postgres import db
from app.db.redis_client import redis_client
from app.engine.blocking import get_candidates
from app.engine.normalizer import normalize_name
from app.engine.scorer import compute_composite_score
from app.schemas.config import build_algorithm_config
from app.schemas.input import ScreenRequest
from app.schemas.output import (
    ErrorResponse,
    ListMetadata,
    MatchResult,
    ReferenceSummary,
    ScoreBreakdown,
    ScreenResponse,
)

router = APIRouter()


def _prepare_entry(entry: dict[str, Any]) -> dict[str, Any]:
    entry_data = entry.get("entry_data") or {}
    return {
        **entry,
        "date_of_birth": entry_data.get("date_of_birth"),
        "nationality": entry_data.get("nationality", []),
    }


def _build_ref_norm(entry: dict[str, Any]) -> dict[str, Any]:
    nd = entry.get("normalized_data") or {}
    return {
        "tokens": nd.get("tokens", []),
        "permutations": nd.get("permutations", []),
        "phonetic_keys": nd.get("phonetic_keys", []),
    }


async def _resolve_candidates(
    input_norm: dict,
    list_ids: list[str],
) -> list[dict]:
    if settings.dev_mode:
        return await dev_store.get_candidates(input_norm, list_ids)
    return await get_candidates(input_norm, list_ids, redis_client, db)


async def _resolve_list_versions(list_ids: list[str]) -> dict[str, str]:
    if settings.dev_mode:
        return await dev_store.get_list_versions(list_ids)
    versions: dict[str, str] = {}
    for lid in list_ids:
        row = await db.fetch_one(
            "SELECT list_version FROM list_metadata WHERE list_id = :lid ORDER BY ingested_at DESC LIMIT 1",
            {"lid": lid},
        )
        versions[lid] = str(row["list_version"]) if row else "unknown"
    return versions


async def _write_audit_log(record: dict) -> str:
    audit_id = str(uuid4())
    record["audit_id"] = audit_id
    if settings.dev_mode:
        await dev_store.write_audit(record)
    else:
        from app.audit.logger import write_audit as pg_write_audit
        await pg_write_audit(**record)
    return audit_id


@router.post(
    "/v1/screen",
    response_model=ScreenResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
async def screen_subject(
    request: Request,
    payload: ScreenRequest,
    _: str = Depends(verify_auth),
) -> ScreenResponse:
    start = time.monotonic()
    algorithm_config = build_algorithm_config()

    input_norm = normalize_name(payload.subject.full_name)
    list_ids = payload.screening_config.lists
    candidates = await _resolve_candidates(input_norm, list_ids)

    matches: list[MatchResult] = []
    overall_tier = "CLEAR"

    input_context = {
        "dob": (
            payload.subject.date_of_birth.isoformat()
            if payload.subject.date_of_birth
            else None
        ),
        "nationality": payload.subject.nationality,
    }

    alias_norms = (
        [normalize_name(a) for a in (payload.subject.names.aliases or [])]
        if payload.screening_config.include_aliases and payload.subject.names
        else []
    )

    for entry in candidates:
        ref_entry = _prepare_entry(entry)
        ref_norm = _build_ref_norm(entry)
        list_id = entry.get("list_id", "UNKNOWN")

        result = compute_composite_score(
            input_norm, ref_norm, input_context, ref_entry, list_id,
        )

        for a_norm in alias_norms:
            alias_result = compute_composite_score(
                a_norm, ref_norm, input_context, ref_entry, list_id,
            )
            if alias_result["effective_score"] > result["effective_score"]:
                result = alias_result

        score = result["component_scores"]
        matched_name = (
            entry.get("entry_data", {})
            .get("names", {})
            .get("primary", {})
            .get("full", "")
        )

        match = MatchResult(
            match_id=f"match-{uuid4()}",
            entry_id=entry.get("entry_id", ""),
            list_id=list_id,
            list_version=str(entry.get("list_version", "")),
            matched_name=matched_name,
            final_score=result["final_score"],
            effective_score=result["effective_score"],
            tier=result["tier"],
            score_breakdown=ScoreBreakdown(
                jaro_winkler=score["jaro_winkler"],
                levenshtein=score["levenshtein"],
                phonetic=score["phonetic"],
                phonetic_keys_matched=score["phonetic_keys_matched"],
                best_permutation_pair=(
                    list(result["best_permutation_pair"])
                    if result["best_permutation_pair"]
                    else None
                ),
                bonuses=result["bonuses"],
                list_threshold_adjustment=result["list_threshold_adjustment"],
            ),
            reference_summary=ReferenceSummary(
                entry_type=entry.get("entry_type", ""),
                programs=entry.get("entry_data", {}).get("programs", []),
                designation_date=str(
                    entry.get("entry_data", {}).get("designation_date", "")
                ),
                nationality=entry.get("entry_data", {}).get("nationality", []),
            ),
        )
        matches.append(match)

    matches.sort(key=lambda m: m.effective_score, reverse=True)
    if matches:
        best = matches[0].effective_score
        overall_tier = "AUTO_BLOCK" if best >= 95 else (
            "MANUAL_REVIEW" if best >= 80 else "CLEAR"
        )

    processing_ms = int((time.monotonic() - start) * 1000)
    config_hash = compute_config_hash(algorithm_config)
    list_versions = await _resolve_list_versions(list_ids)

    audit_id = await _write_audit_log({
        "request_id": str(payload.request_id),
        "client_ref": payload.client_ref,
        "subject_snapshot": payload.model_dump(mode="json"),
        "engine_version": settings.engine_version,
        "algorithm_config": algorithm_config,
        "matches": [m.model_dump(mode="json") for m in matches],
        "final_disposition": overall_tier,
        "processing_ms": processing_ms,
    })

    return ScreenResponse(
        request_id=payload.request_id,
        client_ref=payload.client_ref,
        screened_at=payload.submitted_at,
        engine_version=settings.engine_version,
        algorithm_config_hash=config_hash,
        processing_ms=processing_ms,
        overall_disposition=overall_tier,
        matches=matches,
        lists_screened=list_ids,
        lists_with_version=list_versions,
        audit_id=uuid4(),
    )


@router.get("/v1/audit/{audit_id}", response_model=dict)
async def get_audit(audit_id: str, _: str = Depends(verify_auth)) -> dict:
    if settings.dev_mode:
        record = await dev_store.get_audit(audit_id)
        if not record:
            raise HTTPException(status_code=404, detail="Audit record not found")
        return record
    record = await db.fetch_one(
        "SELECT * FROM screening_audit_log WHERE audit_id = :aid",
        {"aid": audit_id},
    )
    if not record:
        raise HTTPException(status_code=404, detail="Audit record not found")
    return record


@router.get("/v1/lists", response_model=list[ListMetadata])
async def list_lists(_: str = Depends(verify_auth)) -> list[ListMetadata]:
    if settings.dev_mode:
        return [ListMetadata(**m) for m in await dev_store.get_list_metadata()]
    rows = await db.fetch_all("""
        SELECT list_id, list_version, entry_count, ingested_at
        FROM list_metadata
        ORDER BY ingested_at DESC
    """)
    return [ListMetadata(**r) for r in rows]


@router.get("/health", include_in_schema=False)
async def health() -> dict:
    return {
        "status": "ok",
        "engine_version": settings.engine_version,
        "mode": "dev" if settings.dev_mode else "production",
    }
