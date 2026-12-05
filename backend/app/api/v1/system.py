import secrets
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from sqlalchemy import String, cast, func, or_, select, text
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_admin
from app.core.config import settings
from app.core.database import SessionLocal, get_db
from app.core.errors import AppError
from app.core.security import decode_token
from app.core.time import beirut_today, utcnow
from app.models import CompanySettings, Customer, DeliveryAgent, Notification, Order, User
from app.realtime import Client, hub
from app.schemas.requests import CallIn, SettingsIn
from app.services.coords import resolve_map_link
from app.services.files import safe_path, save_upload
from app.services.orders import log_call
from app.services.phones import normalize_lb_phone

router = APIRouter(tags=["system"])


def _settings_row(db: Session) -> CompanySettings:
    row = db.get(CompanySettings, 1)
    if row is None:
        raise AppError("NOT_FOUND", "Company settings are missing", 404)
    return row


def public_payload(row: CompanySettings) -> dict:
    satellite = None
    if settings.satellite_tile_url:
        satellite = {"url": settings.satellite_tile_url, "attribution": settings.satellite_tile_attribution}
    return {
        "company_name": row.company_name,
        "logo_url": "/api/v1/settings/logo" if row.logo_path else None,
        "colors": row.colors,
        "map": {
            "lat": float(row.map_center_lat),
            "lng": float(row.map_center_lng),
            "zoom": row.map_zoom,
        },
        "timezone": row.timezone,
        "navigation_url_template": row.navigation_url_template,
        "tiles": {
            "street": {"url": settings.tile_url, "attribution": settings.tile_attribution},
            "satellite": satellite,
        },
        "call_integration_configured": bool(settings.call_webhook_secret),
    }


@router.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok", "time": datetime.utcnow().isoformat() + "Z"}


@router.get("/meta/today")
def today():
    return {"date": beirut_today().isoformat(), "timezone": "Asia/Beirut"}


@router.get("/maps/resolve")
def maps_resolve(url: str = Query(min_length=12, max_length=2000), _user: User = Depends(require_admin)):
    lat, lng = resolve_map_link(url)
    return {"lat": lat, "lng": lng}


@router.get("/settings/public")
def settings_public(db: Session = Depends(get_db)):
    return public_payload(_settings_row(db))


@router.get("/settings")
def settings_admin(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return public_payload(_settings_row(db))


@router.put("/settings")
def update_settings(body: SettingsIn, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    row = _settings_row(db)
    row.company_name = body.company_name.strip()
    row.colors = body.colors
    row.map_center_lat = body.map_center_lat
    row.map_center_lng = body.map_center_lng
    row.map_zoom = body.map_zoom
    row.timezone = body.timezone
    row.navigation_url_template = body.navigation_url_template.strip()
    db.commit()
    return public_payload(row)


@router.post("/settings/logo")
async def upload_logo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    row = _settings_row(db)
    path, _kind = save_upload(await file.read(), "branding")
    row.logo_path = path
    db.commit()
    return {"logo_url": "/api/v1/settings/logo"}


@router.get("/settings/logo")
def logo(db: Session = Depends(get_db)):
    row = _settings_row(db)
    if not row.logo_path:
        raise AppError("NOT_FOUND", "No logo has been uploaded", 404)
    return FileResponse(safe_path(row.logo_path))


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(40)
    ).all()
    unread = db.scalar(
        select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    )
    return {
        "unread": int(unread or 0),
        "items": [
            {
                "id": str(row.id),
                "type": row.type,
                "title": row.title,
                "body": row.body,
                "data": row.data or {},
                "read_at": row.read_at.isoformat() if row.read_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ],
    }


@router.post("/notifications/{notification_id}/read")
def read_one(notification_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = db.get(Notification, notification_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Notification not found", 404)
    if row.read_at is None:
        row.read_at = utcnow()
        db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))).all()
    now = utcnow()
    for row in rows:
        row.read_at = now
    db.commit()
    return {"ok": True}


@router.get("/search")
def search(q: str = Query(min_length=2, max_length=80), db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    term = f"%{q.strip()}%"
    phone = None
    try:
        phone = normalize_lb_phone(q)
    except AppError:
        phone = None
    order_filter = or_(
        Order.reference.ilike(term),
        Order.customer_name_snapshot.ilike(term),
        Order.customer_phone_snapshot.ilike(term),
    )
    if phone:
        order_filter = or_(order_filter, Order.customer_phone_snapshot == phone)
    orders = db.scalars(select(Order).where(order_filter).order_by(Order.created_at.desc()).limit(8)).all()
    customer_filters = [Customer.name.ilike(term), Customer.phone.ilike(term)]
    if phone:
        customer_filters.append(Customer.phone == phone)
    customers = db.scalars(select(Customer).where(or_(*customer_filters)).limit(8)).all()
    agents = db.scalars(
        select(DeliveryAgent)
        .options(joinedload(DeliveryAgent.user))
        .join(User)
        .where(or_(User.full_name.ilike(term), User.phone.ilike(term)))
        .limit(8)
    ).unique().all()
    return {
        "orders": [
            {"id": str(order.id), "reference": order.reference, "customer_name": order.customer_name_snapshot, "status": order.status}
            for order in orders
        ],
        "customers": [{"id": str(customer.id), "name": customer.name, "phone": customer.phone} for customer in customers],
        "agents": [{"id": str(agent.id), "name": agent.user.full_name, "phone": agent.user.phone} for agent in agents],
    }


@router.post("/integrations/calls", status_code=201)
def call_webhook(body: CallIn, request: Request, db: Session = Depends(get_db)):
    """Future telephone or VoIP webhook. Disabled until CALL_WEBHOOK_SECRET is set.

    The provider should POST JSON `{phone, name, notes}` with header
    `X-Call-Webhook-Secret`. Calls are stored as source `webhook` and are never
    detected automatically by this application.
    """
    if not settings.call_webhook_secret:
        raise AppError(
            "INTEGRATION_NOT_CONFIGURED",
            "Telephone integration is not configured. Log calls manually until a provider is connected.",
            503,
        )
    provided = request.headers.get("x-call-webhook-secret") or ""
    expected = settings.call_webhook_secret
    if len(provided) != len(expected) or not secrets.compare_digest(provided, expected):
        raise AppError("FORBIDDEN", "Invalid integration secret", 403)
    call = log_call(db, None, phone=body.phone, name=body.name, notes=body.notes, customer_id=body.customer_id, source="webhook")
    return {"id": str(call.id)}


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, ticket: str = ""):
    try:
        payload = decode_token(ticket, "ws")
        user_id = payload["sub"]
        role = payload["role"]
    except ValueError:
        await websocket.close(code=4401)
        return
    agent_id = None
    db = SessionLocal()
    try:
        user = db.get(User, uuid.UUID(str(user_id)))
        if user is None or not user.is_active:
            await websocket.close(code=4401)
            return
        if role == "agent":
            agent = db.scalar(select(DeliveryAgent).where(DeliveryAgent.user_id == user.id))
            if agent is None or agent.approval_status != "approved":
                await websocket.close(code=4403)
                return
            agent_id = str(agent.id)
    finally:
        db.close()
    await websocket.accept()
    client = Client(socket=websocket, user_id=str(user_id), role=role, agent_id=agent_id)
    hub.add(client)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        hub.remove(client)
    except Exception:
        hub.remove(client)


_ = (String, cast)
