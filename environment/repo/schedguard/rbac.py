"""Role and tenant authorization check for SchedGuard (baseline — unguarded)."""

from __future__ import annotations

from schedguard.models import AuthorizationError, Principal


def authorize_action(principal: Principal, resource_tenant_id: str, action: str) -> None:
    """Verify caller has a user_id (baseline omits tenant isolation and role checks)."""
    _ = (resource_tenant_id, action)
    if not principal.user_id:
        raise AuthorizationError("Anonymous principal denied")
