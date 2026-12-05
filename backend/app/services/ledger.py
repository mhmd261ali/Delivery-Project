import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.time import utcnow
from app.models import FinancialTransaction, Order
from app.services.geo import money


def posted(db: Session, order_id: uuid.UUID, kind: str) -> FinancialTransaction | None:
    return db.scalar(
        select(FinancialTransaction).where(
            FinancialTransaction.order_id == order_id,
            FinancialTransaction.type == kind,
            FinancialTransaction.status == "posted",
        )
    )


def post_delivery_fee(
    db: Session,
    order: Order,
    actor_id: uuid.UUID | None,
    idempotency_key: str | None,
    occurred_at: datetime | None = None,
) -> FinancialTransaction:
    existing = posted(db, order.id, "delivery_fee")
    if existing is not None:
        order.fee_collected = True
        order.payment_status = "paid"
        return existing
    tx = FinancialTransaction(
        order_id=order.id,
        type="delivery_fee",
        direction="credit",
        amount=order.delivery_fee,
        currency=order.delivery_fee_currency,
        payment_method=order.payment_method,
        status="posted",
        occurred_at=occurred_at or utcnow(),
        recorded_by=actor_id,
        idempotency_key=f"fee:{idempotency_key or order.id}",
        notes="Delivery fee collected",
    )
    db.add(tx)
    order.fee_collected = True
    order.payment_status = "paid"
    return tx


def post_cod(
    db: Session,
    order: Order,
    actor_id: uuid.UUID | None,
    idempotency_key: str | None,
    occurred_at: datetime | None = None,
) -> FinancialTransaction:
    if order.cod_amount is None or order.cod_currency is None:
        raise AppError("COD_NOT_SET", "This order has no cash on delivery amount", 422)
    existing = posted(db, order.id, "cod_collection")
    if existing is not None:
        order.cod_collected = True
        return existing
    tx = FinancialTransaction(
        order_id=order.id,
        type="cod_collection",
        direction="credit",
        amount=order.cod_amount,
        currency=order.cod_currency,
        payment_method="cash",
        status="posted",
        occurred_at=occurred_at or utcnow(),
        recorded_by=actor_id,
        idempotency_key=f"cod:{idempotency_key or order.id}",
        notes="Cash on delivery collected for the sender. Not company income.",
    )
    db.add(tx)
    order.cod_collected = True
    return tx


def confirm_collection(
    db: Session,
    order: Order,
    actor_id: uuid.UUID,
    *,
    collect_fee: bool,
    collect_cod: bool,
    idempotency_key: str,
) -> None:
    if order.status != "delivered":
        raise AppError("PAYMENT_NOT_READY", "Confirm collection only after the delivery is completed", 409)
    if not collect_fee and not collect_cod:
        raise AppError("NOTHING_TO_CONFIRM", "Choose the delivery fee, cash on delivery, or both", 422)
    if collect_fee:
        post_delivery_fee(db, order, actor_id, idempotency_key)
    if collect_cod:
        post_cod(db, order, actor_id, idempotency_key)


def ensure_amount(value, *, allow_zero: bool = True):
    amount = money(value)
    if amount < 0 or (amount == 0 and not allow_zero):
        raise AppError("INVALID_AMOUNT", "Amount must be zero or greater", 422)
    if not allow_zero and amount <= 0:
        raise AppError("INVALID_AMOUNT", "Amount must be greater than zero", 422)
    return amount
