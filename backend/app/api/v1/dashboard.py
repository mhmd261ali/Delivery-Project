import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_admin, require_agent
from app.core.database import get_db
from app.core.time import beirut_today, month_bounds, parse_range
from app.models import DeliveryAgent, Order, User
from app.services.present import order_dict
from app.services.dashboard import (
    agent_leaderboard,
    customer_leaderboard,
    income_vs_salary,
    monthly_deliveries,
    status_distribution,
    summary,
)
from app.services.finance import agent_payroll as load_agent_payroll
from app.services.maps import map_orders

router = APIRouter(tags=["dashboard"])


def _range(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    try:
        return parse_range(date_from, date_to)
    except ValueError as exc:
        from app.core.errors import AppError

        raise AppError("INVALID_RANGE", str(exc), 422) from exc


@router.get("/dashboard/summary")
def dashboard_summary(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    start, end = _range(date_from, date_to)
    return summary(db, start, end)


@router.get("/dashboard/monthly-deliveries")
def monthly(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"items": monthly_deliveries(db)}


@router.get("/dashboard/status-distribution")
def distribution(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    start, end = _range(date_from, date_to)
    return {"items": status_distribution(db, start, end)}


@router.get("/dashboard/income-vs-salary")
def income_salary(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"items": income_vs_salary(db)}


@router.get("/dashboard/agent-leaderboard")
def agents(
    date_from: date | None = None,
    date_to: date | None = None,
    sort: str = "deliveries",
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    start, end = _range(date_from, date_to)
    return {"items": agent_leaderboard(db, start, end, "completion" if sort == "completion" else "deliveries")}


@router.get("/dashboard/customer-leaderboard")
def customers(
    date_from: date | None = None,
    date_to: date | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    start, end = _range(date_from, date_to)
    return {"items": customer_leaderboard(db, start, end)}


@router.get("/map/deliveries")
def deliveries_map(
    date_from: date | None = None,
    date_to: date | None = None,
    year: int | None = None,
    month: int | None = None,
    status: list[str] | None = Query(default=None),
    agent_id: uuid.UUID | None = None,
    min_lng: float | None = None,
    min_lat: float | None = None,
    max_lng: float | None = None,
    max_lat: float | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    if year and month:
        start, end = month_bounds(year, month)
    else:
        start, end = _range(date_from, date_to)
    bbox = None
    if None not in (min_lng, min_lat, max_lng, max_lat):
        bbox = (min_lng, min_lat, max_lng, max_lat)
    statuses = status or ["delivered"]
    return {"items": map_orders(db, actor=user, start=start, end=end, statuses=statuses, agent_id=agent_id, bbox=bbox)}


@router.get("/agent/dashboard")
def agent_dashboard(db: Session = Depends(get_db), actor=Depends(require_agent)):
    _user, agent = actor
    today = beirut_today()
    month_start = today.replace(day=1)
    rows = db.execute(
        select(Order.status, func.count())
        .where(Order.assigned_agent_id == agent.id, Order.delivery_date == today)
        .group_by(Order.status)
    ).all()
    counts = {status: int(total) for status, total in rows}
    month_rows = db.execute(
        select(Order.status, func.count())
        .where(
            Order.assigned_agent_id == agent.id,
            Order.delivery_date >= month_start,
            Order.delivery_date <= today,
            Order.status.in_(("delivered", "failed", "cancelled")),
        )
        .group_by(Order.status)
    ).all()
    month_counts = {status: int(total) for status, total in month_rows}
    month_completed = month_counts.get("delivered", 0)
    finished = month_completed + month_counts.get("failed", 0) + month_counts.get("cancelled", 0)
    success_rate = round(100 * month_completed / finished, 1) if finished else None
    daily_rows = db.execute(
        select(Order.delivery_date, func.count())
        .where(
            Order.assigned_agent_id == agent.id,
            Order.status == "delivered",
            Order.delivery_date >= month_start,
            Order.delivery_date <= today,
        )
        .group_by(Order.delivery_date)
    ).all()
    delivered_by_day = {day: int(total) for day, total in daily_rows}
    daily = []
    cursor = month_start
    while cursor <= today:
        daily.append({"day": cursor.day, "delivered": delivered_by_day.get(cursor, 0)})
        cursor += timedelta(days=1)
    first_month = month_start
    for _ in range(8):
        previous = first_month.replace(day=1) - timedelta(days=1)
        first_month = previous.replace(day=1)
    year_col = func.extract("year", Order.delivery_date)
    month_col = func.extract("month", Order.delivery_date)
    monthly_rows = db.execute(
        select(year_col, month_col, func.count())
        .where(
            Order.assigned_agent_id == agent.id,
            Order.status == "delivered",
            Order.delivery_date >= first_month,
            Order.delivery_date <= today,
        )
        .group_by(year_col, month_col)
    ).all()
    delivered_by_month = {(int(year), int(month)): int(total) for year, month, total in monthly_rows}
    monthly = []
    year, month = first_month.year, first_month.month
    while (year, month) <= (today.year, today.month):
        monthly.append({"year": year, "month": month, "delivered": delivered_by_month.get((year, month), 0)})
        month += 1
        if month == 13:
            month = 1
            year += 1
    return {
        "date": today.isoformat(),
        "assigned_today": sum(counts.values()),
        "pending_pickups": counts.get("assigned", 0),
        "picked_up": counts.get("picked_up", 0),
        "on_the_way": counts.get("on_the_way", 0),
        "delivered": counts.get("delivered", 0),
        "failed": counts.get("failed", 0),
        "cancelled": counts.get("cancelled", 0),
        "month_completed": month_completed,
        "success_rate": success_rate,
        "daily": daily,
        "monthly": monthly,
    }


@router.get("/agent/delivered")
def agent_delivered(year: int, month: int, db: Session = Depends(get_db), actor=Depends(require_agent)):
    _user, agent = actor
    start, end = month_bounds(year, month)
    rows = db.scalars(
        select(Order)
        .options(joinedload(Order.assigned_agent).joinedload(DeliveryAgent.user))
        .where(
            Order.assigned_agent_id == agent.id,
            Order.status == "delivered",
            Order.delivery_date >= start,
            Order.delivery_date <= end,
        )
        .order_by(Order.delivery_date.asc(), Order.reference.asc())
    ).unique().all()
    return {"items": [order_dict(row) for row in rows]}


@router.get("/agent/payroll")
def agent_payroll(db: Session = Depends(get_db), actor=Depends(require_agent)):
    _user, agent = actor
    return load_agent_payroll(db, agent)


@router.get("/agent/map")
def agent_map(
    status: list[str] | None = Query(default=None),
    db: Session = Depends(get_db),
    actor=Depends(require_agent),
):
    user, _agent = actor
    return {
        "items": map_orders(
            db,
            actor=user,
            start=date(2000, 1, 1),
            end=date(2100, 1, 1),
            statuses=status or ["assigned", "picked_up", "on_the_way", "delivered", "failed"],
            agent_id=None,
            bbox=None,
        )
    }
