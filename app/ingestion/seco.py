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


def _find_texts(parent: ET.Element, tag: str) -> list[str]:
    vals: list[str] = []
    for child in parent.iter():
        if child.tag.endswith(f"}}{tag}") or child.tag == tag:
            if child.text and child.text.strip():
                vals.append(child.text.strip())
    return vals


class SECOIngester(BaseIngester):
    list_id: str = "SECO"
    url: str = "https://www.seco.admin.ch/seco/en/home/Aussenwirtschaftspolitik_Wirtschaftliche_Zusammenarbeit/Wirtschaftsbeziehungen/exportkontrollen-und-sanktionen/sanktionen-embargos.html"
    entry_id_prefix: str = "SECO"

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        root = ET.fromstring(raw)
        entries: list[dict[str, Any]] = []
        list_version = datetime.now().strftime("%Y-%m-%dT00:00:00Z")

        for entry_elem in root.iter():
            tag = entry_elem.tag.split("}")[-1] if "}" in entry_elem.tag else entry_elem.tag
            if tag not in ("sanctionEntry", "person", "legalPerson", "entity"):
                continue

            ssid = _find_text(entry_elem, "ssid") or _find_text(entry_elem, "id")
            if not ssid:
                continue

            first = _find_text(entry_elem, "firstName") or ""
            last = _find_text(entry_elem, "lastName") or ""
            entity_name = _find_text(entry_elem, "name") or _find_text(entry_elem, "entityName") or ""
            full_name = entity_name or " ".join(p for p in (first, last) if p) or "UNKNOWN"

            dobs = _find_texts(entry_elem, "dateOfBirth")
            nats = _find_texts(entry_elem, "nationality")
            programs = _find_texts(entry_elem, "program") or _find_texts(entry_elem, "sanctionProgram")

            is_entity = bool(entity_name) or tag in ("legalPerson", "entity")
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
                "programs": programs or ["SECO_SANCTIONS"],
            }

            entry = self._make_entry(ssid, entry_type, entry_data, list_version)
            entries.append(entry)

        return list_version, entries
