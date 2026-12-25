"""Repeatable synthetic demo data seeder for corporate law firm inventory."""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import select  # noqa: E402

from app.core.database import get_session_factory  # noqa: E402
from app.core.logging import configure_logging, get_logger  # noqa: E402
from app.models.category import Category  # noqa: E402
from app.models.enums import UserRole  # noqa: E402
from app.models.inventory import Inventory  # noqa: E402
from app.models.supplier import Supplier  # noqa: E402
from app.models.user import User  # noqa: E402
from app.security.password_hashing import hash_password  # noqa: E402

CATEGORIES = [
    ("Stationery", "Everyday legal office stationery and paper goods."),
    ("Reference Books", "Corporate, tax, and commercial law references."),
    ("Equipment", "Office laptops, printers, and shared hardware."),
    ("Storage", "Archive boxes and closed case-file storage supplies."),
    ("Security & ID", "Employee badge holders and visitor passes."),
]

SUPPLIERS = [
    ("Apex Legal Supplies Ltd.", "orders@apexlegal.example.test", "+91-79-5550-0101"),
    ("Meridian Office Tech", "sales@meridian.example.test", "+91-79-5550-0102"),
    ("Chambers Archive Co.", "support@chambers.example.test", "+91-79-5550-0103"),
]

SAMPLE_INVENTORY = [
    ("LEG-001", "Legal Document Folder", "Stationery", 100, 15, "pack", "12.50"),
    ("LEG-002", "Case File Cover", "Stationery", 120, 20, "pack", "9.75"),
    ("LEG-003", "A4 Printer Paper Ream", "Stationery", 50, 10, "ream", "6.20"),
    ("LEG-004", "Printer Cartridge (Black)", "Equipment", 18, 5, "unit", "48.00"),
    ("LEG-005", "Office Laptop", "Equipment", 10, 3, "unit", "1150.00"),
    ("LEG-006", "Archive Storage Box", "Storage", 40, 10, "box", "15.00"),
    ("LEG-007", "Document Binding Comb Set", "Stationery", 60, 12, "set", "11.00"),
    ("LEG-008", "Corporate Law Reference Book", "Reference Books", 25, 5, "copy", "85.00"),
    ("LEG-009", "ID Card Holder", "Security & ID", 80, 15, "unit", "2.50"),
    ("LEG-010", "Legal Size Kraft Envelopes", "Stationery", 200, 30, "pack", "8.00"),
]


def seed_all() -> None:
    configure_logging()
    logger = get_logger(__name__)
    session = get_session_factory()()
    inserted_inv = 0
    skipped_inv = 0
    try:
        cat_map: dict[str, Category] = {}
        for name, desc in CATEGORIES:
            existing = session.execute(select(Category).where(Category.name == name)).scalar_one_or_none()
            if existing is None:
                existing = Category(name=name, description=desc)
                session.add(existing)
                session.flush()
            cat_map[name] = existing

        sup_objs: list[Supplier] = []
        for name, email, phone in SUPPLIERS:
            existing_s = session.execute(select(Supplier).where(Supplier.name == name)).scalar_one_or_none()
            if existing_s is None:
                existing_s = Supplier(name=name, email=email, phone=phone, is_active=True)
                session.add(existing_s)
                session.flush()
            sup_objs.append(existing_s)

        for idx, (sku, name, cat_name, qty, thresh, unit, price) in enumerate(SAMPLE_INVENTORY):
            existing_i = session.execute(select(Inventory).where(Inventory.sku == sku)).scalar_one_or_none()
            if existing_i is not None:
                skipped_inv += 1
                continue
            session.add(
                Inventory(
                    sku=sku,
                    name=name,
                    description=f"Synthetic demonstration item: {name}.",
                    category=cat_name,
                    category_id=cat_map[cat_name].id,
                    supplier_id=sup_objs[idx % len(sup_objs)].id,
                    unit=unit,
                    unit_price=Decimal(price),
                    low_stock_threshold=thresh,
                    total_stock=qty,
                    reserved_stock=0,
                    version=1,
                    is_active=True,
                )
            )
            inserted_inv += 1

        # Optional demo users only when explicitly opted in via environment variables.
        if os.getenv("DEMO_SEED_ENABLED", "false").lower() == "true":
            demo_users = [
                ("Demo Admin", os.getenv("DEMO_ADMIN_EMAIL"), os.getenv("DEMO_ADMIN_PASSWORD"), UserRole.ADMIN.value),
                ("Demo Manager", os.getenv("DEMO_MANAGER_EMAIL"), os.getenv("DEMO_MANAGER_PASSWORD"), UserRole.INVENTORY_MANAGER.value),
                ("Demo Staff", os.getenv("DEMO_STAFF_EMAIL"), os.getenv("DEMO_STAFF_PASSWORD"), UserRole.STAFF.value),
            ]
            for full_name, email, pw, role in demo_users:
                if not email or not pw:
                    continue
                exists_u = session.execute(select(User).where(User.email == email.lower())).scalar_one_or_none()
                if exists_u is None:
                    session.add(
                        User(
                            full_name=full_name,
                            email=email.lower(),
                            password_hash=hash_password(pw),
                            role=role,
                            preferred_language="en",
                            is_active=True,
                        )
                    )

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    logger.info("Seed finished: inserted=%d skipped=%d", inserted_inv, skipped_inv)
    print(f"Seed complete: {inserted_inv} inserted, {skipped_inv} already present.")


if __name__ == "__main__":
    seed_all()
