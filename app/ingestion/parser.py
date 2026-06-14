from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Iterator

from app.engine.normalizer import normalize_name

NS = "{https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/XML}"

ENTRY_TYPE_MAP: dict[str, str] = {
    "Individual": "INDIVIDUAL",
    "Entity": "ENTITY",
    "Vessel": "ENTITY",
    "Aircraft": "ENTITY",
}


def parse_publish_date(root: ET.Element) -> str | None:
    info = root.find(f"{NS}publshInformation")
    if info is not None:
        date_el = info.find(f"{NS}Publish_Date")
        if date_el is not None and date_el.text:
            try:
                dt = datetime.strptime(date_el.text.strip(), "%m/%d/%Y")
                return dt.strftime("%Y-%m-%d")
            except ValueError:
                return date_el.text.strip()
    return None


def _find_text(parent: ET.Element, tag: str) -> str | None:
    el = parent.find(f"{NS}{tag}")
    return el.text.strip() if el is not None and el.text else None


def _parse_aka_list(entry: ET.Element) -> list[dict[str, Any]]:
    aka_list = entry.find(f"{NS}akaList")
    if aka_list is None:
        return []
    results: list[dict[str, Any]] = []
    for aka in aka_list.findall(f"{NS}aka"):
        first = _find_text(aka, "firstName") or ""
        last = _find_text(aka, "lastName") or ""
        full = " ".join(p for p in (first, last) if p)
        results.append({
            "alias_id": _find_text(aka, "uid") or "",
            "type": _find_text(aka, "type") or "a.k.a.",
            "category": _find_text(aka, "category") or "strong",
            "firstName": first,
            "lastName": last,
            "full": full,
        })
    return results


def _parse_address_list(entry: ET.Element) -> list[dict[str, Any]]:
    addr_list = entry.find(f"{NS}addressList")
    if addr_list is None:
        return []
    results: list[dict[str, Any]] = []
    for addr in addr_list.findall(f"{NS}address"):
        results.append({
            "uid": _find_text(addr, "uid") or "",
            "address1": _find_text(addr, "address1") or "",
            "address2": _find_text(addr, "address2") or "",
            "address3": _find_text(addr, "address3") or "",
            "city": _find_text(addr, "city") or "",
            "stateOrProvince": _find_text(addr, "stateOrProvince") or "",
            "postalCode": _find_text(addr, "postalCode") or "",
            "country": _find_text(addr, "country") or "",
        })
    return results


def _parse_program_list(entry: ET.Element) -> list[str]:
    prog_list = entry.find(f"{NS}programList")
    if prog_list is None:
        return []
    return [
        prog.text.strip()
        for prog in prog_list.findall(f"{NS}program")
        if prog.text
    ]


def _parse_id_list(entry: ET.Element) -> list[dict[str, str]]:
    id_list = entry.find(f"{NS}idList")
    if id_list is None:
        return []
    results: list[dict[str, str]] = []
    for id_el in id_list.findall(f"{NS}id"):
        results.append({
            "uid": _find_text(id_el, "uid") or "",
            "idType": _find_text(id_el, "idType") or "",
            "idNumber": _find_text(id_el, "idNumber") or "",
        })
    return results


def _parse_citizenship_list(entry: ET.Element) -> list[dict[str, str]]:
    cit_list = entry.find(f"{NS}citizenshipList")
    if cit_list is None:
        return []
    results: list[dict[str, str]] = []
    for cit in cit_list.findall(f"{NS}citizenship"):
        results.append({
            "uid": _find_text(cit, "uid") or "",
            "country": _find_text(cit, "country") or "",
            "mainEntry": _find_text(cit, "mainEntry") or "false",
        })
    return results


def _parse_date_of_birth_list(entry: ET.Element) -> list[dict[str, str]]:
    dob_list = entry.find(f"{NS}dateOfBirthList")
    if dob_list is None:
        return []
    results: list[dict[str, str]] = []
    for dob_item in dob_list.findall(f"{NS}dateOfBirthItem"):
        results.append({
            "uid": _find_text(dob_item, "uid") or "",
            "dateOfBirth": _find_text(dob_item, "dateOfBirth") or "",
            "mainEntry": _find_text(dob_item, "mainEntry") or "false",
        })
    return results


def _parse_place_of_birth_list(entry: ET.Element) -> list[dict[str, str]]:
    pob_list = entry.find(f"{NS}placeOfBirthList")
    if pob_list is None:
        return []
    results: list[dict[str, str]] = []
    for pob in pob_list.findall(f"{NS}placeOfBirthItem"):
        results.append({
            "uid": _find_text(pob, "uid") or "",
            "placeOfBirth": _find_text(pob, "placeOfBirth") or "",
            "mainEntry": _find_text(pob, "mainEntry") or "false",
        })
    return results


def _parse_nationality_list(entry: ET.Element) -> list[dict[str, str]]:
    nat_list = entry.find(f"{NS}nationalityList")
    if nat_list is None:
        return []
    results: list[dict[str, str]] = []
    for nat in nat_list.findall(f"{NS}nationality"):
        results.append({
            "uid": _find_text(nat, "uid") or "",
            "country": _find_text(nat, "country") or "",
            "mainEntry": _find_text(nat, "mainEntry") or "false",
        })
    return results


def _build_names_block(
    first_name: str | None,
    last_name: str | None,
    title: str | None,
    akas: list[dict[str, Any]],
) -> dict[str, Any]:
    full = " ".join(p for p in (first_name, last_name) if p)
    primary = {
        "full": full or last_name or "UNKNOWN",
        "given": first_name or None,
        "family": last_name or None,
        "script": "LATIN",
    }
    aliases = []
    for aka in akas:
        aliases.append({
            "alias_id": aka["alias_id"],
            "full": aka["full"],
            "script": "LATIN",
            "quality": "STRONG" if aka["category"] in ("strong", "Strong") else "WEAK",
        })
    return {"primary": primary, "aliases": aliases, "title": title}


def _collect_nationalities(
    citizenships: list[dict[str, str]],
    nationalities: list[dict[str, str]],
) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for c in citizenships:
        name = c.get("country", "").strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    for n in nationalities:
        name = n.get("country", "").strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def parse_entry(entry: ET.Element) -> dict[str, Any] | None:
    uid = _find_text(entry, "uid")
    if not uid:
        return None

    last_name = _find_text(entry, "lastName") or ""
    first_name = _find_text(entry, "firstName")
    title = _find_text(entry, "title")
    sdn_type = _find_text(entry, "sdnType") or "Entity"

    program_list = _parse_program_list(entry)
    akas = _parse_aka_list(entry)
    addresses = _parse_address_list(entry)
    ids = _parse_id_list(entry)
    citizenships = _parse_citizenship_list(entry)
    dob_items = _parse_date_of_birth_list(entry)
    pob_items = _parse_place_of_birth_list(entry)
    nationalities = _parse_nationality_list(entry)

    nationality_list = _collect_nationalities(citizenships, nationalities)

    names_block = _build_names_block(first_name, last_name, title, akas)

    if first_name:
        full_name = f"{last_name}, {first_name}"
    else:
        full_name = last_name or "UNKNOWN"

    entry_type = ENTRY_TYPE_MAP.get(sdn_type, "ENTITY")

    dob_list = [d["dateOfBirth"] for d in dob_items if d["dateOfBirth"]]

    entry_data: dict[str, Any] = {
        "names": names_block,
        "programs": program_list,
        "addresses": addresses,
        "ids": ids,
        "date_of_birth": dob_list[0] if dob_list else None,
        "date_of_birth_list": dob_list,
        "place_of_birth_list": [p["placeOfBirth"] for p in pob_items if p["placeOfBirth"]],
        "nationality": nationality_list,
    }

    norm = normalize_name(full_name)
    normalized_data: dict[str, Any] = {
        "tokens": norm["tokens"],
        "permutations": norm["permutations"],
        "phonetic_keys": norm["phonetic_keys"],
    }

    alias_norms = []
    for aka in akas:
        if aka["full"]:
            an = normalize_name(aka["full"])
            alias_norms.append({
                "tokens": an["tokens"],
                "permutations": an["permutations"],
                "phonetic_keys": an["phonetic_keys"],
                "full": aka["full"],
            })
    normalized_data["alias_norms"] = alias_norms

    return {
        "entry_id": f"OFAC-SDN-{uid}",
        "list_id": "OFAC_SDN",
        "entry_type": entry_type,
        "entry_data": entry_data,
        "normalized_data": normalized_data,
    }


def parse_sdn_xml(filepath: str) -> tuple[str | None, int, list[dict[str, Any]]]:
    tree = ET.parse(filepath)
    root = tree.getroot()

    publish_date = parse_publish_date(root)
    entries: list[dict[str, Any]] = []

    for sdn_entry in root.findall(f"{NS}sdnEntry"):
        parsed = parse_entry(sdn_entry)
        if parsed is not None:
            entries.append(parsed)

    return publish_date, len(entries), entries
