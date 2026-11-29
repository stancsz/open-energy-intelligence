from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://openenergy:openenergy-dev-only@localhost:15432/openenergy")
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", "104857600"))
CATALOG_PATH = Path(os.getenv("PRODUCT_CATALOG_PATH", PROJECT_ROOT / "docs/research/product-catalog.csv"))
SCHEMA_PATH = Path(os.getenv("DATABASE_SCHEMA_PATH", PROJECT_ROOT / "backend/sql/schema.sql"))
SAMPLE_PATH = PROJECT_ROOT / "data/sample/texas-synthetic-assets.geojson"
