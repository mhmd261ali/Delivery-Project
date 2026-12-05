import uuid
from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.models import DeliveryAgent, Order, User
from app.services.present import order_dict


def map_orders(
    db: Session,
    *,
    actor: User,
    start: date,
    end: date,
    statuses: list[str] | None,
    agent_id: uuid.UUID | None,
    bbox: tuple[float, float, float, float] | None,
) -> list[dict]:
    stmt = (
        select(Order)
        .options(joinedload(Order.assigned_agent).joinedload(DeliveryAgent.user))
        .where(
            Order.delivery_location.is_not(None),
            Order.delivery_date >= start,
            Order.delivery_date <= end,
        )
    )
    if actor.role == "agent":
        agent = actor.agent_profile
        stmt = stmt.where(Order.assigned_agent_id == agent.id)
    elif agent_id is not None:
        stmt = stmt.where(Order.assigned_agent_id == agent_id)
    if statuses:
        stmt = stmt.where(Order.status.in_(statuses))
    if bbox is not None:
        min_lng, min_lat, max_lng, max_lat = bbox
        stmt = stmt.where(
            text(
                "ST_Intersects(orders.delivery_location, "
                "ST_MakeEnvelope(:min_lng, :min_lat, :max_lng, :max_lat, 4326)::geography)"
            ).bindparams(min_lng=min_lng, min_lat=min_lat, max_lng=max_lng, max_lat=max_lat)
        )
    rows = db.scalars(stmt.limit(5000)).unique().all()
    return [order_dict(row) for row in rows]
