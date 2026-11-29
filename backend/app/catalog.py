from __future__ import annotations

import csv
from pathlib import Path
from typing import Any


def load_catalog(path: Path, query: str | None = None, portfolio: str | None = None) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    q = (query or "").strip().casefold()
    p = (portfolio or "").strip().casefold()
    if q:
        rows = [row for row in rows if q in " ".join(row.values()).casefold()]
    if p:
        rows = [row for row in rows if p in row.get("portfolio", "").casefold()]
    return rows
