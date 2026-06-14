import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from app.ingestion.base import BaseIngester


def _find_text(parent: ET.Element, tag: str) -> str | None:
    for child in parent.iter():
        if child.tag.endswith(f"}}{tag}") or child.tag == tag:
            if child.text and child.text.strip():
                return child.text.strip()
    return None


def _collect_texts(parent: ET.Element, tag: str) -> list[str]:
    vals: list[str] = []
    for child in parent.iter():
        if child.tag.endswith(f"}}{tag}") or child.tag == tag:
            if child.text and child.text.strip():
                vals.append(child.text.strip())
    return vals


class EUIngester(BaseIngester):
    list_id: str = "EU_CONSOLIDATED"
    url: str = "https://data.europa.eu/data/datasets/financialsanctions"
    entry_id_prefix: str = "EU"

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        root = ET.fromstring(raw)
        entries: list[dict[str, Any]] = []
        list_version = datetime.now().strftime("%Y-%m-%dT00:00:00Z")

        for entry_elem in root.iter():
            tag = entry_elem.tag.split("}")[-1] if "}" in entry_elem.tag else entry_elem.tag
            if tag not in ("sanctionsEntry", "entity", "person"):
                continue

            logical_id = (
                _find_text(entry_elem, "logicalId")
                or _find_text(entry_elem, "id")
                or _find_text(entry_elem, "uuid")
            )
            if not logical_id:
                continue

            name = _find_text(entry_elem, "nameAlias") or _find_text(entry_elem, "name") or ""
            first = _find_text(entry_elem, "firstName") or ""
            last = _find_text(entry_elem, "lastName") or ""
            full_name = name or " ".join(p for p in (first, last) if p) or "UNKNOWN"

            dobs = _collect_texts(entry_elem, "birthdate")
            nats = _collect_texts(entry_elem, "citizenship")

            is_entity = tag == "entity" or bool(_find_text(entry_elem, "entityType"))
            entry_type = "ENTITY" if is_entity else "INDIVIDUAL"

            names = {
                "primary": {
                    "full": full_name,
                    "given": first or None,
                    "family": last or None,
                },
                "aliases": [],
            }

            entry_data: dict[str, Any] = {
                "names": names,
                "date_of_birth": dobs[0] if dobs else None,
                "nationality": nats,
                "programs": ["EU_SANCTIONS"],
            }

            entry = self._make_entry(logical_id, entry_type, entry_data, list_version)
            entries.append(entry)

        return list_version, entries
