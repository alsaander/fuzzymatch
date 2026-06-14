import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any

from app.ingestion.base import BaseIngester

NS = "{https://www.un.org/securitycouncil/sanctions}"  # typical UN SC namespace


def _find_text(parent: ET.Element, tag: str, ns: str = NS) -> str | None:
    el = parent.find(f"{ns}{tag}")
    return el.text.strip() if el is not None and el.text else None


def _find_text_any_ns(parent: ET.Element, tag: str) -> str | None:
    for child in parent.iter():
        if child.tag.endswith(f"}}{tag}") or child.tag == tag:
            if child.text:
                return child.text.strip()
    return None


def _extract_names(entry: ET.Element) -> dict[str, Any]:
    first = _find_text_any_ns(entry, "FIRST_NAME") or ""
    second = _find_text_any_ns(entry, "SECOND_NAME") or ""
    third = _find_text_any_ns(entry, "THIRD_NAME") or ""
    fourth = _find_text_any_ns(entry, "FOURTH_NAME") or ""
    entity_alias = _find_text_any_ns(entry, "ENTITY_ALIAS") or ""
    full_name = " ".join(p for p in (first, second, third, fourth) if p)
    return {
        "primary": {
            "full": full_name or entity_alias or "UNKNOWN",
            "given": first or None,
            "family": second or None,
        },
        "aliases": [],
    }


def _collect_nationalities(entry: ET.Element) -> list[str]:
    nats: list[str] = []
    for el in entry.iter():
        if el.tag.endswith("}NATIONALITY") or el.tag == "NATIONALITY":
            if el.text and el.text.strip():
                nats.append(el.text.strip())
    return nats


def _collect_dobs(entry: ET.Element) -> list[str]:
    dobs: list[str] = []
    for el in entry.iter():
        tag = el.tag.split("}")[-1] if "}" in el.tag else el.tag
        if tag in ("INDIVIDUAL_DATE_OF_BIRTH", "DATE_OF_BIRTH"):
            if el.text and el.text.strip():
                dobs.append(el.text.strip())
    return dobs


class UNIngester(BaseIngester):
    list_id: str = "UN_CONSOLIDATED"
    url: str = "https://www.un.org/securitycouncil/content/un-sc-consolidated-list"
    entry_id_prefix: str = "UN"

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        root = ET.fromstring(raw)
        entries: list[dict[str, Any]] = []
        list_version = datetime.now().strftime("%Y-%m-%dT00:00:00Z")

        for child in root.iter():
            tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
            if tag in ("INDIVIDUAL", "ENTITY", "INDIVIDUALS", "ENTITIES"):
                pass

        for entry_elem in root.iter():
            tag = entry_elem.tag.split("}")[-1] if "}" in entry_elem.tag else entry_elem.tag
            if tag not in ("INDIVIDUAL", "ENTITY"):
                continue

            data_id = _find_text_any_ns(entry_elem, "DATAID")
            if not data_id:
                continue

            entity_alias = _find_text_any_ns(entry_elem, "ENTITY_ALIAS")
            entry_type = "ENTITY" if entity_alias else "INDIVIDUAL"

            names = _extract_names(entry_elem)
            dobs = _collect_dobs(entry_elem)
            nats = _collect_nationalities(entry_elem)

            entry_data: dict[str, Any] = {
                "names": names,
                "date_of_birth": dobs[0] if dobs else None,
                "nationality": nats,
                "programs": ["UN_SANCTIONS"],
            }

            entry = self._make_entry(data_id, entry_type, entry_data, list_version)
            entries.append(entry)

        return list_version, entries
