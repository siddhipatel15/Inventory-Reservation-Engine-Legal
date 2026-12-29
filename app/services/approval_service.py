"""Configurable single/multi-level approval workflow with separation of duties."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.enterprise import ApprovalHistory, ApprovalRequest, ApprovalStep
from app.models.enums import ApprovalStatus
from app.security.authorization import ensure_not_self_approval
from app.services.audit_service import AuditService
from app.services.outbox_service import OutboxService
from app.utils.datetime_utils import utc_now


class ApprovalService:
    """Handles approval request creation, step decisions, comments, and history."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditService(db)
        self.outbox = OutboxService(db)

    def create_request(
        self,
        *,
        resource_type: str,
        resource_id: str,
        requested_by: uuid.UUID,
        required_roles: list[str],
        warehouse_id: uuid.UUID | None = None,
        reason: str | None = None,
        expires_hours: int = 48,
    ) -> ApprovalRequest:
        req = ApprovalRequest(
            resource_type=resource_type,
            resource_id=str(resource_id),
            requested_by=requested_by,
            warehouse_id=warehouse_id,
            required_levels=max(1, len(required_roles)),
            current_level=1,
            status=ApprovalStatus.PENDING.value,
            reason=reason,
            expires_at=utc_now() + timedelta(hours=expires_hours),
            metadata_json={},
        )
        self.db.add(req)
        self.db.flush()
        for idx, role in enumerate(required_roles or ["ADMIN"], start=1):
            self.db.add(
                ApprovalStep(
                    approval_request_id=req.id,
                    level=idx,
                    required_role=role,
                    status=ApprovalStatus.PENDING.value,
                )
            )
        self.db.add(ApprovalHistory(approval_request_id=req.id, actor_id=requested_by, action="CREATED", comment=reason))
        self.outbox.enqueue(
            event_type="ApprovalRequested",
            aggregate_type="approval_request",
            aggregate_id=req.id,
            payload={"resource_type": resource_type, "resource_id": str(resource_id)},
        )
        self.db.commit()
        return req

    def decide(
        self,
        *,
        request_id: uuid.UUID,
        approver_id: uuid.UUID,
        approve: bool,
        comment: str | None = None,
    ) -> ApprovalRequest:
        req = self.db.execute(
            select(ApprovalRequest).where(ApprovalRequest.id == request_id).with_for_update()
        ).scalar_one_or_none()
        if req is None:
            raise AppException(status_code=404, code="APPROVAL_NOT_FOUND", message_key="approval.not_found")
        if req.status != ApprovalStatus.PENDING.value:
            raise AppException(status_code=409, code="APPROVAL_CLOSED", message_key="approval.closed")

        ensure_not_self_approval(requester_id=req.requested_by, approver_id=approver_id)

        step = self.db.execute(
            select(ApprovalStep)
            .where(
                ApprovalStep.approval_request_id == req.id,
                ApprovalStep.level == req.current_level,
            )
            .with_for_update()
        ).scalar_one_or_none()
        now = utc_now()
        if step is not None:
            step.status = ApprovalStatus.APPROVED.value if approve else ApprovalStatus.REJECTED.value
            step.decided_by = approver_id
            step.decided_at = now
            step.comment = comment

        action = "APPROVED" if approve else "REJECTED"
        if not approve:
            req.status = ApprovalStatus.REJECTED.value
        elif req.current_level >= req.required_levels:
            req.status = ApprovalStatus.APPROVED.value
        else:
            req.current_level += 1

        req.updated_at = now
        self.db.add(ApprovalHistory(approval_request_id=req.id, actor_id=approver_id, action=action, comment=comment))
        self.outbox.enqueue(
            event_type="ApprovalCompleted",
            aggregate_type="approval_request",
            aggregate_id=req.id,
            payload={"status": req.status, "resource_type": req.resource_type, "resource_id": req.resource_id},
        )
        self.audit.record(
            action=f"approval.{action.lower()}",
            resource_type="approval_request",
            resource_id=req.id,
            actor_id=approver_id,
            metadata={"status": req.status},
        )
        self.db.commit()
        return req
