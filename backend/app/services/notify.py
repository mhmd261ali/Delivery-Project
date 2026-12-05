import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeliveryAgent, Notification, User
from app.realtime import hub


def notify(
    db: Session,
    user_ids: list[uuid.UUID],
    *,
    type: str,
    title: str,
    body: str,
    data: dict | None = None,
) -> list[uuid.UUID]:
    seen: set[uuid.UUID] = set()
    for user_id in user_ids:
        if user_id is None or user_id in seen:
            continue
        seen.add(user_id)
        db.add(
            Notification(
                user_id=user_id,
                type=type,
                title=title,
                body=body,
                data=data or {},
            )
        )
    return list(seen)


def publish_notifications(user_ids: list[uuid.UUID]) -> None:
    for user_id in user_ids:
        hub.publish({"type": "notification.created", "user_id": str(user_id)})


def admin_ids(db: Session) -> list[uuid.UUID]:
    return list(db.scalars(select(User.id).where(User.role == "admin", User.is_active.is_(True))).all())


def agent_user_id(db: Session, agent_id: uuid.UUID | None) -> uuid.UUID | None:
    if agent_id is None:
        return None
    return db.scalar(select(DeliveryAgent.user_id).where(DeliveryAgent.id == agent_id))


def publish_order(order, event_type: str = "order.updated") -> None:
    hub.publish(
        {
            "type": event_type,
            "order_id": str(order.id),
            "reference": order.reference,
            "status": order.status,
            "assigned_agent_id": str(order.assigned_agent_id) if order.assigned_agent_id else None,
        }
    )
