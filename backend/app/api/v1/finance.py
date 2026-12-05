import csv
import io
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_admin
from app.core.database import get_db
from app.core.errors import AppError
from app.core.time import beirut_today
from app.models import User
from app.schemas.requests import SalaryPayIn
from app.services.finance import income_calendar, income_day, income_summary, outcome_month, pay_salary, payroll_overview
from app.services.geo import money_str

router = APIRouter(tags=["finance"])


def _filters(currency: str | None, agent_id: uuid.UUID | None, payment_method: str | None) -> dict:
    return {"currency": currency, "agent_id": agent_id, "payment_method": payment_method}


@router.get("/income/summary")
def summary(year: int | None = None, month: int | None = None, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    today = beirut_today()
    return income_summary(db, year or today.year, month or today.month)


@router.get("/income/calendar")
def calendar(
    year: int,
    month: int,
    currency: str | None = None,
    agent_id: uuid.UUID | None = None,
    payment_method: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    if month < 1 or month > 12:
        raise AppError("INVALID_RANGE", "Month must be between 1 and 12", 422)
    return {"items": income_calendar(db, year, month, _filters(currency, agent_id, payment_method))}


@router.get("/income/day")
def day(
    day: date,
    currency: str | None = None,
    agent_id: uuid.UUID | None = None,
    payment_method: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    return {"items": income_day(db, day, _filters(currency, agent_id, payment_method))}


@router.get("/income/export")
def export_income(
    date_from: date,
    date_to: date,
    currency: str | None = None,
    agent_id: uuid.UUID | None = None,
    payment_method: str | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    filters = _filters(currency, agent_id, payment_method)
    cursor = date_from
    rows = []
    while cursor <= date_to:
        rows.extend(income_day(db, cursor, filters))
        cursor = cursor.fromordinal(cursor.toordinal() + 1)
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(["reference", "customer", "agent", "amount", "currency", "payment_method", "occurred_at", "payment_status"])
    for row in rows:
        writer.writerow(
            [
                row["reference"],
                row["customer_name"] or "",
                row["agent_name"] or "",
                row["amount"],
                row["currency"],
                row["payment_method"] or "",
                row["occurred_at"],
                row["payment_status"],
            ]
        )
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=income.csv"})


@router.get("/payroll")
def payroll(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return payroll_overview(db)


@router.get("/outcome")
def outcome(year: int | None = None, month: int | None = None, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    today = beirut_today()
    return outcome_month(db, year or today.year, month or today.month)


@router.post("/outcome/payments", status_code=201)
def pay(body: SalaryPayIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if body.salary_record_id is None and (body.agent_id is None or body.year is None or body.month is None):
        raise AppError("VALIDATION_ERROR", "Choose an agent and salary month", 422)
    if body.month is not None and not 1 <= body.month <= 12:
        raise AppError("INVALID_RANGE", "Month must be between 1 and 12", 422)
    payment = pay_salary(db, user, body, client_ip(request))
    return {
        "id": str(payment.id),
        "amount": money_str(payment.amount),
        "currency": payment.currency,
        "paid_at": payment.paid_at.isoformat(),
        "payment_method": payment.payment_method,
    }


_ = Query
