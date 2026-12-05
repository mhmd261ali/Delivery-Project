import os
import sys
from pathlib import Path

for candidate in (Path("/app"), Path(__file__).resolve().parents[1] / "backend"):
    if (candidate / "app").exists():
        sys.path.insert(0, str(candidate))
        break

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User
from app.services.passwords import validate_password


def main() -> None:
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    name = os.environ.get("ADMIN_NAME", "").strip() or "Administrator"
    if not email or not password:
        raise SystemExit("Set ADMIN_EMAIL, ADMIN_PASSWORD, and ADMIN_NAME before creating an administrator.")
    validate_password(password)
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name=name, password_hash=hash_password(password), role="admin", is_active=True)
            db.add(user)
            action = "created"
        else:
            user.full_name = name
            user.password_hash = hash_password(password)
            user.role = "admin"
            user.is_active = True
            action = "updated"
        db.commit()
        print(f"Administrator {action} for {email}. The password is not stored in this output.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
