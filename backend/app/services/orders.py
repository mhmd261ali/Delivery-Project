import uuid
from datetime import date

from sqlalchemy import Select, func, or_, select, text, update
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.time import beirut_today, utcnow
from app.models import (
    Customer,
    CustomerAddress,
    CustomerCall,
    DeliveryAgent,
    Order,
    OrderAssignment,
    OrderStatusHistory,
    User,
)
from app.services.audit import audit
from app.services.geo import point
from app.services.ledger import confirm_collection, ensure_amount, post_cod, post_delivery_fee
from app.services.notify import admin_ids, agent_user_id, notify, publish_notifications, publish_order
from app.services.phones import normalize_lb_phone
from app.services.state import FAILURE_REASONS, TERMINAL, assert_transition
from app.services.present import history_dict, order_dict

ORDER_LOAD = (
    joinedload(Order.assigned_agent).joinedload(DeliveryAgent.user),
    joinedload(Order.customer),
)

SORTS = {
    "created_at": Order.created_at,
    "delivery_date": Order.delivery_date,
    "reference": Order.reference,
    "status": Order.status,
    "delivery_fee": Order.delivery_fee,
    "customer_name": Order.customer_name_snapshot,
}


def _order_query() -> Select:
    return select(Order).options(*ORDER_LOAD)


def get_order(db: Session, order_id: uuid.UUID) -> Order:
    order = db.scalar(_order_query().where(Order.id == order_id))
    if order is None:
        raise AppError("NOT_FOUND", "Order not found", 404)
    return order


def get_order_for_actor(db: Session, actor: User, order_id: uuid.UUID) -> Order:
    order = get_order(db, order_id)
    if actor.role == "agent":
        agent = actor.agent_profile
        if agent is None or order.assigned_agent_id != agent.id:
            raise AppError("NOT_FOUND", "Order not found", 404)
    return order


def approved_agent(db: Session, agent_id: uuid.UUID) -> DeliveryAgent:
    agent = db.scalar(
        select(DeliveryAgent).options(joinedload(DeliveryAgent.user)).where(DeliveryAgent.id == agent_id)
    )
    if agent is None:
        raise AppError("AGENT_NOT_FOUND", "Delivery agent not found", 404)
    if agent.approval_status != "approved" or not agent.user.is_active:
        raise AppError("AGENT_UNAVAILABLE", "Choose an approved, active delivery agent", 422)
    return agent


def upsert_customer(db: Session, phone: str, name: str | None) -> Customer:
    customer = db.scalar(select(Customer).where(Customer.phone == phone))
    if customer is None:
        customer = Customer(phone=phone, name=(name or "").strip() or None)
        db.add(customer)
        db.flush()
    elif name and name.strip() and customer.name != name.strip():
        customer.name = name.strip()
    return customer


def remember_address(db: Session, customer: Customer, line: str, location, label: str) -> None:
    cleaned = line.strip()
    if not cleaned:
        return
    existing = db.scalar(
        select(CustomerAddress).where(
            CustomerAddress.customer_id == customer.id,
            CustomerAddress.address_line == cleaned,
        )
    )
    if existing is not None:
        if location is not None:
            existing.location = location
        return
    db.add(
        CustomerAddress(
            customer_id=customer.id,
            label=label,
            address_line=cleaned,
            location=location,
            is_default=label == "delivery",
        )
    )


def next_reference(db: Session, day: date) -> str:
    value = db.execute(
        text(
            """
            INSERT INTO order_daily_counters (day, last_value)
            VALUES (:day, 1)
            ON CONFLICT (day) DO UPDATE
            SET last_value = order_daily_counters.last_value + 1
            RETURNING last_value
            """
        ),
        {"day": day},
    ).scalar_one()
    return f"ORD-{day.strftime('%Y%m%d')}-{int(value):04d}"


def create_order(db: Session, actor: User, data, ip: str | None) -> Order:
    phone = normalize_lb_phone(data.customer_phone)
    customer = upsert_customer(db, phone, data.customer_name)
    pickup = point(data.pickup_lat, data.pickup_lng)
    delivery = point(data.delivery_lat, data.delivery_lng)
    fee = ensure_amount(data.delivery_fee, allow_zero=True)
    cod = None
    cod_currency = None
    if data.cod_amount is not None:
        cod = ensure_amount(data.cod_amount, allow_zero=True)
        cod_currency = data.cod_currency
        if cod_currency is None:
            raise AppError("COD_CURRENCY_REQUIRED", "Choose a currency for cash on delivery", 422)
    agent = approved_agent(db, data.assigned_agent_id) if data.assigned_agent_id else None
    status = "assigned" if agent else "pending"
    if data.save_addresses:
        remember_address(db, customer, data.pickup_address, pickup, "pickup")
        remember_address(db, customer, data.delivery_address, delivery, "delivery")
    order = Order(
        reference=next_reference(db, beirut_today()),
        customer_id=customer.id,
        customer_name_snapshot=(data.customer_name or customer.name or "").strip() or None,
        customer_phone_snapshot=phone,
        pickup_address=data.pickup_address.strip(),
        pickup_location=pickup,
        delivery_address=data.delivery_address.strip(),
        delivery_location=delivery,
        delivery_date=data.delivery_date,
        assigned_agent_id=agent.id if agent else None,
        delivery_fee=fee,
        delivery_fee_currency=data.delivery_fee_currency,
        cod_amount=cod,
        cod_currency=cod_currency,
        payment_method=data.payment_method,
        payment_status="unpaid",
        status=status,
        description=(data.description or "").strip() or None,
        instructions=(data.instructions or "").strip() or None,
        priority=data.priority,
    )
    db.add(order)
    db.flush()
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=None,
            to_status=status,
            actor_id=actor.id,
            note="Order created",
        )
    )
    if agent is not None:
        db.add(OrderAssignment(order_id=order.id, agent_id=agent.id, assigned_by=actor.id))
    audit(db, actor_id=actor.id, action="order_created", entity_type="order", entity_id=str(order.id), metadata={"status": status}, ip=ip)
    recipients = admin_ids(db)
    if agent is not None:
        recipients.append(agent.user_id)
    notified = notify(
        db,
        recipients,
        type="order_created",
        title="New order",
        body=f"{order.reference} is {status.replace('_', ' ')}",
        data={"order_id": str(order.id), "reference": order.reference},
    )
    db.commit()
    publish_notifications(notified)
    publish_order(order, "order.created")
    return get_order(db, order.id)


def update_order(db: Session, actor: User, order_id: uuid.UUID, data, ip: str | None) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise AppError("NOT_FOUND", "Order not found", 404)
    phone = normalize_lb_phone(data.customer_phone)
    customer = upsert_customer(db, phone, data.customer_name)
    if order.fee_collected and ensure_amount(data.delivery_fee) != order.delivery_fee:
        raise AppError("FEE_LOCKED", "The delivery fee is locked because it has already been collected", 409)
    if order.fee_collected and data.delivery_fee_currency != order.delivery_fee_currency:
        raise AppError("FEE_LOCKED", "The delivery fee currency is locked because it has already been collected", 409)
    cod = None
    cod_currency = None
    if data.cod_amount is not None:
        cod = ensure_amount(data.cod_amount)
        cod_currency = data.cod_currency
        if cod_currency is None:
            raise AppError("COD_CURRENCY_REQUIRED", "Choose a currency for cash on delivery", 422)
    if order.cod_collected and (cod != order.cod_amount or cod_currency != order.cod_currency):
        raise AppError("COD_LOCKED", "Cash on delivery is locked because it has already been collected", 409)
    order.customer_id = customer.id
    order.customer_name_snapshot = (data.customer_name or customer.name or "").strip() or None
    order.customer_phone_snapshot = phone
    order.pickup_address = data.pickup_address.strip()
    order.pickup_location = point(data.pickup_lat, data.pickup_lng)
    order.delivery_address = data.delivery_address.strip()
    order.delivery_location = point(data.delivery_lat, data.delivery_lng)
    order.delivery_date = data.delivery_date
    order.delivery_fee = ensure_amount(data.delivery_fee)
    order.delivery_fee_currency = data.delivery_fee_currency
    order.cod_amount = cod
    order.cod_currency = cod_currency
    order.payment_method = data.payment_method
    order.description = (data.description or "").strip() or None
    order.instructions = (data.instructions or "").strip() or None
    order.priority = data.priority
    if data.save_addresses:
        remember_address(db, customer, order.pickup_address, order.pickup_location, "pickup")
        remember_address(db, customer, order.delivery_address, order.delivery_location, "delivery")
    audit(db, actor_id=actor.id, action="order_updated", entity_type="order", entity_id=str(order.id), ip=ip)
    db.commit()
    publish_order(order)
    fresh = get_order(db, order.id)
    if data.assigned_agent_id and data.assigned_agent_id != fresh.assigned_agent_id:
        return assign_order(db, actor, order.id, data.assigned_agent_id, ip)
    return fresh


def assign_order(db: Session, actor: User, order_id: uuid.UUID, agent_id: uuid.UUID, ip: str | None) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise AppError("NOT_FOUND", "Order not found", 404)
    if order.status in TERMINAL:
        raise AppError("ORDER_CLOSED", "Closed orders cannot be reassigned", 409)
    agent = approved_agent(db, agent_id)
    if order.assigned_agent_id == agent.id:
        db.commit()
        return get_order(db, order.id)
    now = utcnow()
    db.execute(
        update(OrderAssignment)
        .where(OrderAssignment.order_id == order.id, OrderAssignment.unassigned_at.is_(None))
        .values(unassigned_at=now)
    )
    previous = order.status
    order.assigned_agent_id = agent.id
    target = "assigned" if previous == "pending" else previous
    order.status = target
    db.add(OrderAssignment(order_id=order.id, agent_id=agent.id, assigned_by=actor.id, assigned_at=now))
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=previous,
            to_status=target,
            actor_id=actor.id,
            note="Agent assigned",
        )
    )
    notified = notify(
        db,
        admin_ids(db) + [agent.user_id],
        type="order_assigned",
        title="Order assigned",
        body=f"{order.reference} was assigned",
        data={"order_id": str(order.id), "reference": order.reference},
    )
    audit(db, actor_id=actor.id, action="order_assigned", entity_type="order", entity_id=str(order.id), ip=ip)
    db.commit()
    publish_notifications(notified)
    publish_order(order)
    return get_order(db, order.id)


def transition(
    db: Session,
    actor: User,
    order_id: uuid.UUID,
    *,
    target: str,
    failure_reason: str | None,
    notes: str | None,
    lat: float | None,
    lng: float | None,
    idempotency_key: str | None,
    collect_fee: bool,
    collect_cod: bool,
    ip: str | None,
) -> tuple[Order, bool]:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise AppError("NOT_FOUND", "Order not found", 404)
    if actor.role == "agent":
        agent = actor.agent_profile
        if agent is None or order.assigned_agent_id != agent.id:
            raise AppError("NOT_FOUND", "Order not found", 404)
    if idempotency_key:
        existing = db.scalar(
            select(OrderStatusHistory).where(
                OrderStatusHistory.order_id == order.id,
                OrderStatusHistory.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.to_status != target:
                raise AppError(
                    "IDEMPOTENCY_CONFLICT",
                    "This submission was already used for a different status update",
                    409,
                    {"status": existing.to_status},
                )
            db.commit()
            return get_order(db, order.id), False
    assert_transition(actor.role, order.status, target)
    if target == "failed" and failure_reason not in FAILURE_REASONS:
        raise AppError("FAILURE_REASON_REQUIRED", "Choose why the delivery failed", 422)
    if target != "delivered" and (collect_fee or collect_cod):
        raise AppError("PAYMENT_NOT_READY", "Collection can be confirmed when the order is delivered", 422)
    previous = order.status
    order.status = target
    now = utcnow()
    if target == "failed":
        order.failure_reason = failure_reason
        order.failure_notes = (notes or "").strip() or None
        order.completed_at = now
    elif target == "delivered":
        order.completed_at = now
        if collect_fee:
            post_delivery_fee(db, order, actor.id, idempotency_key, now)
        if collect_cod:
            post_cod(db, order, actor.id, idempotency_key, now)
    elif target == "cancelled":
        order.cancelled_at = now
    db.add(
        OrderStatusHistory(
            order_id=order.id,
            from_status=previous,
            to_status=target,
            actor_id=actor.id,
            note=(notes or "").strip() or None,
            location=point(lat, lng),
            failure_reason=failure_reason if target == "failed" else None,
            idempotency_key=idempotency_key,
            created_at=now,
        )
    )
    recipients = admin_ids(db)
    agent_user = agent_user_id(db, order.assigned_agent_id)
    if agent_user:
        recipients.append(agent_user)
    notified = notify(
        db,
        recipients,
        type="order_status",
        title="Order updated",
        body=f"{order.reference} is now {target.replace('_', ' ')}",
        data={"order_id": str(order.id), "reference": order.reference, "status": target},
    )
    audit(
        db,
        actor_id=actor.id,
        action="order_status",
        entity_type="order",
        entity_id=str(order.id),
        metadata={"from": previous, "to": target},
        ip=ip,
    )
    db.commit()
    publish_notifications(notified)
    publish_order(order)
    return get_order(db, order.id), True


def confirm_payment(db: Session, actor: User, order_id: uuid.UUID, data, ip: str | None) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise AppError("NOT_FOUND", "Order not found", 404)
    confirm_collection(
        db,
        order,
        actor.id,
        collect_fee=data.collect_fee,
        collect_cod=data.collect_cod,
        idempotency_key=data.idempotency_key,
    )
    audit(db, actor_id=actor.id, action="payment_confirmed", entity_type="order", entity_id=str(order.id), ip=ip)
    db.commit()
    publish_order(order)
    return get_order(db, order.id)


def list_orders(db: Session, *, actor: User, filters: dict) -> tuple[list[Order], int]:
    stmt = _order_query()
    count_stmt = select(func.count()).select_from(Order)
    if actor.role == "agent":
        agent = actor.agent_profile
        if agent is None:
            raise AppError("ACCOUNT_PENDING", "This account is waiting for approval", 403)
        stmt = stmt.where(Order.assigned_agent_id == agent.id)
        count_stmt = count_stmt.where(Order.assigned_agent_id == agent.id)
    if filters.get("delivery_date"):
        stmt = stmt.where(Order.delivery_date == filters["delivery_date"])
        count_stmt = count_stmt.where(Order.delivery_date == filters["delivery_date"])
    if filters.get("date_from"):
        stmt = stmt.where(Order.delivery_date >= filters["date_from"])
        count_stmt = count_stmt.where(Order.delivery_date >= filters["date_from"])
    if filters.get("date_to"):
        stmt = stmt.where(Order.delivery_date <= filters["date_to"])
        count_stmt = count_stmt.where(Order.delivery_date <= filters["date_to"])
    if filters.get("status"):
        stmt = stmt.where(Order.status.in_(filters["status"]))
        count_stmt = count_stmt.where(Order.status.in_(filters["status"]))
    if filters.get("agent_id") and actor.role == "admin":
        stmt = stmt.where(Order.assigned_agent_id == filters["agent_id"])
        count_stmt = count_stmt.where(Order.assigned_agent_id == filters["agent_id"])
    if filters.get("payment_status"):
        stmt = stmt.where(Order.payment_status == filters["payment_status"])
        count_stmt = count_stmt.where(Order.payment_status == filters["payment_status"])
    if filters.get("q"):
        term = f"%{filters['q'].strip()}%"
        phone = None
        try:
            phone = normalize_lb_phone(filters["q"])
        except AppError:
            phone = None
        condition = or_(
            Order.reference.ilike(term),
            Order.customer_name_snapshot.ilike(term),
            Order.customer_phone_snapshot.ilike(term),
            Order.delivery_address.ilike(term),
            Order.pickup_address.ilike(term),
        )
        if phone:
            condition = or_(condition, Order.customer_phone_snapshot == phone)
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)
    sort_col = SORTS.get(filters.get("sort") or "created_at", Order.created_at)
    if (filters.get("direction") or "desc") == "asc":
        stmt = stmt.order_by(sort_col.asc(), Order.id.asc())
    else:
        stmt = stmt.order_by(sort_col.desc(), Order.id.desc())
    page = max(int(filters.get("page") or 1), 1)
    page_size = min(max(int(filters.get("page_size") or 25), 1), 100)
    total = db.scalar(count_stmt) or 0
    rows = list(db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).unique().all())
    return rows, total


def history(db: Session, order_id: uuid.UUID) -> list[dict]:
    rows = db.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order_id)
        .order_by(OrderStatusHistory.created_at.asc())
    ).all()
    return [history_dict(row) for row in rows]


def customer_by_phone(db: Session, raw_phone: str) -> dict | None:
    phone = normalize_lb_phone(raw_phone)
    customer = db.scalar(select(Customer).options(joinedload(Customer.addresses)).where(Customer.phone == phone))
    if customer is None:
        return None
    from app.services.geo import latlng

    addresses = []
    for address in customer.addresses:
        lat, lng = latlng(address.location)
        addresses.append(
            {
                "id": str(address.id),
                "label": address.label,
                "address_line": address.address_line,
                "lat": lat,
                "lng": lng,
                "is_default": address.is_default,
            }
        )
    orders = db.scalars(
        select(Order).where(Order.customer_id == customer.id).order_by(Order.created_at.desc()).limit(10)
    ).all()
    return {
        "id": str(customer.id),
        "phone": customer.phone,
        "name": customer.name,
        "notes": customer.notes,
        "addresses": addresses,
        "recent_orders": [
            {
                "id": str(order.id),
                "reference": order.reference,
                "status": order.status,
                "delivery_date": order.delivery_date.isoformat(),
                "delivery_address": order.delivery_address,
            }
            for order in orders
        ],
    }


def log_call(db: Session, actor: User | None, *, phone: str, name: str | None, notes: str | None, customer_id: uuid.UUID | None, source: str) -> CustomerCall:
    normalized = normalize_lb_phone(phone)
    customer = None
    if customer_id:
        customer = db.get(Customer, customer_id)
    if customer is None:
        customer = upsert_customer(db, normalized, name)
    elif name and not customer.name:
        customer.name = name.strip()
    call = CustomerCall(
        customer_id=customer.id,
        phone=normalized,
        customer_name_snapshot=customer.name,
        logged_by=actor.id if actor else None,
        notes=(notes or "").strip() or None,
        called_at=utcnow(),
        source=source,
    )
    db.add(call)
    audit(db, actor_id=actor.id if actor else None, action="call_logged", entity_type="customer", entity_id=str(customer.id), metadata={"source": source})
    db.commit()
    db.refresh(call)
    return call


def order_csv_rows(orders: list[Order]) -> list[dict]:
    return [order_dict(order) for order in orders]


def customer_orders(db: Session, customer_id: uuid.UUID) -> list[Order]:
    if db.get(Customer, customer_id) is None:
        raise AppError("NOT_FOUND", "Customer not found", 404)
    return list(
        db.scalars(
            _order_query().where(Order.customer_id == customer_id).order_by(Order.created_at.desc())
        ).unique().all()
    )
