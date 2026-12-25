"""CLI wrapper running inventory reconciliation and printing JSON summary."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import get_session_factory  # noqa: E402
from app.services.reconciliation_service import ReconciliationService  # noqa: E402


def main() -> int:
    session = get_session_factory()()
    try:
        report = ReconciliationService(session).run_reconciliation(actor_id=None)
        print(json.dumps(report, indent=2))
        return 0 if report["is_consistent"] else 1
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
