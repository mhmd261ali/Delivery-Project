import secrets
import uuid

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import decode_token
from app.models import DeliveryAgent, User

bearer = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def require_csrf(request: Request) -> None:
    cookie = request.cookies.get("csrf_token") or ""
    header = request.headers.get("x-csrf-token") or ""
    if not cookie or not header or len(cookie) != len(header) or not secrets.compare_digest(cookie, header):
        raise AppError("CSRF_FAILED", "Refresh the page and try again", 403)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError("UNAUTHENTICATED", "Sign in required", 401)
    try:
        payload = decode_token(credentials.credentials, "access")
        user_id = uuid.UUID(payload["sub"])
    except (ValueError, TypeError):
        raise AppError("UNAUTHENTICATED", "Sign in required", 401) from None
    user = db.scalar(select(User).options(joinedload(User.agent_profile)).where(User.id == user_id))
    if user is None or not user.is_active:
        raise AppError("UNAUTHENTICATED", "Sign in required", 401)
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError("FORBIDDEN", "Administrator access is required", 403)
    return user


def require_agent(user: User = Depends(get_current_user)) -> tuple[User, DeliveryAgent]:
    if user.role != "agent":
        raise AppError("FORBIDDEN", "Delivery agent access is required", 403)
    agent = user.agent_profile
    if agent is None or agent.approval_status != "approved":
        raise AppError("ACCOUNT_PENDING", "This account is waiting for approval", 403)
    return user, agent
