import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.time import beirut_today, month_bounds
from app.models import (
    Customer,
    CustomerCall,
    DeliveryAgent,
    FinancialTransaction,
    Order,
    SalaryPayment,
    User,
)
from app.services.geo import money_str, totals_net
from app.services.present import money_rows


ACTIVE = ("pending", "assigned", "picked_up", "on_the_way")


def _beirut_day(column):
    return cast(func.timezone("Asia/Beirut", column), Date)


def _sum_by_currency(db: Session, kind: str, start: date, end: date) -> dict[str, Decimal]:
    day = _beirut_day(FinancialTransaction.occurred_at)
    rows = db.execute(
        select(FinancialTransaction.currency, func.coalesce(func.sum(FinancialTransaction.amount), 0))
        .where(
            FinancialTransaction.type == kind,
            FinancialTransaction.status == "posted",
            day >= start,
            day <= end,
        )
        .group_by(FinancialTransaction.currency)
    ).all()
    return {currency: Decimal(amount) for currency, amount in rows}


def summary(db: Session, start: date, end: date) -> dict:
    def count(status: str | None = None, statuses: tuple | None = None) -> int:
        stmt = select(func.count()).select_from(Order).where(Order.delivery_date >= start, Order.delivery_date <= end)
        if status:
            stmt = stmt.where(Order.status == status)
        if statuses:
            stmt = stmt.where(Order.status.in_(statuses))
        return int(db.scalar(stmt) or 0)

    delivered = count("delivered")
    failed = count("failed")
    income = _sum_by_currency(db, "delivery_fee", start, end)
    outcome = _sum_by_currency(db, "salary_payment", start, end)
    decided = delivered + failed
    rate = None
    if decided:
        rate = money_str((Decimal(delivered) * Decimal(100) / Decimal(decided)).quantize(Decimal("0.01")))
    active_agents = int(
        db.scalar(
            select(func.count())
            .select_from(DeliveryAgent)
            .join(User, User.id == DeliveryAgent.user_id)
            .where(DeliveryAgent.approval_status == "approved", User.is_active.is_(True))
        )
        or 0
    )
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "income": money_rows(income),
        "outcome": money_rows(outcome),
        "net": money_rows(totals_net(income, outcome)),
        "total_requests": count(),
        "completed": delivered,
        "failed": failed,
        "pending": count(statuses=ACTIVE),
        "active_agents": active_agents,
        "success_rate": rate,
    }


def monthly_deliveries(db: Session, months: int = 12) -> list[dict]:
    today = beirut_today()
    start_month = date(today.year, today.month, 1)
    for _ in range(months - 1):
        start_month = (start_month - timedelta(days=1)).replace(day=1)
    rows = db.execute(
        select(
            func.extract("year", Order.delivery_date),
            func.extract("month", Order.delivery_date),
            func.count(),
        )
        .where(Order.status == "delivered", Order.delivery_date >= start_month)
        .group_by(func.extract("year", Order.delivery_date), func.extract("month", Order.delivery_date))
    ).all()
    found = {(int(year), int(month)): int(total) for year, month, total in rows}
    points = []
    cursor = start_month
    while cursor <= today:
        points.append({"year": cursor.year, "month": cursor.month, "delivered": found.get((cursor.year, cursor.month), 0)})
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    return points


def status_distribution(db: Session, start: date, end: date) -> list[dict]:
    rows = db.execute(
        select(Order.status, func.count())
        .where(Order.delivery_date >= start, Order.delivery_date <= end)
        .group_by(Order.status)
    ).all()
    found = {status: int(total) for status, total in rows}
    order = ["pending", "assigned", "picked_up", "on_the_way", "delivered", "failed", "cancelled"]
    return [{"status": status, "count": found.get(status, 0)} for status in order]


def income_vs_salary(db: Session, months: int = 12) -> list[dict]:
    today = beirut_today()
    start_month = date(today.year, today.month, 1)
    for _ in range(months - 1):
        start_month = (start_month - timedelta(days=1)).replace(day=1)
    day = _beirut_day(FinancialTransaction.occurred_at)
    rows = db.execute(
        select(
            func.extract("year", day),
            func.extract("month", day),
            FinancialTransaction.type,
            FinancialTransaction.currency,
            func.coalesce(func.sum(FinancialTransaction.amount), 0),
        )
        .where(
            FinancialTransaction.status == "posted",
            FinancialTransaction.type.in_(("delivery_fee", "salary_payment")),
            day >= start_month,
        )
        .group_by(func.extract("year", day), func.extract("month", day), FinancialTransaction.type, FinancialTransaction.currency)
    ).all()
    bucket: dict[tuple[int, int], dict] = {}
    cursor = start_month
    while cursor <= today:
        bucket[(cursor.year, cursor.month)] = {"year": cursor.year, "month": cursor.month, "income": {}, "salary": {}}
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)
    for year, month, kind, currency, amount in rows:
        key = (int(year), int(month))
        if key not in bucket:
            continue
        target = "income" if kind == "delivery_fee" else "salary"
        bucket[key][target][currency] = money_str(Decimal(amount))
    return list(bucket.values())


def agent_leaderboard(db: Session, start: date, end: date, sort: str) -> list[dict]:
    rows = db.execute(
        select(
            Order.assigned_agent_id,
            func.count(),
            func.count().filter(Order.status == "delivered"),
            func.count().filter(Order.status == "failed"),
        )
        .where(
            Order.delivery_date >= start,
            Order.delivery_date <= end,
            Order.assigned_agent_id.is_not(None),
        )
        .group_by(Order.assigned_agent_id)
    ).all()
    agents = {
        agent.id: agent
        for agent in db.scalars(select(DeliveryAgent).options(joinedload(DeliveryAgent.user))).unique().all()
    }
    result = []
    for agent_id, assigned, successful, failed in rows:
        agent = agents.get(agent_id)
        if agent is None:
            continue
        decided = int(successful) + int(failed)
        completion = None
        if int(assigned):
            completion = money_str((Decimal(int(successful)) * Decimal(100) / Decimal(int(assigned))).quantize(Decimal("0.01")))
        result.append(
            {
                "agent_id": str(agent_id),
                "name": agent.user.full_name,
                "assigned": int(assigned),
                "successful": int(successful),
                "failed": int(failed),
                "completion_percentage": completion,
                "_decided": decided,
            }
        )
    if sort == "completion":
        result.sort(key=lambda row: (Decimal(row["completion_percentage"] or "0"), row["successful"]), reverse=True)
    else:
        result.sort(key=lambda row: (row["successful"], Decimal(row["completion_percentage"] or "0")), reverse=True)
    for row in result:
        row.pop("_decided", None)
    return result


def customer_leaderboard(db: Session, start: date, end: date) -> list[dict]:
    rows = db.execute(
        select(
            Order.customer_id,
            func.count(),
            func.count().filter(Order.status == "delivered"),
            func.count().filter(Order.status == "failed"),
            func.max(Order.delivery_date),
        )
        .where(Order.delivery_date >= start, Order.delivery_date <= end)
        .group_by(Order.customer_id)
        .order_by(func.count().desc())
        .limit(50)
    ).all()
    if not rows:
        return []
    ids = [row[0] for row in rows]
    customers = {item.id: item for item in db.scalars(select(Customer).where(Customer.id.in_(ids))).all()}
    call_rows = db.execute(
        select(CustomerCall.customer_id, func.count()).where(CustomerCall.customer_id.in_(ids)).group_by(CustomerCall.customer_id)
    ).all()
    calls = {customer_id: int(total) for customer_id, total in call_rows}
    fee_rows = db.execute(
        select(Order.customer_id, FinancialTransaction.currency, func.coalesce(func.sum(FinancialTransaction.amount), 0))
        .join(FinancialTransaction, FinancialTransaction.order_id == Order.id)
        .where(
            Order.customer_id.in_(ids),
            FinancialTransaction.type == "delivery_fee",
            FinancialTransaction.status == "posted",
        )
        .group_by(Order.customer_id, FinancialTransaction.currency)
    ).all()
    fees: dict = {}
    for customer_id, currency, amount in fee_rows:
        fees.setdefault(customer_id, {})[currency] = Decimal(amount)
    result = []
    for customer_id, total, successful, failed, last_date in rows:
        customer = customers.get(customer_id)
        if customer is None:
            continue
        result.append(
            {
                "customer_id": str(customer_id),
                "phone": customer.phone,
                "name": customer.name,
                "total_calls": calls.get(customer_id, 0),
                "total_orders": int(total),
                "successful": int(successful),
                "failed": int(failed),
                "last_order_date": last_date.isoformat() if last_date else None,
                "fees_paid": money_rows(fees.get(customer_id, {})),
            }
        )
    return result


def month_key(year: int, month: int) -> tuple[date, date]:
    return month_bounds(year, month)
