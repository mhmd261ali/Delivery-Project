import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import client_ip, require_admin
from app.core.database import get_db
from app.core.time import beirut_today
from app.models import User
from app.schemas.requests import AgentIn, PasswordResetIn
from app.services.agents import (
    calendar_month,
    create_agent,
    get_agent,
    list_agents,
    profile,
    reset_password,
    set_active,
    set_approval,
    update_agent,
    agent_orders_on,
)
from app.services.files import save_upload, safe_path
from app.services.maps import map_orders
from app.services.present import order_dict

router = APIRouter(prefix="/agents", tags=["agents"])


def _row_from_list(db: Session, agent_id: uuid.UUID) -> dict:
    rows = list_agents(db)
    for row in rows:
        if row["id"] == str(agent_id):
            return row
    return rows[0]


@router.get("")
def index(db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"items": list_agents(db)}


@router.post("", status_code=201)
def create(body: AgentIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if not body.password:
        from app.core.errors import AppError

        raise AppError("WEAK_PASSWORD", "A password is required for a new agent", 422)
    agent = create_agent(db, user, body, client_ip(request))
    return _row_from_list(db, agent.id)


@router.get("/{agent_id}")
def detail(
    agent_id: uuid.UUID,
    year: int | None = None,
    month: int | None = None,
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    today = beirut_today()
    return profile(db, agent_id, year or today.year, month or today.month)


@router.put("/{agent_id}")
def update(agent_id: uuid.UUID, body: AgentIn, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    update_agent(db, user, agent_id, body, client_ip(request))
    return _row_from_list(db, agent_id)


@router.post("/{agent_id}/approve")
def approve(agent_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    set_approval(db, user, agent_id, "approved", client_ip(request))
    return _row_from_list(db, agent_id)


@router.post("/{agent_id}/reject")
def reject(agent_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    set_approval(db, user, agent_id, "rejected", client_ip(request))
    return _row_from_list(db, agent_id)


@router.post("/{agent_id}/activate")
def activate(agent_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    set_active(db, user, agent_id, True, client_ip(request))
    return _row_from_list(db, agent_id)


@router.post("/{agent_id}/deactivate")
def deactivate(agent_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    set_active(db, user, agent_id, False, client_ip(request))
    return _row_from_list(db, agent_id)


@router.post("/{agent_id}/reset-password")
def reset(agent_id: uuid.UUID, body: PasswordResetIn, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    reset_password(db, user, agent_id, body.new_password)
    return {"ok": True}


@router.get("/{agent_id}/calendar")
def calendar(agent_id: uuid.UUID, year: int, month: int, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    get_agent(db, agent_id)
    return {"items": calendar_month(db, agent_id, year, month)}


@router.get("/{agent_id}/orders")
def day_orders(agent_id: uuid.UUID, day: date, db: Session = Depends(get_db), _user: User = Depends(require_admin)):
    return {"items": [order_dict(order) for order in agent_orders_on(db, agent_id, day)]}


@router.get("/{agent_id}/map")
def agent_map(
    agent_id: uuid.UUID,
    date_from: date,
    date_to: date,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_agent(db, agent_id)
    return {"items": map_orders(db, actor=user, start=date_from, end=date_to, statuses=["delivered"], agent_id=agent_id, bbox=None)}


@router.post("/{agent_id}/photo")
async def photo(
    agent_id: uuid.UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _user: User = Depends(require_admin),
):
    agent = get_agent(db, agent_id)
    path, _kind = save_upload(await file.read(), "photos")
    agent.photo_path = path
    db.commit()
    return {"photo_url": f"/api/v1/agents/{agent.id}/photo"}


@router.get("/{agent_id}/photo")
def photo_file(agent_id: uuid.UUID, db: Session = Depends(get_db)):
    agent = get_agent(db, agent_id)
    if not agent.photo_path:
        from app.core.errors import AppError

        raise AppError("NOT_FOUND", "No photo is stored for this agent", 404)
    return FileResponse(safe_path(agent.photo_path))
