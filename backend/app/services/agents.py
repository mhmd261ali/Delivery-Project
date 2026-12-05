import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.security import hash_password
from app.core.time import beirut_today, utcnow
from app.models import (
    DeliveryAgent,
    FinancialTransaction,
    Order,
    SalaryPayment,
    SalaryRecord,
    User,
)
from app.services.audit import audit
from app.services.auth_service import admin_reset_password, revoke_all
from app.services.geo import money, money_str
from app.services.passwords import validate_password
from app.services.phones import normalize_lb_phone
from app.services.present import money_rows


def _agent_query():
    return select(DeliveryAgent).options(joinedload(DeliveryAgent.user))


def list_agents(db: Session) -> list[dict]:
    today = beirut_today()
    month_start = today.replace(day=1)
    agents = list(db.scalars(_agent_query().order_by(DeliveryAgent.created_at.desc())).unique().all())
    stats = db.execute(
        select(
            Order.assigned_agent_id,
            func.count().filter(Order.delivery_date == today),
            func.count().filter(Order.delivery_date == today, Order.status == "delivered"),
            func.count().filter(Order.delivery_date >= month_start, Order.delivery_date <= today, Order.status == "delivered"),
        )
        .where(Order.assigned_agent_id.is_not(None))
        .group_by(Order.assigned_agent_id)
    ).all()
    by_agent = {agent_id: (int(assigned), int(done), int(month)) for agent_id, assigned, done, month in stats}
    rows = []
    for agent in agents:
        assigned, done, month = by_agent.get(agent.id, (0, 0, 0))
        rows.append(_agent_row(agent, assigned, done, month))
    return rows


def _agent_row(agent: DeliveryAgent, assigned_today: int, completed_today: int, completed_month: int) -> dict:
    user = agent.user
    return {
        "id": str(agent.id),
        "user_id": str(agent.user_id),
        "full_name": user.full_name,
        "phone": user.phone,
        "photo_url": f"/api/v1/agents/{agent.id}/photo" if agent.photo_path else None,
        "employment_start_date": agent.employment_start_date.isoformat() if agent.employment_start_date else None,
        "vehicle_type": agent.vehicle_type,
        "vehicle_registration": agent.vehicle_registration,
        "address": agent.address,
        "salary": money_str(agent.salary_amount),
        "salary_currency": agent.salary_currency,
        "approval_status": agent.approval_status,
        "is_active": user.is_active,
        "assigned_today": assigned_today,
        "completed_today": completed_today,
        "completed_month": completed_month,
    }


def get_agent(db: Session, agent_id: uuid.UUID) -> DeliveryAgent:
    agent = db.scalar(_agent_query().where(DeliveryAgent.id == agent_id))
    if agent is None:
        raise AppError("NOT_FOUND", "Delivery agent not found", 404)
    return agent


def create_agent(db: Session, actor: User, data, ip: str | None) -> DeliveryAgent:
    validate_password(data.password)
    phone = normalize_lb_phone(data.phone)
    if db.scalar(select(User.id).where(User.phone == phone)):
        raise AppError("PHONE_IN_USE", "An account with this phone number already exists", 409)
    user = User(
        full_name=data.full_name.strip(),
        phone=phone,
        password_hash=hash_password(data.password),
        role="agent",
        is_active=True,
    )
    db.add(user)
    db.flush()
    agent = DeliveryAgent(
        user_id=user.id,
        employment_start_date=data.employment_start_date,
        vehicle_type=data.vehicle_type,
        vehicle_registration=(data.vehicle_registration or "").strip() or None,
        address=(data.address or "").strip() or None,
        salary_amount=money(data.salary_amount),
        salary_currency=data.salary_currency,
        approval_status="approved" if data.approve else "pending",
    )
    db.add(agent)
    audit(db, actor_id=actor.id, action="agent_created", entity_type="delivery_agent", entity_id=str(agent.id), ip=ip)
    db.commit()
    return get_agent(db, agent.id)


def update_agent(db: Session, actor: User, agent_id: uuid.UUID, data, ip: str | None) -> DeliveryAgent:
    agent = get_agent(db, agent_id)
    phone = normalize_lb_phone(data.phone)
    taken = db.scalar(select(User.id).where(User.phone == phone, User.id != agent.user_id))
    if taken:
        raise AppError("PHONE_IN_USE", "An account with this phone number already exists", 409)
    agent.user.full_name = data.full_name.strip()
    agent.user.phone = phone
    agent.employment_start_date = data.employment_start_date
    agent.vehicle_type = data.vehicle_type
    agent.vehicle_registration = (data.vehicle_registration or "").strip() or None
    agent.address = (data.address or "").strip() or None
    agent.salary_amount = money(data.salary_amount)
    agent.salary_currency = data.salary_currency
    audit(db, actor_id=actor.id, action="agent_updated", entity_type="delivery_agent", entity_id=str(agent.id), ip=ip)
    db.commit()
    return get_agent(db, agent.id)


def set_approval(db: Session, actor: User, agent_id: uuid.UUID, status: str, ip: str | None) -> DeliveryAgent:
    agent = get_agent(db, agent_id)
    agent.approval_status = status
    if status == "approved":
        agent.user.is_active = True
    audit(db, actor_id=actor.id, action="agent_approval", entity_type="delivery_agent", entity_id=str(agent.id), metadata={"status": status}, ip=ip)
    db.commit()
    return get_agent(db, agent.id)


def set_active(db: Session, actor: User, agent_id: uuid.UUID, active: bool, ip: str | None) -> DeliveryAgent:
    agent = get_agent(db, agent_id)
    agent.user.is_active = active
    if not active:
        revoke_all(db, agent.user_id)
    audit(db, actor_id=actor.id, action="agent_active", entity_type="delivery_agent", entity_id=str(agent.id), metadata={"active": active}, ip=ip)
    db.commit()
    return get_agent(db, agent.id)


def reset_password(db: Session, actor: User, agent_id: uuid.UUID, password: str) -> None:
    agent = get_agent(db, agent_id)
    admin_reset_password(db, actor, agent.user, password)


def profile(db: Session, agent_id: uuid.UUID, year: int, month: int) -> dict:
    agent = get_agent(db, agent_id)
    start = date(year, month, 1)
    if month == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month + 1, 1)
    delivered = int(
        db.scalar(
            select(func.count()).select_from(Order).where(Order.assigned_agent_id == agent.id, Order.status == "delivered")
        )
        or 0
    )
    failed = int(
        db.scalar(select(func.count()).select_from(Order).where(Order.assigned_agent_id == agent.id, Order.status == "failed"))
        or 0
    )
    decided = delivered + failed
    completion = None
    if decided:
        completion = money_str((Decimal(delivered) * Decimal(100) / Decimal(decided)).quantize(Decimal("0.01")))
    calendar = calendar_month(db, agent.id, year, month)
    payments = salary_history(db, agent.id)
    base = _agent_row(agent, 0, 0, sum(day["delivered"] for day in calendar))
    base.update(
        {
            "delivered_total": delivered,
            "failed_total": failed,
            "success_percentage": completion,
            "calendar": calendar,
            "salary_payments": payments,
        }
    )
    return base


def calendar_month(db: Session, agent_id: uuid.UUID, year: int, month: int) -> list[dict]:
    start = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    rows = db.execute(
        select(
            Order.delivery_date,
            func.count().filter(Order.status == "delivered"),
            func.count().filter(Order.status == "failed"),
        )
        .where(
            Order.assigned_agent_id == agent_id,
            Order.delivery_date >= start,
            Order.delivery_date < next_month,
            Order.status.in_(("delivered", "failed")),
        )
        .group_by(Order.delivery_date)
    ).all()
    return [
        {"date": day.isoformat(), "delivered": int(delivered), "failed": int(failed)}
        for day, delivered, failed in rows
    ]


def salary_history(db: Session, agent_id: uuid.UUID) -> list[dict]:
    records = db.scalars(select(SalaryRecord).where(SalaryRecord.agent_id == agent_id).order_by(SalaryRecord.year.desc(), SalaryRecord.month.desc())).all()
    if not records:
        return []
    ids = [record.id for record in records]
    payments = db.scalars(select(SalaryPayment).where(SalaryPayment.salary_record_id.in_(ids)).order_by(SalaryPayment.paid_at.desc())).all()
    grouped: dict = {}
    for payment in payments:
        grouped.setdefault(payment.salary_record_id, []).append(payment)
    rows = []
    for record in records:
        paid = sum((payment.amount for payment in grouped.get(record.id, [])), Decimal("0.00"))
        rows.append(
            {
                "id": str(record.id),
                "year": record.year,
                "month": record.month,
                "agreed": money_str(record.agreed_amount),
                "currency": record.currency,
                "paid": money_str(paid),
                "remaining": money_str(record.agreed_amount - paid),
                "payments": [
                    {
                        "id": str(payment.id),
                        "amount": money_str(payment.amount),
                        "currency": payment.currency,
                        "paid_at": payment.paid_at.isoformat(),
                        "payment_method": payment.payment_method,
                        "notes": payment.notes,
                    }
                    for payment in grouped.get(record.id, [])
                ],
            }
        )
    return rows


def agent_orders_on(db: Session, agent_id: uuid.UUID, day: date) -> list[Order]:
    get_agent(db, agent_id)
    return list(
        db.scalars(
            select(Order)
            .options(joinedload(Order.assigned_agent).joinedload(DeliveryAgent.user))
            .where(Order.assigned_agent_id == agent_id, Order.delivery_date == day, Order.status.in_(("delivered", "failed")))
            .order_by(Order.completed_at.desc())
        ).unique().all()
    )
