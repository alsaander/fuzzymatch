import logging
from datetime import datetime

from app.config import settings
from app.db.dev_store import dev_store
from app.db.postgres import db
from app.ingestion.ofac import OFACIngester
from app.ingestion.un import UNIngester
from app.ingestion.eu import EUIngester
from app.ingestion.uk import UKIngester
from app.ingestion.seco import SECOIngester
from app.ingestion.opensanctions import OpenSanctionsIngester

logger = logging.getLogger(__name__)

INGESTERS = [
    OFACIngester(),
    UNIngester(),
    EUIngester(),
    UKIngester(),
    SECOIngester(),
    OpenSanctionsIngester(),
]

INGESTER_MAP = {i.list_id: i for i in INGESTERS}


async def run_all_ingesters(list_ids: list[str] | None = None) -> dict[str, dict]:
    ingesters_to_run = [INGESTER_MAP[lid] for lid in list_ids] if list_ids else INGESTERS

    results: dict[str, dict] = {}
    for ingester in ingesters_to_run:
        lid = ingester.list_id
        try:
            result = await ingester.run()
            results[lid] = result
        except Exception as e:
            logger.error("ingester %s crashed: %s", lid, e)
            results[lid] = {
                "list_id": lid,
                "list_version": "",
                "entries_added": 0,
                "entries_updated": 0,
                "elapsed_seconds": 0,
                "error": str(e),
            }

    total_added = sum(r.get("entries_added", 0) for r in results.values())
    total_updated = sum(r.get("entries_updated", 0) for r in results.values())

    logger.info(
        "ingestion complete: %d added, %d updated across %d sources",
        total_added, total_updated, len(results),
    )

    return results


def print_summary(results: dict[str, dict]) -> None:
    print(f"{'Source':<34} {'Added':>8} {'Updated':>8} {'Time':>8}")
    print("-" * 60)
    total_added = 0
    total_updated = 0
    for lid, r in results.items():
        added = r.get("entries_added", 0)
        updated = r.get("entries_updated", 0)
        elapsed = r.get("elapsed_seconds", 0)
        marker = " ERROR" if r.get("error") else ""
        print(f"{lid:<30} {added:>8,} {updated:>8} {elapsed:>7.2f}s{marker}")
        total_added += added
        total_updated += updated
    print("-" * 60)
    print(f"{'Total':<34} {total_added:>8,} {total_updated:>8}")


def main():
    import asyncio

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    async def run():
        results = await run_all_ingesters()
        print()
        print_summary(results)

    asyncio.run(run())


if __name__ == "__main__":
    main()
