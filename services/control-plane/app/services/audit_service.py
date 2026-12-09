"""Immutable audit logging service writing to PostgreSQL and structured JSON logger for Loki."""

import json
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog

audit_logger = logging.getLogger("monggo.audit")


async def record_audit(
    db: AsyncSession,
    *,
    actor_email: str,
    action: str,
    resource_type: str,
    resource_id: str,
    status: str = "success",
    ip_address: str = "127.0.0.1",
    details: dict[str, object] | None = None,
) -> AuditLog:
    """Persist an append-only audit trail entry and emit structured JSON log."""
    payload_str = json.dumps(details or {}, ensure_ascii=False, sort_keys=True)
    entry = AuditLog(
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        status=status,
        ip_address=ip_address,
        details_json=payload_str,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)

    audit_logger.info(
        json.dumps(
            {
                "audit_id": entry.id,
                "actor": actor_email,
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "status": status,
                "ip": ip_address,
            }
        )
    )
    return entry
