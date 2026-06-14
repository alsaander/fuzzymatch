import json
import logging
import os
from datetime import datetime
from typing import Any, AsyncIterator

from app.ingestion.base import BaseIngester

logger = logging.getLogger(__name__)

BATCH_SIZE = 1000

OS_API_KEY = os.getenv("OPENSANCTIONS_API_KEY", "")


class OpenSanctionsIngester(BaseIngester):
    list_id: str = "OPENSANCTIONS_SANCTIONS"
    url: str = "https://data.opensanctions.org/datasets/latest/default/entities.ftm.json"
    entry_id_prefix: str = "OS"

    def __init__(self) -> None:
        super().__init__()
        self._pep_entries: list[dict[str, Any]] = []
        self._sanctions_entries: list[dict[str, Any]] = []

    @property
    def enabled(self) -> bool:
        return bool(OS_API_KEY)

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"ApiKey {OS_API_KEY}"} if OS_API_KEY else {}

    async def _stream_lines(self, raw: bytes) -> AsyncIterator[bytes]:
        for line in raw.splitlines():
            if line.strip():
                yield line

    def _parse_entity_line(self, line: bytes) -> dict[str, Any] | None:
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None

        schema = data.get("schema", "")
        if schema not in ("Person", "Organization"):
            return None

        entity_id = data.get("id", "")
        if not entity_id:
            return None

        properties = data.get("properties", {})
        topics = properties.get("topics", [])

        names: list[str] = properties.get("name", [])
        aliases: list[str] = properties.get("alias", [])
        dobs: list[str] = properties.get("birthDate", [])
        nats: list[str] = properties.get("nationality", [])

        full_name = names[0] if names else ""
        entry_type = "ENTITY" if schema == "Organization" else "INDIVIDUAL"

        name_block = {
            "primary": {"full": full_name or "UNKNOWN"},
            "aliases": [{"full": a} for a in aliases if a],
        }

        is_pep = any("role.pep" in t for t in topics)
        is_sanction = any("sanction" in t for t in topics)

        if not is_pep and not is_sanction:
            return None

        entry_data: dict[str, Any] = {
            "names": name_block,
            "date_of_birth": dobs[0] if dobs else None,
            "nationality": nats,
            "programs": topics,
        }

        return {
            "entry_id": entity_id,
            "entry_type": entry_type,
            "entry_data": entry_data,
            "is_pep": is_pep,
            "list_version": datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    async def download(self, url=None, headers=None) -> bytes:
        h = self._auth_headers()
        if headers:
            h.update(headers)
        return await super().download(url=url, headers=h or None)

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        if not self.enabled:
            logger.warning("OPENSANCTIONS_API_KEY not set — skipping OpenSanctions ingestion")
            return None, []

        list_version = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        return list_version, []

    async def run(self) -> dict[str, Any]:
        if not self.enabled:
            logger.warning("OPENSANCTIONS_API_KEY not set — skipping OpenSanctions ingestion")
            return {
                "list_id": self.list_id,
                "list_version": "",
                "entries_added": 0,
                "entries_updated": 0,
                "elapsed_seconds": 0,
                "error": "OPENSANCTIONS_API_KEY not set",
            }

        list_version = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        self._sanctions_entries = []
        self._pep_entries = []

        await self._log_start()
        start = datetime.now()

        try:
            raw = await self.download()
            batch: list[dict[str, Any]] = []
            for line in raw.splitlines():
                if not line.strip():
                    continue
                parsed = self._parse_entity_line(line)
                if parsed is None:
                    continue

                if parsed["is_pep"]:
                    self._pep_entries.append({k: v for k, v in parsed.items() if k != "is_pep"})
                if parsed["is_sanction"]:
                    self._sanctions_entries.append({k: v for k, v in parsed.items() if k != "is_pep"})

            total_added = 0
            total_updated = 0

            if self._sanctions_entries:
                self.list_id = "OPENSANCTIONS_SANCTIONS"
                normalized = [self.normalize(e) for e in self._sanctions_entries]
                for i in range(0, len(normalized), BATCH_SIZE):
                    batch = normalized[i:i + BATCH_SIZE]
                    a, u = await self.upsert(batch)
                    total_added += a
                    total_updated += u
                logger.info("OPENSANCTIONS_SANCTIONS: %d added, %d updated", total_added, total_updated)

            if self._pep_entries:
                self.list_id = "OPENSANCTIONS_PEP"
                normalized = [self.normalize(e) for e in self._pep_entries]
                for i in range(0, len(normalized), BATCH_SIZE):
                    batch = normalized[i:i + BATCH_SIZE]
                    a, u = await self.upsert(batch)
                    total_added += a
                    total_updated += u
                logger.info("OPENSANCTIONS_PEP: %d added, %d updated", total_added, total_updated)

            elapsed = (datetime.now() - start).total_seconds()
            await self._log_complete("SUCCESS", total_added, total_updated)
            return {
                "list_id": "OPENSANCTIONS_SANCTIONS/OPENSANCTIONS_PEP",
                "list_version": list_version,
                "entries_added": total_added,
                "entries_updated": total_updated,
                "elapsed_seconds": round(elapsed, 2),
            }

        except Exception as e:
            elapsed = (datetime.now() - start).total_seconds()
            logger.error("OpenSanctions ingestion failed: %s", e)
            await self._log_complete("FAILED", error=str(e))
            return {
                "list_id": "OPENSANCTIONS_SANCTIONS/OPENSANCTIONS_PEP",
                "list_version": list_version,
                "entries_added": 0,
                "entries_updated": 0,
                "elapsed_seconds": round(elapsed, 2),
                "error": str(e),
            }
