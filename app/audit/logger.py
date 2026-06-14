from __future__ import annotations

import hashlib
import json
from datetime import datetime
from uuid import UUID, uuid4

from app.config import settings
from app.db.postgres import db


def _hash_record(record: dict) -> str:
    raw = json.dumps(record, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


async def write_audit(
    request_id: UUID,
    client_ref: str | None,
    subject_snapshot: dict,
    engine_version: str,
    algorithm_config: dict,
    matches: list[dict],
    final_disposition: str,
    processing_ms: int,
) -> UUID:
    audit_id = uuid4()
    screened_at = datetime.utcnow()

    record = {
        "audit_id": str(audit_id),
        "request_id": str(request_id),
        "client_ref": client_ref,
        "screened_at": screened_at.isoformat(),
        "subject_snapshot": json.dumps(subject_snapshot),
        "engine_version": engine_version,
        "algorithm_config": json.dumps(algorithm_config),
        "matches": json.dumps(matches),
        "final_disposition": final_disposition,
        "processing_ms": processing_ms,
    }

    await db.insert_audit(record)

    checksum = _hash_record(record)
    await db.execute("""
        INSERT INTO audit_checksums (audit_id, checksum, computed_at)
        VALUES (:audit_id, :checksum, NOW())
    """, {"audit_id": str(audit_id), "checksum": checksum})

    return audit_id
