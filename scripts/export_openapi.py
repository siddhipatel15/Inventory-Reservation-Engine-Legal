"""Export the actual FastAPI OpenAPI schema to docs/openapi.json."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://inventory_user:placeholder@localhost:5432/inventory_db"
)

from app.main import create_app  # noqa: E402


def main() -> None:
    app = create_app()
    out_path = PROJECT_ROOT / "docs" / "openapi.json"
    out_path.write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
    print(f"Exported OpenAPI schema to {out_path}")


if __name__ == "__main__":
    main()
