import csv
import xml.etree.ElementTree as ET
import io
from datetime import datetime
from typing import Any

from app.ingestion.base import BaseIngester


def _parse_xml_entry(entry_elem: ET.Element) -> dict[str, Any] | None:
    unique_id = None
    for child in entry_elem.iter():
        tag = child.tag.split("}")[-1]
        if tag in ("UniqueID", "uniqueID", "id"):
            if child.text and child.text.strip():
                unique_id = child.text.strip()
                break
    if not unique_id:
        return None

    name_parts = []
    for i in range(1, 7):
        for child in entry_elem.iter():
            tag = child.tag.split("}")[-1]
            if tag in (f"Name {i}", f"name{i}", f"NAME_{i}"):
                if child.text and child.text.strip():
                    name_parts.append(child.text.strip())
                    break
    full_name = " ".join(name_parts) if name_parts else "UNKNOWN"

    dobs: list[str] = []
    for child in entry_elem.iter():
        tag = child.tag.split("}")[-1]
        if tag in ("DOB", "dateOfBirth", "birthDate"):
            if child.text and child.text.strip():
                dobs.append(child.text.strip())

    nats: list[str] = []
    for child in entry_elem.iter():
        tag = child.tag.split("}")[-1]
        if tag in ("Nationality", "nationality", "citizenship"):
            if child.text and child.text.strip():
                nats.append(child.text.strip())

    is_entity = False
    for child in entry_elem.iter():
        tag = child.tag.split("}")[-1]
        if tag in ("entityType", "EntityType", "companyType"):
            is_entity = True
            break

    names = {
        "primary": {"full": full_name},
        "aliases": [],
    }

    entry_data: dict[str, Any] = {
        "names": names,
        "date_of_birth": dobs[0] if dobs else None,
        "nationality": nats,
        "programs": ["UK_SANCTIONS"],
    }

    return {
        "entry_id": unique_id,
        "entry_type": "ENTITY" if is_entity else "INDIVIDUAL",
        "entry_data": entry_data,
    }


def _parse_csv_row(row: dict[str, str]) -> dict[str, Any] | None:
    unique_id = row.get("UniqueID", "").strip()
    if not unique_id:
        return None

    name_parts = []
    for i in range(1, 7):
        val = row.get(f"Name {i}", "").strip()
        if val:
            name_parts.append(val)
    full_name = " ".join(name_parts) if name_parts else "UNKNOWN"

    dobs = [row.get("DOB", "").strip()] if row.get("DOB", "").strip() else []
    nats = [row.get("Nationality", "").strip()] if row.get("Nationality", "").strip() else []
    is_entity = bool(row.get("EntityType", "").strip())

    names = {"primary": {"full": full_name}, "aliases": []}
    entry_data: dict[str, Any] = {
        "names": names,
        "date_of_birth": dobs[0] if dobs else None,
        "nationality": nats,
        "programs": ["UK_SANCTIONS"],
    }

    return {
        "entry_id": unique_id,
        "entry_type": "ENTITY" if is_entity else "INDIVIDUAL",
        "entry_data": entry_data,
    }


class UKIngester(BaseIngester):
    list_id: str = "UK_SANCTIONS"
    url: str = "https://www.gov.uk/government/publications/the-uk-sanctions-list"
    entry_id_prefix: str = "UK"

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        list_version = datetime.now().strftime("%Y-%m-%dT00:00:00Z")
        entries: list[dict[str, Any]] = []

        text = raw.decode("utf-8", errors="replace").strip()

        if text.startswith("<?xml") or text.startswith("<"):
            root = ET.fromstring(raw)
            for entry_elem in root.iter():
                tag = entry_elem.tag.split("}")[-1]
                if tag in ("entry", "sanctionsEntry", "person", "entity"):
                    parsed = _parse_xml_entry(entry_elem)
                    if parsed:
                        entry = self._make_entry(
                            parsed["entry_id"],
                            parsed["entry_type"],
                            parsed["entry_data"],
                            list_version,
                        )
                        entries.append(entry)
        else:
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                parsed = _parse_csv_row(row)
                if parsed:
                    entry = self._make_entry(
                        parsed["entry_id"],
                        parsed["entry_type"],
                        parsed["entry_data"],
                        list_version,
                    )
                    entries.append(entry)

        return list_version, entries
