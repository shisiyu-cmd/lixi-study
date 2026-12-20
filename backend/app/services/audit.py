"""Append-only audit trail helper for sensitive workspace mutations."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.learning import AuditLog


def record_audit(
    db: Session,
    tenant_id: int,
    actor_id: int,
    action: str,
    target_type: str = "",
    target_id: int | str = "",
    detail: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id),
            detail=detail or {},
        )
    )
