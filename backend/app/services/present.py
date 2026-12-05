from app.services.geo import latlng, money_str


def _iso(value) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def user_public(user) -> dict:
    return {
        "id": str(user.id),
        "full_name": user.full_name,
        "role": user.role,
        "email": user.email,
        "phone": user.phone,
        "locale": user.locale,
        "is_active": user.is_active,
    }


def agent_brief(agent) -> dict | None:
    if agent is None:
        return None
    user = agent.user
    return {
        "id": str(agent.id),
        "full_name": user.full_name if user else None,
        "phone": user.phone if user else None,
        "approval_status": agent.approval_status,
        "is_active": user.is_active if user else False,
        "vehicle_type": agent.vehicle_type,
    }


def order_dict(order) -> dict:
    pickup_lat, pickup_lng = latlng(order.pickup_location)
    delivery_lat, delivery_lng = latlng(order.delivery_location)
    agent = agent_brief(order.assigned_agent) if order.assigned_agent_id else None
    return {
        "id": str(order.id),
        "reference": order.reference,
        "customer_id": str(order.customer_id),
        "customer_name": order.customer_name_snapshot,
        "customer_phone": order.customer_phone_snapshot,
        "pickup_address": order.pickup_address,
        "pickup_lat": pickup_lat,
        "pickup_lng": pickup_lng,
        "delivery_address": order.delivery_address,
        "delivery_lat": delivery_lat,
        "delivery_lng": delivery_lng,
        "delivery_date": order.delivery_date.isoformat(),
        "assigned_agent": agent,
        "delivery_fee": money_str(order.delivery_fee),
        "delivery_fee_currency": order.delivery_fee_currency,
        "cod_amount": money_str(order.cod_amount),
        "cod_currency": order.cod_currency,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "status": order.status,
        "description": order.description,
        "instructions": order.instructions,
        "priority": order.priority,
        "failure_reason": order.failure_reason,
        "failure_notes": order.failure_notes,
        "fee_collected": order.fee_collected,
        "cod_collected": order.cod_collected,
        "completed_at": _iso(order.completed_at),
        "cancelled_at": _iso(order.cancelled_at),
        "created_at": _iso(order.created_at),
        "updated_at": _iso(order.updated_at),
    }


def history_dict(row) -> dict:
    lat, lng = latlng(row.location)
    return {
        "id": str(row.id),
        "from_status": row.from_status,
        "to_status": row.to_status,
        "actor_id": str(row.actor_id) if row.actor_id else None,
        "note": row.note,
        "failure_reason": row.failure_reason,
        "lat": lat,
        "lng": lng,
        "created_at": _iso(row.created_at),
    }


def money_rows(pairs: dict) -> list[dict]:
    return [{"currency": code, "amount": money_str(amount)} for code, amount in sorted(pairs.items())]
