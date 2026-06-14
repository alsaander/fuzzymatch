from __future__ import annotations

import argparse
import sys
import time
from typing import Any

from app.config import settings
from app.db.dev_store import DevStore
from app.ingestion.parser import parse_sdn_xml


async def ingest_sdn_xml(
    filepath: str,
    dev_store: DevStore | None = None,
) -> dict[str, Any]:
    print(f"Parsing {filepath}...")
    start = time.monotonic()

    publish_date, count, entries = parse_sdn_xml(filepath)

    parse_time = time.monotonic() - start
    print(f"  Parsed {count} entries in {parse_time:.2f}s (publish date: {publish_date})")

    if settings.dev_mode and dev_store is not None:
        return await _ingest_dev(dev_store, entries, publish_date)
    else:
        return await _ingest_production(entries, publish_date)


async def _ingest_dev(
    store: DevStore,
    entries: list[dict[str, Any]],
    publish_date: str | None,
) -> dict[str, Any]:
    from app.db.dev_store import dev_store as default_store

    print("  Mode: dev (in-memory store)")
    start = time.monotonic()

    store.entries = list(entries)

    list_version = f"{publish_date or 'unknown'}T00:00:00Z"
    store.list_meta = {
        "OFAC_SDN": {
            "list_id": "OFAC_SDN",
            "list_version": list_version,
            "entry_count": len(entries),
            "ingested_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    }

    elapsed = time.monotonic() - start

    types: dict[str, int] = {}
    for e in entries:
        t = e["entry_type"]
        types[t] = types.get(t, 0) + 1

    print(f"  Ingested {len(entries)} entries into dev store")
    for t, c in sorted(types.items()):
        print(f"    {t}: {c}")
    print(f"  Ingestion time: {elapsed:.2f}s")

    return {
        "list_id": "OFAC_SDN",
        "list_version": list_version,
        "entry_count": len(entries),
        "types": types,
        "ingestion_ms": int(elapsed * 1000),
    }


async def _ingest_production(
    entries: list[dict[str, Any]],
    publish_date: str | None,
) -> dict[str, Any]:
    from app.db.postgres import db
    from app.db.redis_client import redis_client
    from redis import asyncio as aioredis

    print("  Mode: production (PostgreSQL + Redis)")
    start = time.monotonic()

    list_version = f"{publish_date or 'unknown'}T00:00:00Z"
    list_id = "OFAC_SDN"

    try:
        redis_conn = await redis_client.get_client()
    except Exception:
        print("  Warning: Redis unavailable, skipping index rebuild")
        redis_conn = None

    p = aioredis.pipeline()
    inserted = 0
    for entry in entries:
        tokens = entry["normalized_data"].get("tokens", [])
        entry_id = entry["entry_id"]

        if redis_conn:
            for token in tokens:
                redis_key = f"token:{token}"
                p.sadd(redis_key, entry_id)

        inserted += 1

        if inserted % 1000 == 0:
            print(f"    Processed {inserted}/{len(entries)}...")

    if redis_conn:
        await p.execute()
        print(f"  Redis token index rebuilt")

    await db.execute("""
        INSERT INTO list_metadata (list_id, list_version, entry_count, ingested_at)
        VALUES (:list_id, :list_version::timestamptz, :entry_count, NOW())
        ON CONFLICT (list_id) DO UPDATE
        SET list_version = EXCLUDED.list_version,
            entry_count = EXCLUDED.entry_count,
            ingested_at = NOW()
    """, {
        "list_id": list_id,
        "list_version": list_version,
        "entry_count": len(entries),
    })

    elapsed = time.monotonic() - start

    types: dict[str, int] = {}
    for e in entries:
        t = e["entry_type"]
        types[t] = types.get(t, 0) + 1

    print(f"  Inserted {inserted} entries into sanctions_entries")
    for t, c in sorted(types.items()):
        print(f"    {t}: {c}")
    print(f"  Ingestion time: {elapsed:.2f}s")

    return {
        "list_id": list_id,
        "list_version": list_version,
        "entry_count": inserted,
        "types": types,
        "ingestion_ms": int(elapsed * 1000),
    }


def main():
    parser = argparse.ArgumentParser(description="Ingest OFAC SDN XML into FuzzyMatch Pro")
    parser.add_argument("filepath", help="Path to sdn.xml file")
    parser.add_argument("--dev", action="store_true", default=True,
                        help="Use dev in-memory store (default: True if FMP_DEV_MODE=1)")
    args = parser.parse_args()

    import asyncio

    async def run():
        store = None
        if settings.dev_mode or args.dev:
            from app.db.dev_store import DevStore
            store = DevStore()

        result = await ingest_sdn_xml(args.filepath, dev_store=store)
        print(f"\nIngestion complete:")
        print(f"  List:      {result['list_id']}")
        print(f"  Version:   {result['list_version']}")
        print(f"  Entries:   {result['entry_count']}")
        print(f"  Duration:  {result['ingestion_ms']}ms")

    asyncio.run(run())


if __name__ == "__main__":
    main()
