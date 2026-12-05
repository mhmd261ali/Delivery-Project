import uuid
from datetime import timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_csrf_token,
    new_refresh_token,
    verify_password,
)
from app.core.time import utcnow
from app.models import DeliveryAgent, LoginAttempt, RefreshToken, User
from app.services.audit import audit
from app.services.passwords import validate_password
from app.services.phones import normalize_lb_phone


def _identifier(raw: str) -> tuple[str, str | None, str | None]:
    text = raw.strip()
    phone = None
    email = None
    if "@" in text:
        email = text.lower()
        key = email
    else:
        try:
            phone = normalize_lb_phone(text)
            key = phone
        except AppError:
            key = text.lower()
    return key, email, phone


def _purge(db: Session) -> None:
    cutoff = utcnow() - timedelta(days=7)
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < cutoff))


def _limited(db: Session, identifier: str, ip: str) -> bool:
    since = utcnow() - timedelta(seconds=settings.login_window_seconds)
    ident_fails = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.identifier == identifier,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= since,
        )
    )
    ip_fails = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.ip == ip,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= since,
        )
    )
    limit = settings.login_max_attempts
    return (ident_fails or 0) >= limit or (ip_fails or 0) >= limit


def _find_user(db: Session, email: str | None, phone: str | None, key: str) -> User | None:
    if email:
        return db.scalar(select(User).options(joinedload(User.agent_profile)).where(func.lower(User.email) == email))
    if phone:
        return db.scalar(select(User).options(joinedload(User.agent_profile)).where(User.phone == phone))
    return db.scalar(select(User).options(joinedload(User.agent_profile)).where(func.lower(User.email) == key))


def issue_session(db: Session, user: User, ip: str | None, user_agent: str | None) -> tuple[str, str, str]:
    raw = new_refresh_token()
    csrf = new_csrf_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(days=settings.jwt_refresh_days),
            user_agent=(user_agent or "")[:300] or None,
            ip=ip,
        )
    )
    access = create_access_token(str(user.id), user.role)
    return access, raw, csrf


def login(db: Session, identifier: str, password: str, ip: str, user_agent: str | None) -> dict:
    key, email, phone = _identifier(identifier)
    _purge(db)
    if _limited(db, key, ip):
        db.commit()
        raise AppError("LOGIN_RATE_LIMITED", "Too many sign-in attempts. Try again later.", 429)

    user = _find_user(db, email, phone, key)
    if user is None or not verify_password(password, user.password_hash):
        db.add(LoginAttempt(identifier=key, ip=ip, success=False))
        audit(db, actor_id=None, action="login_failed", entity_type="user", entity_id=None, metadata={"success": False}, ip=ip)
        db.commit()
        raise AppError("INVALID_CREDENTIALS", "Incorrect email, phone, or password", 401)

    if not user.is_active:
        db.add(LoginAttempt(identifier=key, ip=ip, success=False))
        db.commit()
        raise AppError("ACCOUNT_INACTIVE", "This account is inactive", 403)

    if user.role == "agent":
        agent = user.agent_profile
        status = agent.approval_status if agent else "pending"
        if status != "approved":
            db.add(LoginAttempt(identifier=key, ip=ip, success=True))
            db.commit()
            return {"access_token": None, "account_status": status, "user": None, "refresh": None, "csrf": None}

    db.add(LoginAttempt(identifier=key, ip=ip, success=True))
    access, refresh, csrf = issue_session(db, user, ip, user_agent)
    audit(db, actor_id=user.id, action="login", entity_type="user", entity_id=str(user.id), metadata={"role": user.role}, ip=ip)
    db.commit()
    return {
        "access_token": access,
        "account_status": "active",
        "user": user,
        "refresh": refresh,
        "csrf": csrf,
    }


def refresh_session(db: Session, raw_token: str | None, ip: str | None, user_agent: str | None) -> tuple[str, str, str, User]:
    if not raw_token:
        raise AppError("UNAUTHENTICATED", "Sign in again", 401)
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
    now = utcnow()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise AppError("UNAUTHENTICATED", "Sign in again", 401)
    user = db.scalar(select(User).options(joinedload(User.agent_profile)).where(User.id == row.user_id))
    if user is None or not user.is_active:
        raise AppError("UNAUTHENTICATED", "Sign in again", 401)
    if user.role == "agent":
        agent = user.agent_profile
        if agent is None or agent.approval_status != "approved":
            raise AppError("ACCOUNT_PENDING", "This account is waiting for approval", 403)
    row.revoked_at = now
    access, refresh, csrf = issue_session(db, user, ip, user_agent)
    db.flush()
    replacement = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh)))
    if replacement is not None:
        row.replaced_by = replacement.id
    db.commit()
    return access, refresh, csrf, user


def logout(db: Session, raw_token: str | None, actor_id) -> None:
    if raw_token:
        row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token)))
        if row is not None and row.revoked_at is None:
            row.revoked_at = utcnow()
    if actor_id:
        audit(db, actor_id=actor_id, action="logout", entity_type="user", entity_id=str(actor_id), ip=None)
    db.commit()


def revoke_all(db: Session, user_id) -> None:
    rows = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))).all()
    now = utcnow()
    for row in rows:
        row.revoked_at = now


def register_agent(db: Session, full_name: str, phone: str, password: str, confirmation: str, ip: str | None) -> DeliveryAgent:
    validate_password(password, confirmation)
    normalized = normalize_lb_phone(phone)
    if db.scalar(select(User.id).where(or_(User.phone == normalized, User.email == normalized))):
        raise AppError("PHONE_IN_USE", "An account with this phone number already exists", 409)
    user = User(
        full_name=full_name.strip(),
        phone=normalized,
        password_hash=hash_password(password),
        role="agent",
        is_active=True,
    )
    db.add(user)
    db.flush()
    agent = DeliveryAgent(user_id=user.id, approval_status="pending", address=None)
    db.add(agent)
    audit(db, actor_id=user.id, action="agent_registered", entity_type="delivery_agent", entity_id=str(agent.id), ip=ip)
    db.commit()
    db.refresh(agent)
    return agent


def change_password(db: Session, user: User, current: str, new_password: str, confirmation: str) -> None:
    validate_password(new_password, confirmation)
    if not verify_password(current, user.password_hash):
        raise AppError("INVALID_CREDENTIALS", "Current password is incorrect", 401)
    user.password_hash = hash_password(new_password)
    revoke_all(db, user.id)
    audit(db, actor_id=user.id, action="password_changed", entity_type="user", entity_id=str(user.id))
    db.commit()


def admin_reset_password(db: Session, actor: User, user: User, new_password: str) -> None:
    validate_password(new_password)
    user.password_hash = hash_password(new_password)
    revoke_all(db, user.id)
    audit(
        db,
        actor_id=actor.id,
        action="password_reset",
        entity_type="user",
        entity_id=str(user.id),
        metadata={"by_admin": True},
    )
    db.commit()


def get_user(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise AppError("NOT_FOUND", "Account not found", 404)
    return user
