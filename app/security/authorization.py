"""Deny-by-default enterprise RBAC, warehouse scoping, and separation-of-duties helpers."""

from __future__ import annotations

import uuid

from app.core.exceptions import PermissionDenied
from app.models.enums import UserRole

_ALL_PERMISSIONS: frozenset[str] = frozenset(
    {
        "users:read",
        "users:write",
        "audit:read",
        "reconciliation:run",
        "reconciliation:approve",
        "metrics:read",
        "system:admin",
        "branches:read",
        "branches:write",
        "warehouses:read",
        "warehouses:write",
        "transfers:read",
        "transfers:write",
        "transfers:approve",
        "categories:read",
        "categories:write",
        "suppliers:read",
        "suppliers:write",
        "procurement:read",
        "procurement:write",
        "procurement:approve",
        "procurement:receive",
        "products:read",
        "products:write",
        "inventory:read",
        "inventory:write",
        "inventory:history",
        "orders:read_all",
        "orders:read_own",
        "orders:write",
        "reservations:read_all",
        "reservations:read_own",
        "reservations:write",
        "reservations:manage_all",
        "waitlist:read",
        "waitlist:write",
        "approvals:read",
        "approvals:decide",
        "analytics:read",
        "forecasting:read",
        "forecasting:run",
        "reorder:read",
        "reorder:manage",
        "ai:assistant",
        "barcodes:read",
        "reports:export",
        "notifications:read",
    }
)

_MANAGER_CORE: frozenset[str] = frozenset(
    {
        "branches:read",
        "warehouses:read",
        "transfers:read",
        "transfers:write",
        "categories:read",
        "categories:write",
        "suppliers:read",
        "suppliers:write",
        "procurement:read",
        "procurement:write",
        "procurement:receive",
        "products:read",
        "products:write",
        "inventory:read",
        "inventory:write",
        "inventory:history",
        "orders:read_all",
        "orders:read_own",
        "orders:write",
        "reservations:read_all",
        "reservations:read_own",
        "reservations:write",
        "reservations:manage_all",
        "waitlist:read",
        "waitlist:write",
        "approvals:read",
        "analytics:read",
        "forecasting:read",
        "forecasting:run",
        "reorder:read",
        "reorder:manage",
        "ai:assistant",
        "barcodes:read",
        "reports:export",
        "notifications:read",
    }
)

ROLE_HIERARCHY: dict[str, frozenset[str]] = {
    UserRole.SUPER_ADMIN.value: _ALL_PERMISSIONS,
    UserRole.ADMIN.value: _ALL_PERMISSIONS,
    UserRole.BRANCH_MANAGER.value: _MANAGER_CORE
    | frozenset({"warehouses:write", "transfers:approve", "procurement:approve", "approvals:decide", "reconciliation:run", "reconciliation:approve"}),
    UserRole.WAREHOUSE_MANAGER.value: _MANAGER_CORE
    | frozenset({"transfers:approve", "reconciliation:run", "approvals:decide"}),
    UserRole.PROCUREMENT_MANAGER.value: frozenset(
        {
            "branches:read",
            "warehouses:read",
            "categories:read",
            "suppliers:read",
            "suppliers:write",
            "procurement:read",
            "procurement:write",
            "procurement:approve",
            "procurement:receive",
            "products:read",
            "inventory:read",
            "analytics:read",
            "forecasting:read",
            "reorder:read",
            "reorder:manage",
            "approvals:read",
            "approvals:decide",
            "ai:assistant",
            "reports:export",
            "notifications:read",
        }
    ),
    UserRole.INVENTORY_MANAGER.value: _MANAGER_CORE,
    UserRole.INVENTORY_STAFF.value: frozenset(
        {
            "branches:read",
            "warehouses:read",
            "categories:read",
            "products:read",
            "inventory:read",
            "transfers:read",
            "transfers:write",
            "procurement:receive",
            "orders:read_own",
            "orders:write",
            "reservations:read_own",
            "reservations:write",
            "waitlist:read",
            "waitlist:write",
            "barcodes:read",
            "ai:assistant",
            "notifications:read",
        }
    ),
    UserRole.AUDITOR.value: frozenset(
        {
            "branches:read",
            "warehouses:read",
            "categories:read",
            "suppliers:read",
            "products:read",
            "inventory:read",
            "inventory:history",
            "transfers:read",
            "procurement:read",
            "orders:read_all",
            "reservations:read_all",
            "approvals:read",
            "analytics:read",
            "forecasting:read",
            "reorder:read",
            "audit:read",
            "reports:export",
            "notifications:read",
        }
    ),
    UserRole.STAFF.value: frozenset(
        {
            "branches:read",
            "warehouses:read",
            "categories:read",
            "products:read",
            "inventory:read",
            "orders:read_own",
            "orders:write",
            "reservations:read_own",
            "reservations:write",
            "waitlist:read",
            "waitlist:write",
            "barcodes:read",
            "ai:assistant",
            "notifications:read",
        }
    ),
}


def has_permission(role: str, permission: str) -> bool:
    """Return True iff the role explicitly grants the requested permission."""
    return permission in ROLE_HIERARCHY.get(role, frozenset())


def ensure_permission(role: str, permission: str) -> None:
    """Raise PermissionDenied if the role lacks the required permission."""
    if not has_permission(role, permission):
        raise PermissionDenied(details={"required_permission": permission})


def ensure_resource_owner_or_manager(
    *,
    actor_id: uuid.UUID,
    actor_role: str,
    owner_id: uuid.UUID | None,
    manage_permission: str,
) -> None:
    """Allow access only to the resource owner or a role holding manage_permission."""
    if has_permission(actor_role, manage_permission):
        return
    if owner_id is not None and actor_id == owner_id:
        return
    raise PermissionDenied()


def ensure_not_self_approval(*, requester_id: uuid.UUID, approver_id: uuid.UUID) -> None:
    """Enforce separation of duties: requesters cannot approve their own requests."""
    if requester_id == approver_id:
        raise PermissionDenied(
            code="SELF_APPROVAL_FORBIDDEN",
            message_key="approval.self_forbidden",
        )
