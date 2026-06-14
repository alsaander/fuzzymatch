from __future__ import annotations

import re
from typing import Any

import asyncpg

from app.config import settings


_PARAM_RE = re.compile(r":([a-zA-Z_]\w*)")


def _convert_query(query: str, params: dict[str, Any]) -> tuple[str, list[Any]]:
    values: list[Any] = []
    keys: list[str] = []

    def replacer(m: re.Match) -> str:
        key = m.group(1)
        if key not in params:
            return m.group(0)
        if key not in keys:
            keys.append(key)
            values.append(params[key])
        return f"${keys.index(key) + 1}"

    converted = _PARAM_RE.sub(replacer, query)
    return converted, values


class Database:
    def __init__(self) -> None:
        self._pool: asyncpg.Pool | None = None

    async def _ensure_connected(self) -> asyncpg.Pool:
        if self._pool is None:
            dsn = settings.db_dsn.replace("+asyncpg", "")
            self._pool = await asyncpg.create_pool(
                dsn=dsn,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
            )
        return self._pool

    async def disconnect(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None

    @property
    def pool(self) -> asyncpg.Pool:
        raise RuntimeError("Use await db.acquire() instead of db.pool")

    async def acquire(self):
        pool = await self._ensure_connected()
        return await pool.acquire()

    async def fetch_all(
        self, query: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        params = params or {}
        sql, values = _convert_query(query, params)
        async with await self.acquire() as conn:
            rows = await conn.fetch(sql, *values)
            return [dict(r) for r in rows]

    async def fetch_one(
        self, query: str, params: dict[str, Any] | None = None
    ) -> dict[str, Any] | None:
        params = params or {}
        sql, values = _convert_query(query, params)
        async with await self.acquire() as conn:
            row = await conn.fetchrow(sql, *values)
            return dict(row) if row else None

    async def execute(
        self, query: str, params: dict[str, Any] | None = None
    ) -> str:
        params = params or {}
        sql, values = _convert_query(query, params)
        async with await self.acquire() as conn:
            return await conn.execute(sql, *values)

    async def insert_audit(self, record: dict[str, Any]) -> None:
        await self.execute(
            """
            INSERT INTO screening_audit_log (
                audit_id, request_id, client_ref, screened_at,
                subject_snapshot, engine_version, algorithm_config,
                matches, final_disposition, processing_ms
            ) VALUES (
                :audit_id, :request_id, :client_ref, :screened_at::timestamptz,
                :subject_snapshot::jsonb, :engine_version,
                :algorithm_config::jsonb, :matches::jsonb,
                :final_disposition, :processing_ms
            )
            """,
            record,
        )


db = Database()
