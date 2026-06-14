from __future__ import annotations

from app.db.postgres import Database as PgDatabase
from app.db.redis_client import RedisClient


async def get_candidates(
    input_norm: dict,
    list_ids: list[str],
    redis: RedisClient,
    db: PgDatabase,
    max_candidates: int = 500,
) -> list[dict]:
    candidate_ids: set[str] = set()

    redis_conn = await redis.get_client()
    for token in input_norm["tokens"]:
        redis_key = f"token:{token}"
        matches = await redis_conn.smembers(redis_key)
        candidate_ids.update(matches)

    if input_norm["phonetic_keys"]:
        phonetic_rows = await db.fetch_all(
            """
            SELECT entry_id FROM sanctions_entries
            WHERE list_id = ANY(:list_ids)
              AND normalized_data -> 'phonetic_keys' ?| :keys
              AND is_active = TRUE
            """,
            {"list_ids": list_ids, "keys": input_norm["phonetic_keys"]},
        )
        candidate_ids.update(r["entry_id"] for r in phonetic_rows)

    if not candidate_ids:
        return []

    entries = await db.fetch_all(
        """
        SELECT * FROM sanctions_entries
        WHERE entry_id = ANY(:ids)
          AND is_active = TRUE
        LIMIT :limit
        """,
        {"ids": list(candidate_ids), "limit": max_candidates},
    )

    return [dict(e) for e in entries]
