from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(
    db: Session,
    *,
    actor_id,
    action: str,
    entity_type: str,
    entity_id: str | None,
    metadata: dict | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata_json=metadata or {},
            ip=ip,
        )
    )
