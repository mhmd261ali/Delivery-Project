import csv
import io
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_admin, require_agent
from app.core.database import get_db
from app.core.errors import AppError
from app.models import DeliveryProof, User
from app.schemas.requests import AssignIn, CallIn, OrderIn, PaymentIn, StatusIn
from app.services.files import read_upload, save_upload, safe_path
from app.services.orders import (
    assign_order,
    confirm_payment,
    create_order,
    customer_by_phone,
    customer_orders,
    get_order_for_actor,
    history,
    list_orders,
    log_call,
    transition,
    update_order,
)
from app.services.present import order_dict

router = APIRouter(tags=["orders"])


def _filters(
    delivery_date: date | None,
    date_from: date | None,
    date_to: date | None,
    status: list[str] | None,
    agent_id: uuid.UUID | None,
    payment_status: str | None,
    q: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> dict:
    return {
        "delivery_date": delivery_date,
        "date_from": date_from,
        "date_to": date_to,
        "status": status or None,
        "agent_id": agent_id,
        "payment_status": payment_status,
        "q": q,
        "sort": sort,
        "direction": direction,
        "page": page,
        "page_size": page_size,
    }


@router.get("/orders")
def orders(
    delivery_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: list[str] | None = Query(default=None),
    agent_id: uuid.UUID | None = None,
    payment_status: str | None = None,
    q: str | None = None,
    sort: str = "created_at",
    direction: str = "desc",
    page: int = 1,
    page_size: int = 25,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    rows, total = list_orders(
        db,
        actor=user,
        filters=_filters(delivery_date, date_from, date_to, status, agent_id, payment_status, q, sort, direction, page, page_size),
    )
    return {"items": [order_dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/orders/export")
def export_orders(
    delivery_date: date | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: list[str] | None = Query(default=None),
    agent_id: uuid.UUID | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    rows, _total = list_orders(
        db,
        actor=user,
        filters=_filters(delivery_date, date_from, date_to, status, agent_id, None, q, "created_at", "desc", 1, 100),
    )
    # Export the full filtered set, not a single page.
    filters = _filters(delivery_date, date_from, date_to, status, agent_id, None, q, "created_at", "desc", 1, 100)
    filters["page_size"] = 100
    collected = []
    page = 1
    while True:
        filters["page"] = page
        batch, total = list_orders(db, actor=user, filters=filters)
        collected.extend(batch)
        if len(collected) >= total or not batch:
            break
        page += 1
    return StreamingResponse(iter([_orders_csv(collected)]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=orders.csv"})


def _csv_safe(value) -> str:
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def _orders_csv(rows) -> str:
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "reference",
            "created_at",
            "customer_name",
            "customer_phone",
            "pickup_address",
            "delivery_address",
            "agent",
            "delivery_fee",
            "delivery_fee_currency",
            "cod_amount",
            "cod_currency",
            "payment_method",
            "payment_status",
            "status",
        ]
    )
    for row in rows:
        item = order_dict(row)
        agent = item["assigned_agent"]["full_name"] if item["assigned_agent"] else ""
        writer.writerow(
            [
                _csv_safe(item[key])
                if key != "agent"
                else _csv_safe(agent)
                for key in (
                    "reference",
                    "created_at",
                    "customer_name",
                    "customer_phone",
                    "pickup_address",
                    "delivery_address",
                    "agent",
                    "delivery_fee",
                    "delivery_fee_currency",
                    "cod_amount",
                    "cod_currency",
                    "payment_method",
                    "payment_status",
                    "status",
                )
            ]
        )
    return buffer.getvalue()


@router.post("/orders", status_code=201)
def create(body: OrderIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    order = create_order(db, user, body, client_ip(request))
    return order_dict(order)


@router.get("/orders/{order_id}")
def detail(order_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return order_dict(get_order_for_actor(db, user, order_id))


@router.put("/orders/{order_id}")
def update(order_id: uuid.UUID, body: OrderIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return order_dict(update_order(db, user, order_id, body, client_ip(request)))


@router.post("/orders/{order_id}/assign")
def assign(order_id: uuid.UUID, body: AssignIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return order_dict(assign_order(db, user, order_id, body.agent_id, client_ip(request)))


@router.post("/orders/{order_id}/status")
def status(order_id: uuid.UUID, body: StatusIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if body.status == "cancelled" or user.role == "admin":
        order, created = transition(
            db,
            user,
            order_id,
            target=body.status,
            failure_reason=body.failure_reason,
            notes=body.notes,
            lat=body.lat,
            lng=body.lng,
            idempotency_key=body.idempotency_key,
            collect_fee=body.collect_fee,
            collect_cod=body.collect_cod,
            ip=client_ip(request),
        )
        return {"order": order_dict(order), "created": created}
    raise AppError("FORBIDDEN", "Administrator access is required", 403)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    order, _created = transition(
        db,
        user,
        order_id,
        target="cancelled",
        failure_reason=None,
        notes="Cancelled by administrator",
        lat=None,
        lng=None,
        idempotency_key=None,
        collect_fee=False,
        collect_cod=False,
        ip=client_ip(request),
    )
    return order_dict(order)


@router.get("/orders/{order_id}/history")
def status_history(order_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_order_for_actor(db, user, order_id)
    return {"items": history(db, order_id)}


@router.post("/orders/{order_id}/payments")
def payments(order_id: uuid.UUID, body: PaymentIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    return order_dict(confirm_payment(db, user, order_id, body, client_ip(request)))


@router.post("/orders/{order_id}/proofs", status_code=201)
async def upload_proof(
    order_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    order = get_order_for_actor(db, user, order_id)
    payload = await file.read()
    path, kind = save_upload(payload, "proofs")
    proof = DeliveryProof(order_id=order.id, file_path=path, content_type=kind, uploaded_by=user.id)
    db.add(proof)
    db.commit()
    db.refresh(proof)
    return {"id": str(proof.id), "content_type": kind}


@router.get("/orders/{order_id}/proofs/{proof_id}")
def download_proof(order_id: uuid.UUID, proof_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_order_for_actor(db, user, order_id)
    proof = db.get(DeliveryProof, proof_id)
    if proof is None or proof.order_id != order_id:
        raise AppError("NOT_FOUND", "Proof not found", 404)
    return FileResponse(safe_path(proof.file_path), media_type=proof.content_type)


@router.get("/customers/lookup")
def lookup(phone: str, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"customer": customer_by_phone(db, phone)}


@router.get("/customers/{customer_id}/orders")
def customer_history(customer_id: uuid.UUID, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"items": [order_dict(order) for order in customer_orders(db, customer_id)]}


@router.post("/calls", status_code=201)
def calls(body: CallIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    call = log_call(db, user, phone=body.phone, name=body.name, notes=body.notes, customer_id=body.customer_id, source="manual")
    return {"id": str(call.id), "customer_id": str(call.customer_id), "called_at": call.called_at.isoformat()}


agent_router = APIRouter(prefix="/agent", tags=["agent"])


@agent_router.get("/orders")
def agent_orders(
    delivery_date: date | None = None,
    status: list[str] | None = Query(default=None),
    q: str | None = None,
    page: int = 1,
    page_size: int = 50,
    db: Session = Depends(get_db),
    actor=Depends(require_agent),
):
    user, _agent = actor
    rows, total = list_orders(
        db,
        actor=user,
        filters=_filters(delivery_date, None, None, status, None, None, q, "delivery_date", "asc", page, page_size),
    )
    return {"items": [order_dict(row) for row in rows], "total": total, "page": page, "page_size": page_size}


@agent_router.get("/orders/{order_id}")
def agent_order(order_id: uuid.UUID, db: Session = Depends(get_db), actor=Depends(require_agent)):
    user, _agent = actor
    order = get_order_for_actor(db, user, order_id)
    return {"order": order_dict(order), "history": history(db, order.id)}


@agent_router.post("/orders/{order_id}/status")
def agent_status(order_id: uuid.UUID, body: StatusIn, request: Request, db: Session = Depends(get_db), actor=Depends(require_agent)):
    user, _agent = actor
    if body.status == "cancelled":
        raise AppError("FORBIDDEN", "Only an administrator can cancel an order", 403)
    order, created = transition(
        db,
        user,
        order_id,
        target=body.status,
        failure_reason=body.failure_reason,
        notes=body.notes,
        lat=body.lat,
        lng=body.lng,
        idempotency_key=body.idempotency_key,
        collect_fee=body.collect_fee,
        collect_cod=body.collect_cod,
        ip=client_ip(request),
    )
    return {"order": order_dict(order), "created": created, "confirmed": True}


@agent_router.post("/orders/{order_id}/proofs", status_code=201)
async def agent_proof(
    order_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    actor=Depends(require_agent),
):
    user, _agent = actor
    order = get_order_for_actor(db, user, order_id)
    payload = await file.read()
    path, kind = save_upload(payload, "proofs")
    proof = DeliveryProof(order_id=order.id, file_path=path, content_type=kind, uploaded_by=user.id)
    db.add(proof)
    db.commit()
    db.refresh(proof)
    return {"id": str(proof.id), "content_type": kind}


_ = read_upload
