import os
import sys
from pathlib import Path

os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-secret-key-please-change-32chars"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOGIN_MAX_ATTEMPTS"] = "5"
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://swiftdeliver:swiftdeliver@localhost:55432/swiftdeliver",
)
os.environ["UPLOAD_DIR"] = str(Path(__file__).resolve().parents[2] / "uploads-test")

for candidate in (Path("/app"), Path(__file__).resolve().parents[2] / "backend"):
    if (candidate / "app").exists() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app


def _alembic_config() -> Config:
    container = Path("/app/alembic.ini")
    local = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
    ini = container if container.exists() else local
    config = Config(str(ini))
    config.set_main_option("script_location", str(ini.parent / "alembic"))
    return config


@pytest.fixture(scope="session")
def migrated():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            connection.commit()
    except Exception as exc:
        pytest.skip(f"PostgreSQL is not available: {exc}")
    command.upgrade(_alembic_config(), "head")


@pytest.fixture
def db(migrated):
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db):
    def override():
        try:
            yield db
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_db] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
