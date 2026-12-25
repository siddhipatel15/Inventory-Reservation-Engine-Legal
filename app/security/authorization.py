"""Deny-by-default Role-Based Access Control (RBAC) policy and ownership checks."""

from __future__ import annotations

import uuid

from app.core.exceptions import PermissionDenied
from app.models.enums import UserRole

ROLE_HIERARCHY: dict[str, frozenset[str]] = {
    UserRole.ADMIN.value: frozenset(
        {
            "users:read",
            "users:write",
            "audit:read",
            "reconciliation:run",
            "metrics:read",
            "categories:read",
            "categories:write",
            "suppliers:read",
            "suppliers:write",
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
            "analytics:read",
            "notifications:read",
        }
    ),
    UserRole.INVENTORY_MANAGER.value: frozenset(
        {
            "categories:read",
            "categories:write",
            "suppliers:read",
            "suppliers:write",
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
            "analytics:read",
            "notifications:read",
        }
    ),
    UserRole.STAFF.value: frozenset(
        {
            "categories:read",
            "products:read",
            "inventory:read",
            "orders:read_own",
            "orders:write",
            "reservations:read_own",
            "reservations:write",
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
