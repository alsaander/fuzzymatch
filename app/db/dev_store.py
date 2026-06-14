from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

from app.engine.normalizer import normalize_name

_SEED_ENTRIES: list[dict[str, Any]] = [
    {
        "entry_id": "OFAC-SDN-10001",
        "list_id": "OFAC_SDN",
        "list_version": "2026-06-12T00:00:00Z",
        "entry_type": "INDIVIDUAL",
        "entry_data": {
            "names": {
                "primary": {"full": "PETROV, Vladimir Aleksandrovich", "given": "Vladimir", "family": "Petrov", "script": "LATIN"},
                "aliases": [
                    {"alias_id": "A001", "full": "\u041f\u0415\u0422\u0420\u041e\u0412 \u0412\u043b\u0430\u0434\u0438\u043c\u0438\u0440 \u0410\u043b\u0435\u043a\u0441\u0430\u043d\u0434\u0440\u043e\u0432\u0438\u0447", "script": "CYRILLIC", "quality": "STRONG"},
                    {"alias_id": "A002", "full": "Vladimir Petrov", "script": "LATIN", "quality": "WEAK"},
                ],
            },
            "date_of_birth": "1972-04-15",
            "nationality": ["RU"],
            "programs": ["UKRAINE-EO13685"],
            "designation_date": "2022-03-01",
        },
        "is_active": True,
    },
    {
        "entry_id": "OFAC-SDN-10002",
        "list_id": "OFAC_SDN",
        "list_version": "2026-06-12T00:00:00Z",
        "entry_type": "INDIVIDUAL",
        "entry_data": {
            "names": {"primary": {"full": "QADDAFI, Muammar", "given": "Muammar", "family": "Qaddafi", "script": "LATIN"}},
            "date_of_birth": "1942-06-07",
            "nationality": ["LY"],
            "programs": ["LIBYA-EO13566"],
            "designation_date": "2011-02-25",
        },
        "is_active": True,
    },
    {
        "entry_id": "EU-CONS-20001",
        "list_id": "EU_CONSOLIDATED",
        "list_version": "2026-06-11T00:00:00Z",
        "entry_type": "INDIVIDUAL",
        "entry_data": {
            "names": {"primary": {"full": "JOHN SMITH", "given": "John", "family": "Smith", "script": "LATIN"}},
            "date_of_birth": "1980-01-15",
            "nationality": ["GB"],
            "programs": ["CYBER-EO"],
            "designation_date": "2023-06-01",
        },
        "is_active": True,
    },
    {
        "entry_id": "PEP-GLOBAL-30001",
        "list_id": "PEP_GLOBAL",
        "list_version": "2026-06-12T00:00:00Z",
        "entry_type": "ENTITY",
        "entry_data": {
            "names": {"primary": {"full": "ALPHA HOLDINGS LIMITED", "family": "Alpha Holdings Limited", "script": "LATIN"}},
            "nationality": ["CY"],
            "programs": ["PEP_MONITORING"],
            "designation_date": "2024-01-01",
        },
        "is_active": True,
    },
]

_DATA_FILE = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "sdn_entries.json")
)


def _normalize_entries(entries: list[dict[str, Any]]) -> None:
    for entry in entries:
        if "normalized_data" in entry:
            continue
        primary = entry.get("entry_data", {}).get("names", {}).get("primary", {})
        full_name = primary.get("full", "")
        if not full_name:
            continue
        norm = normalize_name(full_name)
        entry["normalized_data"] = {
            "tokens": norm["tokens"],
            "permutations": norm["permutations"],
            "phonetic_keys": norm["phonetic_keys"],
        }
        aliases = entry.get("entry_data", {}).get("names", {}).get("aliases", [])
        alias_norms = []
        for a in aliases:
            an = normalize_name(a.get("full", ""))
            alias_norms.append({
                "tokens": an["tokens"],
                "permutations": an["permutations"],
                "phonetic_keys": an["phonetic_keys"],
            })
        entry["normalized_data"]["alias_norms"] = alias_norms


class DevStore:
    def __init__(self, data_file: str | None = None) -> None:
        self.entries: list[dict[str, Any]] = []
        self.list_meta: dict[str, dict] = {}
        self.audit_log: list[dict] = []
        self._load(data_file)

    def _load(self, data_file: str | None) -> None:
        filepath = data_file or _DATA_FILE
        if filepath and os.path.isfile(filepath):
            try:
                with open(filepath) as f:
                    raw = json.load(f)
                entries = raw if isinstance(raw, list) else raw.get("entries", [])
                _normalize_entries(entries)
                self.entries = entries
                self._rebuild_meta()
                src = os.path.basename(filepath)
                print(f"  DevStore: loaded {len(entries)} entries from {src}")
                return
            except Exception as e:
                print(f"  DevStore: failed to load {filepath}: {e}")

        self._build_from_seed()

    def _rebuild_meta(self) -> None:
        self.list_meta = {}
        for entry in self.entries:
            lid = entry.get("list_id", "UNKNOWN")
            lv = entry.get("list_version", "")
            if lid not in self.list_meta:
                self.list_meta[lid] = {
                    "list_id": lid,
                    "list_version": lv,
                    "entry_count": 0,
                    "ingested_at": datetime.utcnow().isoformat(),
                }
            self.list_meta[lid]["entry_count"] += 1

    def _build_from_seed(self) -> None:
        for raw in _SEED_ENTRIES:
            entry = dict(raw)
            _normalize_entries([entry])
            self.entries.append(entry)
            lid = entry["list_id"]
            if lid not in self.list_meta:
                self.list_meta[lid] = {
                    "list_id": lid,
                    "list_version": entry.get("list_version", ""),
                    "entry_count": 0,
                    "ingested_at": datetime.utcnow().isoformat(),
                }
            self.list_meta[lid]["entry_count"] += 1

    def _tokens_overlap(self, a: list[str], b: list[str]) -> bool:
        return bool(set(a) & set(b))

    def _phonetic_overlap(self, a: list[str], b: list[str]) -> bool:
        return bool(set(a) & set(b))

    async def get_candidates(
        self, input_norm: dict, list_ids: list[str], max_candidates: int = 500
    ) -> list[dict]:
        results: list[dict] = []
        for entry in self.entries:
            if entry.get("list_id") not in list_ids:
                continue
            if not entry.get("is_active", True):
                continue
            nd = entry.get("normalized_data") or {}
            tok_match = self._tokens_overlap(input_norm.get("tokens", []), nd.get("tokens", []))
            ph_match = self._phonetic_overlap(input_norm.get("phonetic_keys", []), nd.get("phonetic_keys", []))
            if tok_match or ph_match:
                results.append(entry)
                if len(results) >= max_candidates:
                    break
        return results[:max_candidates]

    async def get_list_versions(self, list_ids: list[str]) -> dict[str, str]:
        return {
            lid: str(self.list_meta[lid]["list_version"]) if lid in self.list_meta else "unknown"
            for lid in list_ids
        }

    async def get_list_metadata(self) -> list[dict]:
        return list(self.list_meta.values())

    async def write_audit(self, record: dict) -> None:
        self.audit_log.append(dict(record))

    async def get_audit(self, audit_id: str) -> dict | None:
        for r in self.audit_log:
            if r.get("audit_id") == audit_id:
                return r
        return None


dev_store = DevStore()
