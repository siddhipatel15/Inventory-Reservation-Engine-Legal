"""Departmental budget service with Decimal precision and row-locked overspend prevention."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.v4_enterprise import Budget, BudgetTransaction
from app.services.audit_service import AuditService
from app.utils.datetime_utils import utc_now


def compute_remaining_budget(allocated: Decimal, committed: Decimal, actual: Decimal) -> Decimal:
    return allocated - committed - actual


class BudgetService:
    """Operational procurement budgeting (not a full general-ledger accounting system)."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)

    def create_budget(
        self,
        *,
        name: str,
        financial_year: str,
        allocated_amount: Decimal,
        currency: str,
        department_id: uuid.UUID | None,
        cost_center_id: uuid.UUID | None,
        warehouse_id: uuid.UUID | None,
        owner_id: uuid.UUID | None,
        actor_id: uuid.UUID,
    ) -> Budget:
        if allocated_amount < Decimal("0"):
            raise AppException(status_code=400, code="INVALID_AMOUNT", message_key="validation.failed")
        budget = Budget(
            name=name.strip(),
            financial_year=financial_year.strip(),
            allocated_amount=allocated_amount,
            committed_amount=Decimal("0.00"),
            actual_expenditure=Decimal("0.00"),
            currency=currency.upper()[:8],
            department_id=department_id,
            cost_center_id=cost_center_id,
            warehouse_id=warehouse_id,
            owner_id=owner_id,
            status="ACTIVE",
            version=1,
        )
        self.db.add(budget)
        self.db.flush()
        self.db.add(
            BudgetTransaction(
                budget_id=budget.id,
                transaction_type="ALLOCATED",
                amount=allocated_amount,
                actor_id=actor_id,
                reason="Initial allocation",
            )
        )
        self.audit.record(action="budget.created", resource_type="budget", resource_id=budget.id, actor_id=actor_id)
        self.db.commit()
        return budget

    def commit_funds(
        self,
        *,
        budget_id: uuid.UUID,
        amount: Decimal,
        reference_type: str,
        reference_id: str,
        actor_id: uuid.UUID,
        reason: str,
    ) -> Budget:
        """Atomically lock budget row and verify funds before committing PO spend."""
        if amount <= Decimal("0"):
            raise AppException(status_code=400, code="INVALID_AMOUNT", message_key="validation.failed")

        budget = self.db.execute(
            select(Budget).where(Budget.id == budget_id).with_for_update().execution_options(populate_existing=True)
        ).scalar_one_or_none()
        if budget is None:
            raise AppException(status_code=404, code="BUDGET_NOT_FOUND", message_key="budget.not_found")
        if amount > budget.remaining_amount:
            self.db.rollback()
            raise AppException(
                status_code=409,
                code="BUDGET_LIMIT_EXCEEDED",
                message_key="budget.limit_exceeded",
                details={"requested": str(amount), "remaining": str(budget.remaining_amount)},
            )

        budget.committed_amount += amount
        budget.version += 1
        budget.updated_at = utc_now()
        self.db.add(
            BudgetTransaction(
                budget_id=budget.id,
                transaction_type="COMMITMENT",
                amount=amount,
                reference_type=reference_type,
                reference_id=reference_id,
                actor_id=actor_id,
                reason=reason,
            )
        )
        self.audit.record(
            action="budget.committed",
            resource_type="budget",
            resource_id=budget.id,
            actor_id=actor_id,
            metadata={"amount": str(amount), "reference": reference_id},
        )
        self.db.commit()
        return budget
