import uuid
from calendar import monthrange
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, literal_column, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError
from app.core.time import beirut_today, month_bounds, utcnow
from app.models import DeliveryAgent, FinancialTransaction, Order, SalaryPayment, SalaryRecord, User
from app.services.audit import audit
from app.services.geo import money, money_str
from app.services.present import money_rows, order_dict

BEIRUT = ZoneInfo("Asia/Beirut")


def _day(column):
    return cast(func.timezone("Asia/Beirut", column), Date)


def _range_start(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=BEIRUT)


def income_summary(db: Session, year: int, month: int) -> dict:
    start, end = month_bounds(year, month)
    today = beirut_today()
    collected_today = _collected(db, today, today)
    collected_month = _collected(db, start, end)
    outstanding = _outstanding(db)
    paid_count = int(
        db.scalar(
            select(func.count())
            .select_from(FinancialTransaction)
            .where(
                FinancialTransaction.type == "delivery_fee",
                FinancialTransaction.status == "posted",
                _day(FinancialTransaction.occurred_at) >= start,
                _day(FinancialTransaction.occurred_at) <= end,
            )
        )
        or 0
    )
    return {
        "today": money_rows(collected_today),
        "month": money_rows(collected_month),
        "outstanding": money_rows(outstanding),
        "paid_deliveries": paid_count,
    }


def _collected(db: Session, start: date, end: date, **filters) -> dict[str, Decimal]:
    stmt = (
        select(FinancialTransaction.currency, func.coalesce(func.sum(FinancialTransaction.amount), 0))
        .select_from(FinancialTransaction)
        .where(
            FinancialTransaction.type == "delivery_fee",
            FinancialTransaction.status == "posted",
            _day(FinancialTransaction.occurred_at) >= start,
            _day(FinancialTransaction.occurred_at) <= end,
        )
    )
    stmt = _apply_income_filters(stmt, filters)
    rows = db.execute(stmt.group_by(FinancialTransaction.currency)).all()
    return {currency: Decimal(amount) for currency, amount in rows}


def _apply_income_filters(stmt, filters: dict):
    if filters.get("currency"):
        stmt = stmt.where(FinancialTransaction.currency == filters["currency"])
    if filters.get("payment_method"):
        stmt = stmt.where(FinancialTransaction.payment_method == filters["payment_method"])
    if filters.get("agent_id"):
        stmt = stmt.join(Order, Order.id == FinancialTransaction.order_id).where(Order.assigned_agent_id == filters["agent_id"])
    return stmt


def _outstanding(db: Session) -> dict[str, Decimal]:
    rows = db.execute(
        select(Order.delivery_fee_currency, func.coalesce(func.sum(Order.delivery_fee), 0))
        .where(Order.status == "delivered", Order.fee_collected.is_(False))
        .group_by(Order.delivery_fee_currency)
    ).all()
    return {currency: Decimal(amount) for currency, amount in rows}


def income_calendar(db: Session, year: int, month: int, filters: dict) -> list[dict]:
    start, end = month_bounds(year, month)
    earned_on = _day(FinancialTransaction.occurred_at).label("earned_on")
    fee_stmt = (
        select(
            earned_on,
            FinancialTransaction.currency,
            func.coalesce(func.sum(FinancialTransaction.amount), 0),
        )
        .where(
            FinancialTransaction.type == "delivery_fee",
            FinancialTransaction.status == "posted",
            _day(FinancialTransaction.occurred_at) >= start,
            _day(FinancialTransaction.occurred_at) <= end,
        )
        .group_by(literal_column("earned_on"), FinancialTransaction.currency)
    )
    fee_stmt = _apply_income_filters(fee_stmt, filters)
    fee_rows = db.execute(fee_stmt).all()
    completed_stmt = select(Order.delivery_date, func.count()).where(
        Order.status == "delivered",
        Order.delivery_date >= start,
        Order.delivery_date <= end,
    )
    if filters.get("agent_id"):
        completed_stmt = completed_stmt.where(Order.assigned_agent_id == filters["agent_id"])
    completed_rows = db.execute(completed_stmt.group_by(Order.delivery_date)).all()
    fees: dict[date, dict] = {}
    for day, currency, amount in fee_rows:
        fees.setdefault(day, {})[currency] = Decimal(amount)
    completed = {day: int(total) for day, total in completed_rows}
    days = monthrange(year, month)[1]
    result = []
    for index in range(1, days + 1):
        day = date(year, month, index)
        result.append(
            {
                "date": day.isoformat(),
                "collected": money_rows(fees.get(day, {})),
                "completed": completed.get(day, 0),
            }
        )
    return result


def income_day(db: Session, day: date, filters: dict) -> list[dict]:
    stmt = (
        select(FinancialTransaction, Order)
        .join(Order, Order.id == FinancialTransaction.order_id)
        .options(joinedload(Order.assigned_agent).joinedload(DeliveryAgent.user))
        .where(
            FinancialTransaction.type == "delivery_fee",
            FinancialTransaction.status == "posted",
            _day(FinancialTransaction.occurred_at) == day,
        )
        .order_by(FinancialTransaction.occurred_at.asc())
    )
    if filters.get("currency"):
        stmt = stmt.where(FinancialTransaction.currency == filters["currency"])
    if filters.get("payment_method"):
        stmt = stmt.where(FinancialTransaction.payment_method == filters["payment_method"])
    if filters.get("agent_id"):
        stmt = stmt.where(Order.assigned_agent_id == filters["agent_id"])
    rows = db.execute(stmt).unique().all()
    result = []
    for tx, order in rows:
        agent_name = None
        if order.assigned_agent and order.assigned_agent.user:
            agent_name = order.assigned_agent.user.full_name
        result.append(
            {
                "id": str(tx.id),
                "reference": order.reference,
                "order_id": str(order.id),
                "customer_name": order.customer_name_snapshot,
                "agent_name": agent_name,
                "amount": money_str(tx.amount),
                "currency": tx.currency,
                "payment_method": tx.payment_method,
                "occurred_at": tx.occurred_at.isoformat(),
                "payment_status": order.payment_status,
            }
        )
    return result


def outcome_month(db: Session, year: int, month: int) -> dict:
    agents = list(
        db.scalars(
            select(DeliveryAgent).options(joinedload(DeliveryAgent.user)).join(User).order_by(User.full_name)
        ).unique().all()
    )
    records = list(
        db.scalars(select(SalaryRecord).where(SalaryRecord.year == year, SalaryRecord.month == month)).all()
    )
    by_agent = {record.agent_id: record for record in records}
    record_ids = [record.id for record in records]
    payments = []
    if record_ids:
        payments = list(db.scalars(select(SalaryPayment).where(SalaryPayment.salary_record_id.in_(record_ids))).all())
    paid_map: dict[uuid.UUID, Decimal] = {}
    pay_rows: dict[uuid.UUID, list] = {}
    for payment in payments:
        paid_map[payment.salary_record_id] = paid_map.get(payment.salary_record_id, Decimal("0")) + payment.amount
        pay_rows.setdefault(payment.salary_record_id, []).append(payment)
    rows = []
    totals_paid: dict[str, Decimal] = {}
    totals_outstanding: dict[str, Decimal] = {}
    agents_paid = 0
    agents_waiting = 0
    seen = set()
    for agent in agents:
        seen.add(agent.id)
        record = by_agent.get(agent.id)
        rows.append(_salary_row(agent, record, paid_map, pay_rows))
    for record in records:
        if record.agent_id not in seen:
            agent = db.scalar(select(DeliveryAgent).options(joinedload(DeliveryAgent.user)).where(DeliveryAgent.id == record.agent_id))
            if agent:
                rows.append(_salary_row(agent, record, paid_map, pay_rows))
    for row in rows:
        currency = row["currency"]
        paid = Decimal(row["amount_paid"])
        remaining = Decimal(row["remaining"])
        totals_paid[currency] = totals_paid.get(currency, Decimal("0")) + paid
        totals_outstanding[currency] = totals_outstanding.get(currency, Decimal("0")) + remaining
        if remaining == 0 and paid > 0:
            agents_paid += 1
        elif remaining > 0:
            agents_waiting += 1
    return {
        "year": year,
        "month": month,
        "paid": money_rows(totals_paid),
        "outstanding": money_rows(totals_outstanding),
        "agents_paid": agents_paid,
        "agents_waiting": agents_waiting,
        "rows": rows,
    }


def _salary_row(agent, record, paid_map, pay_rows) -> dict:
    if record is None:
        agreed = agent.salary_amount
        currency = agent.salary_currency
        paid = Decimal("0")
        payments = []
        record_id = None
        notes = None
    else:
        agreed = record.agreed_amount
        currency = record.currency
        paid = paid_map.get(record.id, Decimal("0"))
        record_id = str(record.id)
        notes = record.notes
        payments = [
            {
                "id": str(payment.id),
                "amount": money_str(payment.amount),
                "paid_at": payment.paid_at.isoformat(),
                "payment_method": payment.payment_method,
                "notes": payment.notes,
            }
            for payment in pay_rows.get(record.id, [])
        ]
    remaining = agreed - paid
    if remaining < 0:
        remaining = Decimal("0")
    if remaining == 0 and paid > 0:
        status = "paid"
    elif paid > 0:
        status = "partial"
    else:
        status = "unpaid"
    latest = payments[-1]["paid_at"] if payments else None
    method = payments[-1]["payment_method"] if payments else None
    return {
        "agent_id": str(agent.id),
        "agent_name": agent.user.full_name,
        "salary_record_id": record_id,
        "year": record.year if record else None,
        "month": record.month if record else None,
        "agreed": money_str(agreed),
        "currency": currency,
        "amount_paid": money_str(paid),
        "remaining": money_str(remaining),
        "payment_date": latest,
        "payment_method": method,
        "payment_status": status,
        "notes": notes,
        "payments": payments,
    }


def agent_payroll(db: Session, agent: DeliveryAgent) -> dict:
    loaded = db.scalar(select(DeliveryAgent).options(joinedload(DeliveryAgent.user)).where(DeliveryAgent.id == agent.id))
    if loaded is None:
        raise AppError("NOT_FOUND", "Delivery agent not found", 404)
    records = list(
        db.scalars(
            select(SalaryRecord)
            .where(SalaryRecord.agent_id == loaded.id)
            .order_by(SalaryRecord.year.desc(), SalaryRecord.month.desc())
        ).all()
    )
    record_ids = [record.id for record in records]
    payments = []
    if record_ids:
        payments = list(
            db.scalars(
                select(SalaryPayment)
                .where(SalaryPayment.salary_record_id.in_(record_ids))
                .order_by(SalaryPayment.paid_at.asc())
            ).all()
        )
    paid_map: dict[uuid.UUID, Decimal] = {}
    pay_rows: dict[uuid.UUID, list] = {}
    for payment in payments:
        paid_map[payment.salary_record_id] = paid_map.get(payment.salary_record_id, Decimal("0")) + payment.amount
        pay_rows.setdefault(payment.salary_record_id, []).append(payment)
    rows = [_salary_row(loaded, record, paid_map, pay_rows) for record in records]
    today = beirut_today()
    if not any(row["year"] == today.year and row["month"] == today.month for row in rows):
        current = _salary_row(loaded, None, {}, {})
        current["year"] = today.year
        current["month"] = today.month
        rows.insert(0, current)
    return {"rows": rows}


def payroll_overview(db: Session) -> dict:
    periods = db.execute(select(SalaryRecord.year, SalaryRecord.month).distinct()).all()
    today = beirut_today()
    keys = {(int(year), int(month)) for year, month in periods}
    keys.add((today.year, today.month))
    runs = []
    for year, month in sorted(keys, reverse=True):
        month_data = outcome_month(db, year, month)
        runs.append({"year": year, "month": month, **month_data})
    return {"runs": runs}


def pay_salary(db: Session, actor: User, data, ip: str | None) -> SalaryPayment:
    amount = money(data.amount)
    existing = db.scalar(select(SalaryPayment).where(SalaryPayment.idempotency_key == data.idempotency_key))
    if existing is not None:
        if Decimal(existing.amount) != amount:
            raise AppError("IDEMPOTENCY_CONFLICT", "This payment reference was already used", 409)
        return existing
    if amount <= 0:
        raise AppError("INVALID_AMOUNT", "Enter a payment amount greater than zero", 422)
    if data.salary_record_id:
        record = db.scalar(select(SalaryRecord).where(SalaryRecord.id == data.salary_record_id).with_for_update())
        if record is None:
            raise AppError("NOT_FOUND", "Salary record not found", 404)
    else:
        agent = db.scalar(select(DeliveryAgent).where(DeliveryAgent.id == data.agent_id))
        if agent is None:
            raise AppError("NOT_FOUND", "Delivery agent not found", 404)
        record = db.scalar(
            select(SalaryRecord)
            .where(
                SalaryRecord.agent_id == agent.id,
                SalaryRecord.year == data.year,
                SalaryRecord.month == data.month,
                SalaryRecord.currency == agent.salary_currency,
            )
            .with_for_update()
        )
        if record is None:
            record = SalaryRecord(
                agent_id=agent.id,
                year=data.year,
                month=data.month,
                agreed_amount=agent.salary_amount,
                currency=agent.salary_currency,
            )
            db.add(record)
            db.flush()
    if data.currency != record.currency:
        raise AppError("CURRENCY_MISMATCH", "Salary payments stay in the agreed currency", 422)
    paid = db.scalar(
        select(func.coalesce(func.sum(SalaryPayment.amount), 0)).where(SalaryPayment.salary_record_id == record.id)
    )
    remaining = Decimal(record.agreed_amount) - Decimal(paid or 0)
    if amount > remaining:
        raise AppError("SALARY_EXCEEDS_REMAINING", "The payment is larger than the remaining salary", 409)
    occurred = data.paid_at or utcnow()
    tx = FinancialTransaction(
        type="salary_payment",
        direction="debit",
        amount=amount,
        currency=record.currency,
        payment_method=data.payment_method,
        status="posted",
        occurred_at=occurred,
        recorded_by=actor.id,
        idempotency_key=f"salary:{data.idempotency_key}",
        notes=(data.notes or "").strip() or None,
    )
    db.add(tx)
    db.flush()
    payment = SalaryPayment(
        salary_record_id=record.id,
        amount=amount,
        currency=record.currency,
        paid_at=occurred,
        payment_method=data.payment_method,
        recorded_by=actor.id,
        notes=(data.notes or "").strip() or None,
        idempotency_key=data.idempotency_key,
        financial_transaction_id=tx.id,
    )
    db.add(payment)
    audit(db, actor_id=actor.id, action="salary_paid", entity_type="salary_record", entity_id=str(record.id), ip=ip)
    db.commit()
    db.refresh(payment)
    return payment


def order_public(order) -> dict:
    return order_dict(order)
