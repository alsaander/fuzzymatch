from datetime import datetime
from typing import Any

from app.ingestion.base import BaseIngester
from app.ingestion.parser import parse_sdn_xml
import tempfile


class OFACIngester(BaseIngester):
    list_id: str = "OFAC_SDN"
    url: str = "https://www.treasury.gov/ofac/downloads/sdn.xml"
    entry_id_prefix: str = "OFAC"

    def parse(self, raw: bytes) -> tuple[str | None, list[dict[str, Any]]]:
        with tempfile.NamedTemporaryFile(suffix=".xml", delete=False) as f:
            f.write(raw)
            f.flush()
            filepath = f.name
        try:
            publish_date, count, entries = parse_sdn_xml(filepath)
            list_version = (
                f"{publish_date}T00:00:00Z"
                if publish_date
                else datetime.now().strftime("%Y-%m-%dT00:00:00Z")
            )
            for entry in entries:
                entry["list_version"] = list_version
            return list_version, entries
        finally:
            import os
            os.unlink(filepath)
