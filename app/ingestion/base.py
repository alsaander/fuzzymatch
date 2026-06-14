import asyncio
import logging
import time
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx

from app.config import settings
from app.db.dev_store import dev_store
from app.db.postgres import db
from app.engine.normalizer import normalize_name

logger = logging.getLogger(__name__)

RETRY_ATTEMPTS = 3
RETRY_BACKOFF = [1, 4, 10]


def _build_normalized_data(name: str | None) -> dict[str, Any]:
    if not name:
        return {
            "tokens": [],
            "permutations": [],
            "phonetic_keys": [],
            "alias_norms": [],
        }
    norm = normalize_name(name)
    return {
        "tokens": norm["tokens"],
        "permutations": norm["permutations"],
        "phonetic_keys": norm["phonetic_keys"],
        "alias_norms": [],
    }


def _normalize_entry(entry: dict[str, Any]) -> dict[str, Any]:
    if "normalized_data" in entry:
        return entry
    ed = entry.get("entry_data", {})
    names = ed.get("names", {})
    primary = names.get("primary", {})
    full_name = primary.get("full", "")

    nd = _build_normalized_data(full_name)

    alias_norms = []
    for a in names.get("aliases", []):
        an = _build_normalized_data(a.get("full", ""))
        alias_norms.append(an)
    nd["alias_norms"] = alias_norms
    entry["normalized_data"] = nd
    return entry


class BaseIngester(ABC):
    list_id: str = ""
    url: str = ""
    entry_id_prefix: str = ""

    def __init__(self) -> None:
        self.log_id: str | None = None
        self.logger = logging.getLogger(f"ingester.{self.list_id}")

    async def download(self, url: str | None = None, headers: dict[str, str] | None = None) -> bytes:
        target = url or self.url
        last_exc: Exception | None = None
        for attempt in range(RETRY_ATTEMPTS):
            try:
                async with httpx.AsyncClient(timeout=120.0) as client:
                    resp = await client.get(target, headers=headers)
                    resp.raise_for_status()
                    return resp.content
            except Exception as e:
                last_exc = e
                if attempt < RETRY_ATTEMPTS - 1:
                    wait = RETRY_BACKOFF[attempt]
                    self.logger.warning("download attempt %d failed: %s, retrying in %ds", attempt + 1, e, wait)
                    await asyncio.sleep(wait)
        raise RuntimeError(f"download failed after {RETRY_ATTEMPTS} attempts: {last_exc}")

    @abstractmethod
    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        ...

    def normalize(self, entry: dict[str, Any]) -> dict[str, Any]:
        return _normalize_entry(entry)

    async def upsert(self, entries: list[dict[str, Any]]) -> tuple[int, int]:
        if not entries:
            return 0, 0
        if settings.dev_mode:
            existing = {e["entry_id"]: e for e in dev_store.entries}
            added = 0
            updated = 0
            for e in entries:
                eid = e["entry_id"]
                if eid in existing:
                    existing[eid] = e
                    updated += 1
                else:
                    existing[eid] = e
                    added += 1
            dev_store.entries = list(existing.values())
            dev_store._rebuild_meta()
            return added, updated

        async with await db.acquire() as conn:
            stmt = """
                INSERT INTO sanctions_entries
                    (entry_id, list_id, list_version, entry_type, entry_data, normalized_data, is_active, ingested_at)
                VALUES
                    ($1, $2, $3::timestamptz, $4, $5::jsonb, $6::jsonb, $7, NOW())
                ON CONFLICT (entry_id) DO UPDATE SET
                    list_version = EXCLUDED.list_version,
                    entry_data = EXCLUDED.entry_data,
                    normalized_data = EXCLUDED.normalized_data,
                    is_active = EXCLUDED.is_active,
                    ingested_at = NOW()
            """
            added = 0
            updated = 0
            for e in entries:
                result = await conn.execute(
                    stmt,
                    e["entry_id"],
                    e["list_id"],
                    e.get("list_version", datetime.now(timezone.utc).isoformat()),
                    e["entry_type"],
                    e.get("entry_data", {}),
                    e.get("normalized_data", {}),
                    e.get("is_active", True),
                )
                if "INSERT" in result:
                    added += 1
                else:
                    updated += 1
            return added, updated

    def _make_entry(
        self,
        entry_id: str,
        entry_type: str,
        entry_data: dict[str, Any],
        list_version: str | None = None,
    ) -> dict[str, Any]:
        return {
            "entry_id": f"{self.entry_id_prefix}-{entry_id}",
            "list_id": self.list_id,
            "list_version": list_version or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "entry_type": entry_type,
            "entry_data": entry_data,
            "normalized_data": {},
            "is_active": True,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        }

    async def _log_start(self) -> str:
        log_id = str(uuid4())
        self.log_id = log_id
        if not settings.dev_mode:
            await db.execute(
                """
                INSERT INTO ingestion_log (log_id, list_id, started_at, status)
                VALUES (:log_id, :list_id, NOW(), 'RUNNING')
                """,
                {"log_id": log_id, "list_id": self.list_id},
            )
        return log_id

    async def _log_complete(self, status: str, added: int = 0, updated: int = 0, error: str | None = None) -> None:
        if settings.dev_mode:
            return
        await db.execute(
            """
            UPDATE ingestion_log SET
                completed_at = NOW(),
                status = :status,
                entries_added = :added,
                entries_updated = :updated,
                error_message = :error
            WHERE log_id = :log_id
            """,
            {
                "log_id": self.log_id,
                "status": status,
                "added": added,
                "updated": updated,
                "error": error,
            },
        )

    async def run(self) -> dict[str, Any]:
        self.logger.info("starting ingestion for %s", self.list_id)
        await self._log_start()
        start = time.monotonic()
        added = 0
        updated = 0
        error: str | None = None

        try:
            raw = await self.download()
            list_version, parsed = self.parse(raw)
            if not parsed:
                self.logger.warning("no entries parsed from %s", self.list_id)
            normalized = [self.normalize(e) for e in parsed]
            added, updated = await self.upsert(normalized)
            elapsed = time.monotonic() - start
            self.logger.info(
                "%s: %d added, %d updated in %.2fs",
                self.list_id, added, updated, elapsed,
            )
            await self._log_complete("SUCCESS", added, updated)
            return {
                "list_id": self.list_id,
                "list_version": list_version or "",
                "entries_added": added,
                "entries_updated": updated,
                "elapsed_seconds": round(elapsed, 2),
            }
        except Exception as e:
            elapsed = time.monotonic() - start
            error = str(e)
            self.logger.error("%s failed after %.2fs: %s", self.list_id, elapsed, error)
            await self._log_complete("FAILED", added, updated, error)
            return {
                "list_id": self.list_id,
                "list_version": "",
                "entries_added": added,
                "entries_updated": updated,
                "elapsed_seconds": round(elapsed, 2),
                "error": error,
            }
