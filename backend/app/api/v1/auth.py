from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user, require_csrf
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_ws_ticket
from app.models import User
from app.schemas.requests import LocaleIn, LoginIn, PasswordChangeIn, RegisterIn
from app.services.auth_service import change_password, login, logout, refresh_session, register_agent
from app.services.present import user_public

router = APIRouter(prefix="/auth", tags=["auth"])


def _cookies(response: Response, refresh: str | None, csrf: str | None) -> None:
    if not refresh or not csrf:
        return
    max_age = settings.jwt_refresh_days * 86400
    response.set_cookie(
        "refresh_token",
        refresh,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/api/v1/auth",
    )
    response.set_cookie(
        "csrf_token",
        csrf,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def _clear(response: Response) -> None:
    response.delete_cookie("refresh_token", path="/api/v1/auth", secure=settings.cookie_secure, samesite="lax")
    response.delete_cookie("csrf_token", path="/", secure=settings.cookie_secure, samesite="lax")


def _session_body(result: dict) -> dict:
    user = result["user"]
    return {
        "access_token": result["access_token"],
        "token_type": "bearer",
        "expires_in": settings.jwt_access_minutes * 60,
        "account_status": result["account_status"],
        "user": user_public(user) if user else None,
    }


@router.post("/login")
def login_route(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    result = login(db, body.identifier, body.password, client_ip(request), request.headers.get("user-agent"))
    _cookies(response, result.get("refresh"), result.get("csrf"))
    return _session_body(result)


@router.post("/refresh")
def refresh_route(request: Request, response: Response, db: Session = Depends(get_db)):
    require_csrf(request)
    access, refresh, csrf, user = refresh_session(
        db,
        request.cookies.get("refresh_token"),
        client_ip(request),
        request.headers.get("user-agent"),
    )
    _cookies(response, refresh, csrf)
    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": settings.jwt_access_minutes * 60,
        "account_status": "active",
        "user": user_public(user),
    }


@router.post("/logout")
def logout_route(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_csrf(request)
    logout(db, request.cookies.get("refresh_token"), user.id)
    _clear(response)
    return {"ok": True}


@router.post("/register", status_code=201)
def register_route(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    register_agent(db, body.full_name, body.phone, body.password, body.password_confirmation, client_ip(request))
    return {"account_status": "pending"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    payload = user_public(user)
    if user.agent_profile is not None:
        payload["agent_id"] = str(user.agent_profile.id)
        payload["approval_status"] = user.agent_profile.approval_status
    return payload


@router.patch("/me")
def update_me(body: LocaleIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    user.locale = body.locale
    db.commit()
    return user_public(user)


@router.post("/change-password")
def change(body: PasswordChangeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    change_password(db, user, body.current_password, body.new_password, body.new_password_confirmation)
    return {"ok": True}


@router.post("/ws-ticket")
def ws_ticket(user: User = Depends(get_current_user)):
    return {"ticket": create_ws_ticket(str(user.id), user.role), "expires_in": 60}
